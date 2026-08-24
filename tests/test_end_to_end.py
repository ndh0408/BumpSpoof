"""
End-to-end trips, with the network and the device faked but nothing else.

Every other test file checks one component. These run the whole chain the way a
real session does — pick a built-in tour, snap it, build an elevation profile,
play it to completion through a transport — and assert on the *stream of fixes
the device actually received*.

That stream is the product. A component can pass its own tests and still
produce a trip that teleports, stalls, or reports a speed nothing could
travel at; only looking at the output catches that.
"""

import math
import time

import pytest

from core.elevation import ElevationProfile
from core.engine import MAX_STEP_M, SpoofEngine
from core.geo import haversine
from core.models import EngineState
from core.route import Polyline

pytestmark = pytest.mark.integration


class RecordingDevice:
    """Stands in for a phone: records every fix, in order, with arrival time."""

    def __init__(self, fail_from=None, fail_until=None):
        self.fixes = []
        self.times = []
        self.attempts = 0
        self.connects = 0
        self.disconnects = 0
        # Windows are expressed over ATTEMPTS, not stored fixes: a failed send
        # appends nothing, so counting successes meant a window like
        # "fail attempt 5" never advanced and the link never came back.
        self._fail_from = fail_from
        self._fail_until = fail_until

    def connect(self):
        self.connects += 1
        return True

    def disconnect(self):
        self.disconnects += 1

    def send_location(self, lat, lon, alt=12.0, accuracy=8.0, bearing=0.0, speed=0.0):
        n = self.attempts
        self.attempts += 1
        if self._fail_from is not None and self._fail_from <= n < (
                self._fail_until if self._fail_until is not None else math.inf):
            return False
        self.fixes.append({"lat": lat, "lon": lon, "alt": alt,
                           "accuracy": accuracy, "bearing": bearing, "speed": speed})
        self.times.append(time.monotonic())
        return True

    def status(self):
        return ""

    # ── assertions about the whole stream ────────────────────────────────────

    @property
    def coords(self):
        return [(f["lat"], f["lon"]) for f in self.fixes]

    def biggest_jump(self):
        return max(
            (haversine(self.coords[i - 1], self.coords[i])
             for i in range(1, len(self.coords))),
            default=0.0,
        )


def run_to_completion(engine, device, timeout=20.0):
    """
    Play until the engine leaves an active state, then stop it.

    Returns the state it reached **on its own**, before `stop()` ran. That
    distinction is the whole point: `stop()` always lands on IDLE, so asserting
    on the state afterwards is a tautology — it passes whether the route
    finished, errored, or simply ran out of time. Callers want to know which.
    """
    engine.start()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and engine.state.is_active:
        time.sleep(0.02)
    reached = engine.state
    engine.stop()
    return reached


# ── a complete trip ───────────────────────────────────────────────────────

def test_a_whole_route_plays_and_finishes():
    """The simplest complete story: load points, run, arrive."""
    device = RecordingDevice()
    route = [(10.7769, 106.7009), (10.7800, 106.7100), (10.7850, 106.7200)]
    engine = SpoofEngine(device, lambda *a: None, lambda *a: None)
    engine.set_route(route)
    engine.speed_ms = 200.0        # cover ~2 km quickly
    engine.noise.sigma_m = 0.0     # exact positions, so assertions are exact

    end_state = run_to_completion(engine, device)

    assert end_state is EngineState.DONE,         f"the route should have run to its end; it stopped in {end_state}"
    assert len(device.fixes) > 3, "a route this long should take several fixes"

    start, finish = device.coords[0], device.coords[-1]
    assert haversine(start, route[0]) < 50, "did not begin at the start"
    assert haversine(finish, route[-1]) < 50, "did not arrive at the end"


def test_no_fix_ever_teleports():
    """
    Consecutive fixes must stay close.

    This is the property `tick_for` exists to guarantee — a fix landing 80 m
    from the last one reads as a teleport to the phone's location stack, which
    snaps the pin instead of animating movement. Here it is checked against the
    delivered stream rather than against the formula.
    """
    for speed in (1.4, 11.0, 30.0, 60.0):       # walking … 216 km/h
        device = RecordingDevice()
        engine = SpoofEngine(device, lambda *a: None, lambda *a: None)
        engine.set_route([(21.0, 105.80), (21.0, 105.95)])
        engine.speed_ms = speed
        engine.noise.sigma_m = 0.0
        engine.start()
        time.sleep(1.2)
        engine.stop()

        jump = device.biggest_jump()
        assert jump <= MAX_STEP_M * 3, \
            f"at {speed * 3.6:.0f} km/h the dot jumped {jump:.0f} m between fixes"


def test_reported_speed_matches_distance_actually_covered():
    """
    The speed in the fix must be the speed the coordinates imply.

    Two ways this drifts apart: a fixed sleep interval that accumulates
    latency, and a speed field written from configuration rather than from
    movement. Either one gives a phone a speedometer that disagrees with its
    own trail.
    """
    device = RecordingDevice()
    engine = SpoofEngine(device, lambda *a: None, lambda *a: None)
    # 120 m/s puts tick_for() at its 0.12 s floor, so two seconds is ~16 fixes.
    # At 25 m/s the interval is 0.5 s and the window held four — too few to say
    # anything about drift.
    engine.set_route([(16.0, 108.00), (16.0, 108.80)])   # ~86 km due east
    engine.speed_ms = 120.0
    engine.noise.sigma_m = 0.0
    engine.start()
    time.sleep(2.0)
    engine.stop()

    assert len(device.fixes) >= 8

    # Skip the first fix: it is emitted before any time has elapsed.
    span_m = haversine(device.coords[1], device.coords[-1])
    span_s = device.times[-1] - device.times[1]
    measured = span_m / span_s

    assert measured == pytest.approx(120.0, rel=0.25), \
        f"covered ground implies {measured:.1f} m/s, engine was set to 120.0"
    reported = [f["speed"] for f in device.fixes[1:]]
    assert all(s == pytest.approx(120.0, rel=0.05) for s in reported), \
        "the speed field disagrees with the configured speed"


def test_bearing_points_the_way_the_dot_is_moving():
    device = RecordingDevice()
    engine = SpoofEngine(device, lambda *a: None, lambda *a: None)
    engine.set_route([(16.0, 108.0), (16.0, 108.2)])      # due east → 90°
    engine.speed_ms = 100.0
    engine.noise.sigma_m = 0.0
    engine.start()
    time.sleep(0.8)
    engine.stop()

    bearings = [f["bearing"] for f in device.fixes]
    assert bearings, "no fixes recorded"
    assert all(abs(b - 90.0) < 5.0 for b in bearings), \
        f"heading east but bearings were {bearings[:5]}"


def test_altitude_follows_the_terrain_profile():
    device = RecordingDevice()
    route = [(22.3, 103.7), (22.4, 103.8)]
    engine = SpoofEngine(device, lambda *a: None, lambda *a: None)
    engine.set_route(route)
    length = Polyline(route).length
    # Climb from 300 m to 3143 m (Fansipan) along the route.
    engine.elevation = ElevationProfile([0.0, length], [300.0, 3143.0])
    engine.speed_ms = 3000.0     # ~14.5 km route; finish well inside the timeout
    engine.noise.sigma_m = 0.0

    end_state = run_to_completion(engine, device)
    assert end_state is EngineState.DONE,         f"route did not finish inside the timeout (ended {end_state})"

    alts = [f["alt"] for f in device.fixes]
    assert alts[0] == pytest.approx(300.0, abs=30.0), f"started at {alts[0]:.0f} m"
    assert alts[-1] == pytest.approx(3143.0, abs=60.0), f"ended at {alts[-1]:.0f} m"
    assert alts[-1] > alts[0], "the climb never happened"


# ── interruption and recovery ─────────────────────────────────────────────

def test_a_trip_survives_a_dropped_link_and_resumes_in_place(monkeypatch):
    """
    The behaviour a long trip depends on: lose the device, get it back, carry
    on from where you were — not from the start, and not teleported forward by
    the time spent reconnecting.
    """
    import core.engine as engmod
    monkeypatch.setattr(engmod, "RECONNECT_BASE_DELAY", 0.05)
    monkeypatch.setattr(engmod, "RECONNECT_MAX_DELAY", 0.05)

    device = RecordingDevice(fail_from=5, fail_until=7)   # two failed attempts
    engine = SpoofEngine(device, lambda *a: None, lambda *a: None)
    engine.set_route([(10.0, 106.0), (10.0, 106.60)])
    # 100 m/s = a 0.12 s tick, so attempt 5 arrives ~0.6 s in and there is
    # plenty of run left afterwards to prove playback resumed. At 30 m/s the
    # tick is 0.4 s and the failure landed right on the 2 s deadline.
    engine.speed_ms = 100.0
    engine.noise.sigma_m = 0.0
    engine.start()
    time.sleep(2.0)
    engine.stop()

    assert device.connects >= 1, "it never tried to reconnect"
    assert len(device.fixes) > 6, "playback did not resume after the drop"

    jump = device.biggest_jump()
    assert jump <= MAX_STEP_M * 4, \
        f"the dot jumped {jump:.0f} m across the reconnect — position was not held"


def test_a_link_that_reconnects_but_never_delivers_gives_up(monkeypatch):
    """
    The livelock this file found.

    A transport whose `connect()` succeeds while its pushes never land — the
    iOS stall shape, where the tunnel rebuilds fine but nothing reaches the
    phone — used to cycle reconnect → push → fail → reconnect forever, because
    each `_reconnect()` call was handed a fresh 30-minute budget. The trip was
    dead and the app reported "running" indefinitely.

    The budget is now measured from the last fix the device actually accepted,
    so repeated cycles share one deadline and the run ends.
    """
    import core.engine as engmod
    monkeypatch.setattr(engmod, "RECONNECT_BASE_DELAY", 0.02)
    monkeypatch.setattr(engmod, "RECONNECT_MAX_DELAY", 0.02)
    monkeypatch.setattr(engmod, "RECONNECT_BUDGET", 0.4)

    class ReconnectsButNeverDelivers:
        def __init__(self):
            self.connects = 0
        def connect(self):
            self.connects += 1
            return True                 # the link "comes back" every time…
        def disconnect(self):
            pass
        def send_location(self, *a, **k):
            return False                # …but nothing ever lands

    device = ReconnectsButNeverDelivers()
    engine = SpoofEngine(device, lambda *a: None, lambda *a: None)
    engine.set_route([(10.0, 106.0), (10.0, 106.1)])
    engine.speed_ms = 10.0

    engine.start()
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline and engine.state.is_active:
        time.sleep(0.02)

    assert engine.state is EngineState.ERROR, (
        f"ended in {engine.state} after {device.connects} reconnects — "
        "the engine is looping instead of giving up"
    )
    engine.stop()


def test_a_device_that_never_returns_ends_the_trip_cleanly(monkeypatch):
    import core.engine as engmod
    monkeypatch.setattr(engmod, "RECONNECT_BASE_DELAY", 0.02)
    monkeypatch.setattr(engmod, "RECONNECT_MAX_DELAY", 0.02)
    monkeypatch.setattr(engmod, "RECONNECT_BUDGET", 0.3)

    states = []
    device = RecordingDevice(fail_from=0)                # nothing ever lands
    engine = SpoofEngine(device, lambda *a: None,
                         lambda text, kind: states.append(kind))
    engine.set_route([(10.0, 106.0), (10.0, 106.1)])
    engine.speed_ms = 10.0

    engine.start()
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and engine.state.is_active:
        time.sleep(0.02)

    assert engine.state is EngineState.ERROR, f"ended in {engine.state}"
    assert "error" in states, "the user was never told the trip had ended"
    engine.stop()
    assert engine.state is EngineState.IDLE


# ── a real built-in tour ──────────────────────────────────────────────────

def test_a_builtin_tour_plays_without_snapping():
    """
    Uses real place data, so it catches a tour whose waypoints are unusable —
    the kind of breakage that only shows up with the actual dataset.
    """
    from core.tours import get_tour, tour_names

    name = next(n for n in tour_names() if "Đà Nẵng" in n)
    points = get_tour(name)
    assert points and len(points) >= 2

    device = RecordingDevice()
    engine = SpoofEngine(device, lambda *a: None, lambda *a: None)
    engine.set_route(points)
    engine.speed_ms = 3000.0        # rush through it
    engine.noise.sigma_m = 0.0

    end_state = run_to_completion(engine, device, timeout=25.0)

    assert end_state is EngineState.DONE,         f"the tour did not play to its end (ended {end_state})"
    assert device.fixes, "the tour produced no fixes at all"
    for f in device.fixes:
        assert -90 <= f["lat"] <= 90 and -180 <= f["lon"] <= 180
        assert math.isfinite(f["lat"]) and math.isfinite(f["lon"])


@pytest.mark.parametrize("name_fragment", ["Hà Nội", "Sài Gòn", "Huế", "Hạ Long"])
def test_every_builtin_tour_has_usable_geometry(name_fragment):
    """
    A built-in tour with fewer than two points loads silently and does nothing.

    `get_tour` returns None for an empty list, which the UI then treats as "not
    a built-in tour" and falls through to the saved-tour lookup — so the button
    appears to work and nothing happens.
    """
    from core.tours import get_tour, tour_names

    name = next(n for n in tour_names() if name_fragment in n)
    points = get_tour(name)
    assert points is not None, f"{name!r} resolved to nothing"
    assert len(points) >= 2, f"{name!r} has only {len(points)} point(s)"
    assert Polyline(points).length > 0, f"{name!r} has zero length"
    for lat, lon in points:
        assert 8.0 <= lat <= 24.0, f"{name!r} has a point outside Vietnam: {lat}"
        assert 102.0 <= lon <= 110.0, f"{name!r} has a point outside Vietnam: {lon}"


# ── noise behaves over a whole trip ───────────────────────────────────────

def test_noise_stays_bounded_across_a_long_trip():
    """
    Noise must wander, not drift.

    An unbounded random walk slowly pulls the whole trip off the road; the
    per-fix jitter would still look fine in isolation.
    """
    device = RecordingDevice()
    route = [(10.0, 106.0), (10.0, 106.05)]
    clean = Polyline(route)

    engine = SpoofEngine(device, lambda *a: None, lambda *a: None)
    engine.set_route(route)
    engine.speed_ms = 100.0        # 0.12 s tick, so 2.5 s is ~20 fixes
    engine.noise.sigma_m = 5.0
    engine.start()
    time.sleep(2.5)
    engine.stop()

    assert len(device.fixes) > 10
    # Every fix must stay near the line it is meant to be following.
    worst = 0.0
    for lat, lon in device.coords:
        # Cheap nearest-point estimate: the route is a straight east-west line.
        nearest, _ = clean.sample(
            max(0.0, min(clean.length, haversine(route[0], (route[0][0], lon))))
        )
        worst = max(worst, haversine((lat, lon), nearest))
    assert worst < 25.0, f"noise drifted {worst:.1f} m off the route"
