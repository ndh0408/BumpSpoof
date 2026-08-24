"""
Stay mode + fix telemetry semantics — deterministic, no real sleeps.

The engine reads time through core.engine.time.monotonic, so tests swap that
module attribute for a controllable fake. Nothing here sleeps more than a few
milliseconds of wall time regardless of how much "engine time" passes.
"""

import threading
import time as real_time

import pytest

import core.engine as engine_mod
from core.engine import TICK, SpoofEngine, StayProfile


class FakeClock:
    def __init__(self):
        self.now = 1000.0
        self.lock = threading.Lock()

    def monotonic(self):
        with self.lock:
            return self.now

    def advance(self, seconds):
        with self.lock:
            self.now += seconds


@pytest.fixture()
def clock(monkeypatch):
    clk = FakeClock()
    monkeypatch.setattr(engine_mod.time, "monotonic", clk.monotonic)
    return clk


class FakeTransport:
    """Scriptable link: records pushes, can ack or fail on demand."""

    name = "fake"
    supports_ack = False

    def __init__(self):
        self.pushes = []
        self.fail_next = False
        self.last_send_accepted = None

    def connect(self):
        return True

    def disconnect(self, clear_location=True):
        pass

    def send_location(self, lat, lon, alt=12.0, accuracy=8.0,
                      bearing=0.0, speed=0.0):
        self.pushes.append((lat, lon))
        if self.fail_next:
            self.fail_next = False
            return False
        return True

    def backend_status(self):
        return {"last_error_code": ""}


@pytest.fixture()
def engine():
    transport = FakeTransport()
    eng = SpoofEngine(transport, on_update=lambda f, m: None,
                      on_state=lambda t, k: None)
    eng.noise.sigma_m = 0.0            # deterministic coordinates
    return eng, transport


# ── StayProfile basics ───────────────────────────────────────────────────────

def test_stay_defaults_are_safe():
    p = StayProfile()
    assert p.enabled is False
    assert p.tick_seconds == pytest.approx(1.5)
    assert p.duration_seconds is None          # hold until Stop


def test_stay_tick_only_applies_to_static(engine, clock):
    """ROUTE cadence must never be slowed down by an armed Stay profile."""
    eng, _ = engine
    eng.stay.enabled = True
    eng.stay.tick_seconds = 1.5
    # STATIC: gentle refresh rate wins.
    eng.set_static((10.0, 106.0))
    assert eng._current_tick({"speed": 0.0}) == pytest.approx(1.5)
    # MOVING: speed-based cadence wins, even though stay is enabled.
    assert eng._current_tick({"speed": 24.0}) == pytest.approx(
        engine_mod.tick_for(24.0))
    assert eng._current_tick({"speed": 300.0}) == pytest.approx(
        engine_mod.tick_for(300.0))          # the fast tail stays fast
    eng.stay.enabled = False
    assert eng._current_tick({"speed": 0.0}) == pytest.approx(TICK)


def test_target_change_resets_stay_timer(engine, clock):
    eng, _ = engine
    eng.stay.enabled = True
    eng.set_static((10.0, 106.0))
    clock.advance(120.0)
    eng.teleport((11.0, 107.0))                # a NEW target restarts the hold
    tel = eng.telemetry()
    assert tel["stay_elapsed_s"] == pytest.approx(0.0, abs=1e-6)


# ── counters / streaks ──────────────────────────────────────────────────────

def test_success_then_failure_breaks_streak(engine, clock):
    eng, tr = engine
    for _ in range(3):
        eng._record_fix_outcome(True)
    assert eng.consecutive_successful == 3
    assert eng.successful_fix_total == 3
    eng._record_fix_outcome(False)
    assert eng.consecutive_successful == 0
    assert eng.failed_fix_total == 1
    assert eng.successful_fix_total == 3       # totals never decrease


def test_reconnect_keeps_stay_elapsed_but_resets_streak(engine, clock):
    eng, _ = engine
    eng.stay.enabled = True
    eng.set_static((10.0, 106.0))
    eng._record_fix_outcome(True)
    clock.advance(30.0)
    eng._record_fix_outcome(True)
    before = eng.telemetry()
    assert before["consecutive_successful"] == 2
    elapsed_before = before["stay_elapsed_s"]
    # The link drops and we enter RECONNECTING — exactly what _reconnect does
    # to the shared bookkeeping before its retry loop.
    with eng._lock:
        eng.consecutive_successful = 0
        eng.reconnecting = True
    clock.advance(10.0)
    tel = eng.telemetry()
    assert tel["consecutive_successful"] == 0
    assert tel["stay_elapsed_s"] > elapsed_before   # hold timer keeps running
    assert tel["reconnecting"] is True
    assert tel["reconnect_attempts"] == 0           # attempt not counted yet


def test_new_session_resets_counters(engine, clock):
    eng, tr = engine
    eng._record_fix_outcome(True)
    eng._record_fix_outcome(False)
    assert eng.successful_fix_total == 1 and eng.failed_fix_total == 1
    with eng._lock:
        eng._reset_session_counters()
    assert eng.successful_fix_total == 0
    assert eng.failed_fix_total == 0
    assert eng.last_error_code == ""
    assert eng.reconnecting is False
    assert eng.reconnect_attempts == 0


# ── ack vs best-effort honesty ───────────────────────────────────────────────

class AckingTransport(FakeTransport):
    supports_ack = True


def test_acked_fix_counts_as_successful():
    tr = AckingTransport()
    eng = SpoofEngine(tr, on_update=lambda f, m: None, on_state=lambda t, k: None)
    tr.last_send_accepted = True               # the phone confirmed the fix
    eng._record_fix_outcome(True)
    tel = eng.telemetry()
    assert tel["successful_fix_total"] == 1
    assert tel["fix_counting"] == "ack"
    assert tel["unconfirmed_fix_total"] == 0


def test_rejected_fix_counts_as_failed():
    from core.transport.status import ErrorCode
    tr = AckingTransport()
    eng = SpoofEngine(tr, on_update=lambda f, m: None, on_state=lambda t, k: None)
    tr.last_send_accepted = False              # sent fine, phone refused it
    eng._record_fix_outcome(True)
    tel = eng.telemetry()
    assert tel["failed_fix_total"] == 1
    assert tel["successful_fix_total"] == 0
    assert tel["last_error_code"] == ErrorCode.LOCATION_REJECTED.value


def test_unacknowledged_fix_is_unconfirmed_not_failed():
    tr = AckingTransport()
    eng = SpoofEngine(tr, on_update=lambda f, m: None, on_state=lambda t, k: None)
    tr.last_send_accepted = None               # ack never arrived in time
    eng._record_fix_outcome(True)
    tel = eng.telemetry()
    assert tel["unconfirmed_fix_total"] == 1
    assert tel["successful_fix_total"] == 0
    assert tel["failed_fix_total"] == 0


def test_no_ack_link_labels_itself_best_effort(engine, clock):
    eng, _ = engine
    eng._record_fix_outcome(True)
    assert eng.telemetry()["fix_counting"] == "best_effort"
    assert eng.telemetry()["successful_fix_total"] == 1


# ── stay timer completion ────────────────────────────────────────────────────

def test_stay_completion_announces_once_and_keeps_running(engine, clock):
    eng, _ = engine
    events = []
    eng._on_state = lambda text, kind: events.append((text, kind))
    eng.stay.enabled = True
    eng.stay.duration_seconds = 180.0
    eng.set_static((10.0, 106.0))
    eng._check_stay_timer()                    # nothing yet
    assert not any("hoàn tất" in t.lower() for t, _ in events)
    clock.advance(181.0)
    eng._check_stay_timer()
    assert len([e for e in events if "hoàn tất" in e[0].lower()]) == 1
    # Announcement kind must NOT be "done"/"error" — those stop the run.
    kind = [k for t, k in events if "hoàn tất" in t.lower()][0]
    assert kind not in ("done", "error")
    # A second check must not repeat the toast.
    clock.advance(60.0)
    eng._check_stay_timer()
    assert len([e for e in events if "hoàn tất" in e[0].lower()]) == 1


def test_stay_unlimited_never_announces(engine, clock):
    eng, _ = engine
    eng.stay.enabled = True
    eng.stay.duration_seconds = None
    eng.set_static((10.0, 106.0))
    clock.advance(10 ** 7)
    eng._check_stay_timer()
    assert eng.stay._announced is False


def test_stay_remaining_reported_until_done(engine, clock):
    eng, _ = engine
    eng.stay.enabled = True
    eng.stay.duration_seconds = 300.0
    eng.set_static((10.0, 106.0))
    clock.advance(123.0)
    tel = eng.telemetry()
    assert tel["stay_remaining_s"] == pytest.approx(177.0, abs=1e-3)
    clock.advance(500.0)
    assert eng.telemetry()["stay_remaining_s"] == 0.0


# ── live worker integration (short, real-thread smoke) ──────────────────────

def test_worker_pushes_with_stay_cadence_and_updates_counters(clock):
    """Real worker thread, tiny windows: fixes land, counters move."""
    tr = FakeTransport()
    eng = SpoofEngine(tr, on_update=lambda f, m: None, on_state=lambda t, k: None)
    eng.noise.sigma_m = 0.0
    eng.stay.enabled = True
    eng.stay.tick_seconds = 0.05               # fast enough for CI, slow path
    eng.set_static((10.0, 106.0))
    assert eng.start() is True
    deadline = real_time.monotonic() + 3.0
    while eng.successful_fix_total < 3 and real_time.monotonic() < deadline:
        real_time.sleep(0.01)
    eng.stop(timeout=2.0)
    assert eng.successful_fix_total >= 3
    assert len(tr.pushes) >= 3
    # No stale worker may push after Stop (generation guard regression).
    pushes_at_stop = len(tr.pushes)
    real_time.sleep(0.15)
    assert len(tr.pushes) == pushes_at_stop
