"""Movement engine: route lifecycle, loop/ping-pong, rest stops, ETA, reconnect."""

import time

import pytest

# The shared fake transport lives in conftest.py so every file that needs one
# gets the same object. This file used to define a near-identical `Recorder`;
# the two drifted (Recorder's send_location took *args and ignored the keyword
# defaults BaseTransport declares), which meant a signature change in the real
# transport interface could pass here and fail everywhere else.
from conftest import DummyTransport

from core.engine import Mode, SpoofEngine, tick_for
from core.models import EngineState
from core.elevation import ElevationProfile


def make_engine(pts, **kw):
    eng = SpoofEngine(DummyTransport(), lambda *a: None, lambda *a: None)
    eng.set_route(pts)
    for k, v in kw.items():
        setattr(eng, k, v)
    return eng


LINE = [(10.0, 106.0), (10.0, 106.02)]  # ~2.19 km due east


# ── tick_for ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("kmh", [0, 1, 5, 40, 60, 100, 200, 300, 10000])
def test_tick_for_never_invalid(kmh):
    t = tick_for(kmh / 3.6)
    assert t > 0 and t == t and t != float("inf")
    assert t <= 0.5


def test_tick_for_bounds_step():
    # at 300 km/h each step must stay under the 12 m teleport threshold-ish
    ms = 300 / 3.6
    assert ms * tick_for(ms) <= 12.5


# ── set_route guards ─────────────────────────────────────────────────────

def test_set_route_empty_raises():
    eng = SpoofEngine(DummyTransport(), lambda *a: None, lambda *a: None)
    with pytest.raises(ValueError):
        eng.set_route([])


def test_set_route_single_point_ok():
    eng = make_engine([(10.0, 106.0)])
    assert eng._poly.length == 0.0


def test_set_route_duplicate_points_ok():
    eng = make_engine([(10.0, 106.0), (10.0, 106.0)])
    assert eng._poly.length == 0.0


# ── loop / ping-pong truth table ─────────────────────────────────────────

def run_until_done(eng, dt=2.0, max_ticks=100000):
    """Advance until the route reports done (None) or a tick cap. Returns
    (finished, direction_flips, ticks)."""
    flips = 0
    prev_dir = eng._direction
    for i in range(max_ticks):
        fix = eng._advance(dt)
        if eng._direction != prev_dir:
            flips += 1
            prev_dir = eng._direction
        if fix is None:
            return True, flips, i
    return False, flips, max_ticks


def test_no_loop_no_return_stops_at_end():
    eng = make_engine(LINE, speed_ms=100.0)
    finished, flips, ticks = run_until_done(eng)
    assert finished          # eventually returns None
    assert flips == 0        # never reverses
    assert eng._done


def test_return_only_reverses_then_stops():
    eng = make_engine(LINE, speed_ms=100.0, pingpong=True)
    finished, flips, ticks = run_until_done(eng)
    assert finished
    assert flips == 1        # forward -> reverse, then done at start
    assert eng._done


def test_loop_only_never_stops():
    eng = make_engine(LINE, speed_ms=100.0, loop=True)
    finished, flips, ticks = run_until_done(eng, max_ticks=200)
    assert not finished      # runs forever
    assert flips == 0        # jumps back to start, no reversal


def test_loop_and_return_never_stops_and_reverses():
    eng = make_engine(LINE, speed_ms=100.0, loop=True, pingpong=True)
    finished, flips, ticks = run_until_done(eng, max_ticks=400)
    assert not finished
    assert flips >= 2        # keeps bouncing


def test_first_tick_not_counted_as_returned():
    # A forward route at traveled==0 must not instantly satisfy the
    # "back at start" check.
    eng = make_engine(LINE, speed_ms=100.0, pingpong=True)
    eng._advance(0.001)
    assert eng._direction == 1
    assert not eng._done


# ── ETA ──────────────────────────────────────────────────────────────────

def test_eta_forward():
    eng = make_engine(LINE, speed_ms=10.0)
    eng._advance(2.0)  # move a bit
    meta = eng._meta()
    expected = (eng._poly.length - eng._traveled) / 10.0
    assert abs(meta["eta_s"] - expected) < 1.0


def test_eta_on_return_leg():
    """On the way back, ETA counts distance still to travel to the START."""
    eng = make_engine(LINE, speed_ms=10.0, pingpong=True)
    eng._direction = -1
    eng._traveled = eng._poly.length * 0.2   # 20% from start on the way back
    meta = eng._meta()
    expected = eng._traveled / 10.0          # 0.2*L still to go
    assert abs(meta["eta_s"] - expected) < 1.0, \
        f"return-leg ETA wrong: {meta['eta_s']} vs {expected}"


def test_meta_never_nan_or_negative():
    for kw in ({}, {"speed_ms": 0.0}, {"loop": True}, {"pingpong": True}):
        eng = make_engine(LINE, **kw)
        eng._advance(1.0)
        m = eng._meta()
        assert m["eta_s"] >= 0.0
        assert m["eta_s"] == m["eta_s"]  # not NaN
        assert 0 <= m["pct"] <= 100


# ── rest stops ───────────────────────────────────────────────────────────

def test_rest_stop_holds_position(monkeypatch):
    # Waypoint at the midpoint; a 30 s rest must zero the speed there.
    eng = make_engine(LINE, speed_ms=100.0, rest_seconds=30.0)
    mid = eng._poly.length / 2
    eng._rest_at = [mid]
    eng._rest_done = set()
    # advance past the midpoint in one step
    fix = eng._advance((mid + 1) / 100.0)
    assert fix["speed"] == 0.0
    assert mid in eng._rest_done
    assert eng._rest_left == pytest.approx(30.0)


def test_rest_countdown_consumes_only_simulated_time():
    """
    The break is measured in trip time, not wall-clock time.

    Holding it as a remaining duration (rather than an absolute deadline) is
    what lets a paused trip also pause the coffee break: no ticks are
    delivered while paused, so nothing is deducted.
    """
    eng = make_engine(LINE, speed_ms=100.0, rest_seconds=10.0)
    mid = eng._poly.length / 2
    eng._rest_at = [mid]
    eng._advance((mid + 1) / 100.0)          # arrive, start the 10 s rest
    assert eng._rest_left == pytest.approx(10.0)

    eng._advance(4.0)                        # four seconds of trip time pass
    assert eng._rest_left == pytest.approx(6.0)

    # Wall-clock time passing without a tick must not shorten the rest.
    time.sleep(0.15)
    assert eng._rest_left == pytest.approx(6.0)

    eng._advance(6.0)                        # rest served
    assert eng._rest_left == 0.0
    moving = eng._advance(0.5)
    assert moving["speed"] > 0.0             # under way again


def test_long_haul_schedule_takes_breaks_and_sleep():
    eng = make_engine(LINE, speed_ms=10.0)
    eng.configure_schedule(break_every_s=2, break_duration_s=3,
                           sleep_every_s=5, sleep_duration_s=7)
    eng._advance(2.1)
    fix = eng._advance(0.1)
    assert fix["speed"] == 0.0
    assert eng._rest_reason == "break"
    eng._advance(3.0)
    eng._advance(3.1)
    fix = eng._advance(0.1)
    assert fix["speed"] == 0.0
    assert eng._rest_reason == "sleep"
    assert eng._rest_left == pytest.approx(7.0)


def test_snapshot_restores_route_progress_and_rest_state():
    eng = make_engine(LINE, speed_ms=10.0)
    eng._traveled = eng._poly.length * 0.42
    eng._direction = -1
    eng._rest_left = 123.0
    eng._rest_reason = "sleep"
    snap = eng.snapshot()

    restored = make_engine(LINE, speed_ms=10.0)
    restored.restore_progress(snap)
    assert restored._traveled == pytest.approx(eng._traveled)
    assert restored._direction == -1
    assert restored._rest_left == pytest.approx(123.0)
    assert restored._rest_reason == "sleep"


def test_loop_lap_re_earns_its_rest_stops():
    """A second lap stops at the same places; rest is per-lap, not once ever."""
    eng = make_engine(LINE, speed_ms=100.0, loop=True, rest_seconds=1.0)
    mid = eng._poly.length / 2
    eng._rest_at = [mid]

    eng._advance((mid + 1) / 100.0)
    assert eng._rest_done == {mid}
    eng._rest_left = 0.0

    # Run past the end so the loop wraps back to the start.
    eng._advance(eng._poly.length / 100.0)
    assert eng._rest_done == set(), "wrapping to a new lap must clear the stops"


# ── static / manual / teleport ───────────────────────────────────────────

def test_static_holds_position():
    eng = SpoofEngine(DummyTransport(), lambda *a: None, lambda *a: None)
    eng.set_static((12.0, 108.0))
    fix = eng._advance(1.0)
    assert (fix["lat"], fix["lon"]) == (12.0, 108.0)
    assert fix["speed"] == 0.0


def test_teleport_switches_to_static():
    eng = make_engine(LINE)
    eng.teleport((15.0, 108.0))
    assert eng._mode == Mode.STATIC
    assert eng._current == (15.0, 108.0)


def test_manual_moves_from_joystick():
    eng = SpoofEngine(DummyTransport(), lambda *a: None, lambda *a: None)
    eng.set_static((10.0, 106.0))
    eng.walk_speed = 1.3
    eng.set_joystick(90.0, 1.0)  # east
    fix = eng._advance(1.0)
    assert fix["lon"] > 106.0    # moved east
    assert eng._mode == Mode.MANUAL


# ── elevation feeds altitude ─────────────────────────────────────────────

def test_altitude_from_profile():
    eng = make_engine(LINE)
    eng.elevation = ElevationProfile([0.0, eng._poly.length], [100.0, 200.0])
    fix = eng._advance(0.0)  # at start
    assert abs(fix["altitude"] - 100.0) < 1.0


def test_altitude_default_without_profile():
    eng = make_engine(LINE)
    fix = eng._advance(0.0)
    assert fix["altitude"] == 10.0  # DEFAULT_ALTITUDE


# ── reconnect ────────────────────────────────────────────────────────────

def _armed(eng):
    """Put an idle engine into the state a live worker would see.

    `_reconnect` is a worker-private helper keyed by generation, so a direct
    unit test has to claim the current generation the way `_run` does.
    """
    eng._state = EngineState.RUNNING
    eng._generation += 1
    return eng._generation


def test_reconnect_retries_until_it_succeeds(monkeypatch):
    """
    The retry loop itself must be exercised.

    The previous version of this test handed the transport `connect_seq=[True]`
    — so it succeeded on the very first attempt and the loop, the backoff and
    the attempt counter were never executed at all, despite the name.
    """
    import core.engine as engmod
    monkeypatch.setattr(engmod, "RECONNECT_BASE_DELAY", 0.01)
    monkeypatch.setattr(engmod, "RECONNECT_MAX_DELAY", 0.01)

    states = []
    t = DummyTransport(connect_seq=[False, False, True])   # fails twice, then works
    eng = SpoofEngine(t, lambda *a: None, lambda *a: states.append(a))
    gen = _armed(eng)

    assert eng._reconnect(gen) is True
    assert t.connect_calls == 3, "must keep trying, not give up after one attempt"
    assert t.disconnects == 3, "each attempt tears the old link down first"
    assert eng.state is EngineState.RUNNING, "a healed link returns to RUNNING"
    # The user is told what is happening, once per attempt plus the recovery.
    assert any("lần 3" in s[0] for s in states)


def test_reconnect_can_wait_without_a_budget_and_preserves_last_fix(monkeypatch):
    import core.engine as engmod
    monkeypatch.setattr(engmod, "RECONNECT_BASE_DELAY", 0.0)

    class OvernightTransport:
        def __init__(self):
            self.connects = 0
            self.clear_flags = []
        def connect(self):
            self.connects += 1
            return self.connects >= 2
        def disconnect(self, clear_location=True):
            self.clear_flags.append(clear_location)
        def send_location(self, *a, **k):
            return True

    t = OvernightTransport()
    eng = SpoofEngine(t, lambda *a: None, lambda *a: None)
    eng.reconnect_budget_s = None
    gen = _armed(eng)
    assert eng._reconnect(gen) is True
    assert t.clear_flags == [False, False]


def test_reconnect_backoff_grows(monkeypatch):
    """Each failed attempt waits longer than the last, up to the ceiling."""
    import core.engine as engmod
    monkeypatch.setattr(engmod, "RECONNECT_BASE_DELAY", 0.02)
    monkeypatch.setattr(engmod, "RECONNECT_MAX_DELAY", 0.2)
    monkeypatch.setattr(engmod, "RECONNECT_BUDGET", 0.5)

    waits = []
    t = DummyTransport(connect_seq=[False] * 50)
    eng = SpoofEngine(t, lambda *a: None, lambda *a: None)
    gen = _armed(eng)
    real_sleep = eng._sleep

    def spy(seconds, generation):
        waits.append(seconds)
        return real_sleep(0.0, generation)

    eng._sleep = spy
    eng._reconnect(gen)

    assert len(waits) >= 3
    assert waits[1] > waits[0], f"backoff must grow: {waits[:3]}"
    assert max(waits) <= engmod.RECONNECT_MAX_DELAY + 1e-9, "ceiling respected"


def test_reconnect_gives_up_when_budget_spent(monkeypatch):
    import core.engine as engmod
    # Reconnect is time-budgeted: shrink the budget so "never comes back" ends
    # quickly instead of retrying for the full half hour.
    monkeypatch.setattr(engmod, "RECONNECT_BASE_DELAY", 0.05)
    monkeypatch.setattr(engmod, "RECONNECT_MAX_DELAY", 0.05)
    monkeypatch.setattr(engmod, "RECONNECT_BUDGET", 0.2)

    t = DummyTransport(connect_seq=[False] * 200)
    eng = SpoofEngine(t, lambda *a: None, lambda *a: None)
    gen = _armed(eng)

    assert eng._reconnect(gen) is False
    assert t.connect_calls >= 2, "it should have spent the budget on real attempts"
    assert t.disconnects == t.connect_calls


def test_reconnect_aborts_when_stopped(monkeypatch):
    """A stopped engine must not sit in the backoff loop."""
    import core.engine as engmod
    monkeypatch.setattr(engmod, "RECONNECT_BASE_DELAY", 0.0)
    t = DummyTransport(connect_seq=[False] * 20)
    eng = SpoofEngine(t, lambda *a: None, lambda *a: None)
    gen = _armed(eng)
    eng._generation += 1          # a stop happened: this worker is now stale

    assert eng._reconnect(gen) is False
    assert t.connect_calls == 0, "a stale worker must not touch the transport"


def test_reconnect_survives_a_transport_that_raises(monkeypatch):
    """connect() throwing is just another failed attempt, not a crash."""
    import core.engine as engmod
    monkeypatch.setattr(engmod, "RECONNECT_BASE_DELAY", 0.01)
    monkeypatch.setattr(engmod, "RECONNECT_MAX_DELAY", 0.01)
    monkeypatch.setattr(engmod, "RECONNECT_BUDGET", 0.3)

    class Explodes:
        def __init__(self):
            self.tries = 0
        def connect(self):
            self.tries += 1
            raise OSError("usb went away")
        def disconnect(self):
            raise OSError("and so did the teardown")
        def send_location(self, *a, **k):
            return True

    t = Explodes()
    eng = SpoofEngine(t, lambda *a: None, lambda *a: None)
    gen = _armed(eng)

    assert eng._reconnect(gen) is False      # no exception escapes
    assert t.tries >= 2


# ── full thread run ──────────────────────────────────────────────────────

def test_start_stop_thread_terminates():
    t = DummyTransport()
    eng = SpoofEngine(t, lambda *a: None, lambda *a: None)
    eng.set_route(LINE)
    eng.speed_ms = 5.0
    assert eng.start() is True
    time.sleep(0.4)
    assert len(t.fixes) > 0        # it pushed fixes
    eng.stop()
    assert not eng.running
    assert eng._thread is None
    assert eng.state is EngineState.IDLE
