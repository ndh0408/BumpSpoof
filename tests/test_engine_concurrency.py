"""
Concurrency contract of the movement engine.

The engine is the only genuinely multi-threaded component in the app, and it
drives a physical device: two workers racing means two streams of conflicting
GPS fixes going to one phone. Before this file the suite had a single
start→sleep→stop test, so none of the properties below were checked.

The rule these tests all circle is: **at most one worker may push a fix, and
only while it is the current one.** Everything else — restart, shutdown, stop
during a reconnect backoff, a stop whose join times out — is a consequence.
"""

import threading
import time

from core.engine import SpoofEngine
from core.models import EngineState

LINE = [(10.0, 106.0), (10.0, 106.05)]


class ThreadTracker:
    """A transport that records which thread each fix came from."""

    def __init__(self, send_delay=0.0):
        self.threads = []
        self.fixes = []
        self.connects = 0
        self.disconnects = 0
        self._delay = send_delay
        self._lock = threading.Lock()

    def connect(self):
        self.connects += 1
        return True

    def disconnect(self):
        self.disconnects += 1

    def send_location(self, *a, **k):
        # Record the caller BEFORE the artificial delay, so a test that wedges
        # the transport can still see which worker is stuck inside it.
        with self._lock:
            self.threads.append(threading.current_thread().name)
        if self._delay:
            time.sleep(self._delay)
        with self._lock:
            self.fixes.append(a)
        return True

    def status(self):
        return ""

    @property
    def distinct_threads(self):
        with self._lock:
            return set(self.threads)


def make(transport, **kw):
    eng = SpoofEngine(transport, lambda *a: None, lambda *a: None)
    eng.set_route(LINE)
    eng.speed_ms = kw.pop("speed_ms", 5.0)
    for k, v in kw.items():
        setattr(eng, k, v)
    return eng


# ── one worker, always ────────────────────────────────────────────────────

def test_second_start_is_refused_while_running():
    t = ThreadTracker()
    eng = make(t)
    try:
        assert eng.start() is True
        assert eng.start() is False, "a running engine must refuse to start again"
        assert eng.start() is False
        time.sleep(0.3)
        assert len(t.distinct_threads) == 1, \
            f"exactly one worker may send fixes, saw {t.distinct_threads}"
    finally:
        eng.stop()


def test_concurrent_starts_produce_one_worker():
    """Eight threads press Play at once; one worker must win."""
    t = ThreadTracker()
    eng = make(t)
    barrier = threading.Barrier(8)
    wins = []

    def press():
        barrier.wait()
        wins.append(eng.start())

    threads = [threading.Thread(target=press) for _ in range(8)]
    try:
        for th in threads:
            th.start()
        for th in threads:
            th.join(5)
        time.sleep(0.3)
        assert sum(1 for w in wins if w) == 1, f"exactly one start may win: {wins}"
        assert len(t.distinct_threads) == 1, \
            f"one worker only, saw {t.distinct_threads}"
    finally:
        eng.stop()


def test_stop_whose_join_times_out_still_neuters_the_old_worker():
    """
    The bug this file was written for.

    `stop()` joined with a timeout and then cleared the thread handle. A worker
    wedged inside a slow transport call outlived that timeout, so the next
    `start()` spawned a second worker while the first was still alive and both
    pushed fixes to the same device.

    The generation stamp fixes it: the abandoned worker finds itself stale the
    moment its slow call returns, and exits without sending anything further.
    """
    t = ThreadTracker(send_delay=1.2)          # far longer than the join timeout
    eng = make(t, speed_ms=100.0)
    assert eng.start() is True
    time.sleep(0.3)                            # let it get stuck inside send()

    first_worker = set(t.distinct_threads)
    assert first_worker, "the first worker should already be inside send()"

    eng.stop(timeout=0.2)                      # join WILL expire here
    assert eng.state is EngineState.IDLE

    calls_at_stop = len(t.threads)
    assert eng.start() is True                 # second run, old thread may live on
    new_worker = eng._thread
    time.sleep(1.8)                            # outlive the wedged 1.2 s send
    try:
        after = t.threads[calls_at_stop:]
        assert after, "the new run must actually be running"
        assert new_worker is not None and new_worker.name in after

        # The decisive check: whatever the old thread does once its slow call
        # returns, it must never enter send_location again.
        stale = [name for name in after if name in first_worker]
        assert not stale, \
            f"a stopped worker pushed {len(stale)} more fixes: {set(stale)}"
    finally:
        eng.stop()


def test_stop_is_idempotent():
    t = ThreadTracker()
    eng = make(t)
    eng.start()
    time.sleep(0.2)
    eng.stop()
    eng.stop()
    eng.stop()
    assert eng.state is EngineState.IDLE
    assert not eng.running


def test_stop_before_start_is_harmless():
    eng = make(ThreadTracker())
    eng.stop()
    assert eng.state is EngineState.IDLE


def test_no_fix_is_sent_after_stop_returns():
    """Stop means stop: the device must stop receiving immediately."""
    t = ThreadTracker()
    eng = make(t)
    eng.start()
    time.sleep(0.35)
    eng.stop()
    settled = len(t.fixes)
    time.sleep(0.5)
    assert len(t.fixes) == settled, \
        f"{len(t.fixes) - settled} fixes arrived after stop() returned"


# ── restart ───────────────────────────────────────────────────────────────

def test_restart_cycles_cleanly():
    t = ThreadTracker()
    eng = make(t)
    for _ in range(5):
        assert eng.start() is True
        time.sleep(0.15)
        eng.stop()
        assert eng.state is EngineState.IDLE
        assert eng._thread is None
    time.sleep(0.2)
    # `<= 5` could not fail: only five workers were ever created. The property
    # worth asserting is that each run actually ran, and that no two of them
    # were ever alive together.
    assert len(t.distinct_threads) == 5, (
        f"expected one worker per run, saw {len(t.distinct_threads)}: "
        f"{t.distinct_threads}"
    )
    assert not [th for th in threading.enumerate()
                if th.name.startswith("bumpspoof-engine") and th.is_alive()
                and th.name in t.distinct_threads], "a worker outlived its run"


def test_alive_worker_count_never_exceeds_one():
    t = ThreadTracker()
    eng = make(t)
    seen = []
    try:
        for _ in range(6):
            eng.start()
            worker = eng._thread
            seen.append(worker)
            time.sleep(0.08)
            alive = [th for th in seen if th is not None and th.is_alive()]
            assert len(alive) <= 1, f"{len(alive)} engine threads alive: {alive}"
            eng.stop()
    finally:
        eng.stop()


# ── pause / resume ────────────────────────────────────────────────────────

def test_pause_stops_the_stream_and_resume_restarts_it():
    # 100 m/s puts tick_for() at its 0.12 s floor, so a 0.4 s window holds
    # several fixes and "did the stream stop?" is actually measurable.
    t = ThreadTracker()
    eng = make(t, speed_ms=100.0)
    try:
        eng.start()
        time.sleep(0.3)
        assert len(t.fixes) > 0

        eng.pause(True)
        assert eng.state is EngineState.PAUSED
        assert eng.paused is True
        time.sleep(0.05)                 # let the worker notice
        paused_at = len(t.fixes)
        time.sleep(0.4)
        assert len(t.fixes) - paused_at <= 1, "a paused engine must not keep sending"

        eng.resume()
        assert eng.state is EngineState.RUNNING
        time.sleep(0.4)
        assert len(t.fixes) > paused_at + 1, "resume must restart the stream"
    finally:
        eng.stop()


def test_stop_while_paused():
    t = ThreadTracker()
    eng = make(t)
    eng.start()
    time.sleep(0.2)
    eng.pause(True)
    eng.stop()
    assert eng.state is EngineState.IDLE
    assert not eng.running


def test_pause_on_an_idle_engine_is_ignored():
    eng = make(ThreadTracker())
    eng.pause(True)
    assert eng.state is EngineState.IDLE, "pausing a stopped engine is meaningless"


# ── stop during reconnect ─────────────────────────────────────────────────

def test_stop_during_reconnect_backoff_is_prompt(monkeypatch):
    """
    Stop must not wait out a 60-second backoff.

    The reconnect loop sleeps on an Event rather than time.sleep(), so a stop
    cuts the wait short instead of queueing behind it.
    """
    import core.engine as engmod
    monkeypatch.setattr(engmod, "RECONNECT_BASE_DELAY", 30.0)
    monkeypatch.setattr(engmod, "RECONNECT_MAX_DELAY", 30.0)

    class DropsThenHangs:
        def __init__(self):
            self.connects = 0
            self.entered = threading.Event()
        def connect(self):
            self.connects += 1
            return False
        def disconnect(self):
            # Reached at the top of every retry, i.e. before the long backoff
            # sleep — which is exactly the moment the test wants to stop in.
            self.entered.set()
        def send_location(self, *a, **k):
            return False           # link is down from the first fix

    t = DropsThenHangs()
    eng = SpoofEngine(t, lambda *a: None, lambda *a: None)
    eng.set_route(LINE)
    eng.start()
    assert t.entered.wait(5), "engine should have entered reconnect"
    assert eng.state is EngineState.RECONNECTING

    began = time.monotonic()
    eng.stop(timeout=5.0)
    elapsed = time.monotonic() - began

    assert elapsed < 3.0, f"stop took {elapsed:.1f}s — it waited out the backoff"
    assert eng.state is EngineState.IDLE


def test_engine_reports_reconnecting_state(monkeypatch):
    import core.engine as engmod
    monkeypatch.setattr(engmod, "RECONNECT_BASE_DELAY", 0.05)
    monkeypatch.setattr(engmod, "RECONNECT_MAX_DELAY", 0.05)

    seen = []

    class Flaky:
        def __init__(self):
            self.sends = 0
        def connect(self):
            return True
        def disconnect(self):
            pass
        def send_location(self, *a, **k):
            self.sends += 1
            return self.sends > 3     # first three fail, then it heals

    eng = SpoofEngine(Flaky(), lambda *a: None,
                      lambda text, kind: seen.append(kind))
    eng.set_route(LINE)
    eng.start()
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and "ok" not in seen:
        time.sleep(0.05)
    eng.stop()
    assert "warn" in seen, "the user must be told the link dropped"
    assert "ok" in seen, "and told when it came back"


# ── route completion ──────────────────────────────────────────────────────

def test_finished_route_lands_in_done_and_stops_sending():
    t = ThreadTracker()
    eng = SpoofEngine(t, lambda *a: None, lambda *a: None)
    eng.set_route(LINE)
    eng.speed_ms = 5000.0            # cross the 5 km line almost immediately
    eng.start()

    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and eng.state is not EngineState.DONE:
        time.sleep(0.02)

    assert eng.state is EngineState.DONE, f"ended in {eng.state}"
    settled = len(t.fixes)
    time.sleep(0.3)
    assert len(t.fixes) == settled, "a finished route must stop pushing fixes"
    eng.stop()
    assert eng.state is EngineState.IDLE


def test_start_after_done_is_allowed():
    t = ThreadTracker()
    eng = SpoofEngine(t, lambda *a: None, lambda *a: None)
    eng.set_route(LINE)
    eng.speed_ms = 5000.0
    eng.start()
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and eng.state is not EngineState.DONE:
        time.sleep(0.02)
    assert eng.state is EngineState.DONE

    eng.set_route(LINE)              # a fresh route re-arms it
    try:
        assert eng.start() is True, "a finished engine must be reusable"
        time.sleep(0.15)
        assert eng.state.is_active
    finally:
        eng.stop()


# ── mutation while running ────────────────────────────────────────────────

def test_set_route_while_running_does_not_corrupt_progress():
    """
    Swapping the route mid-run is a real UI action (load a tour while playing).

    `_meta()` reads `_traveled` and `_poly` together; taking them without the
    lock could report a percentage from the old distance against the new
    length, which is how a progress bar reaches 4000%.
    """
    t = ThreadTracker()
    eng = make(t, speed_ms=200.0)
    stop = threading.Event()
    bad = []

    def swap():
        routes = [LINE, [(21.0, 105.8), (21.0, 105.9)], [(10.0, 106.0), (10.0, 106.3)]]
        i = 0
        while not stop.is_set():
            eng.set_route(routes[i % len(routes)])
            i += 1
            time.sleep(0.005)

    def watch():
        while not stop.is_set():
            m = eng._meta()
            if not (0 <= m["pct"] <= 100):
                bad.append(m["pct"])
            if m["traveled_m"] < 0 or m["eta_s"] < 0:
                bad.append(m)
            time.sleep(0.002)

    eng.start()
    workers = [threading.Thread(target=swap), threading.Thread(target=watch)]
    for w in workers:
        w.start()
    time.sleep(1.0)
    stop.set()
    for w in workers:
        w.join(5)
    eng.stop()

    assert not bad, f"meta went out of range under concurrent set_route: {bad[:5]}"


def test_teleport_while_running_is_applied():
    t = ThreadTracker()
    eng = make(t, speed_ms=1.0)
    try:
        eng.start()
        time.sleep(0.25)
        eng.teleport((21.0285, 105.8542))       # Hà Nội
        time.sleep(0.35)
        lat, lon = t.fixes[-1][0], t.fixes[-1][1]
        assert abs(lat - 21.0285) < 0.01 and abs(lon - 105.8542) < 0.01, \
            f"teleport not applied, last fix was {lat}, {lon}"
    finally:
        eng.stop()


# ── shutdown ──────────────────────────────────────────────────────────────

def test_shutdown_while_spoofing_leaves_no_live_thread():
    """Closing the app mid-trip must not leave a worker running."""
    t = ThreadTracker()
    eng = make(t)
    eng.start()
    worker = eng._thread
    assert worker is not None
    time.sleep(0.25)
    eng.stop()

    # Assert on THIS engine's worker, not on every thread whose name starts
    # with the prefix: other tests in this module deliberately leave a wedged
    # worker behind, and enumerate() would pick those up too.
    worker.join(timeout=3)
    assert not worker.is_alive(), f"engine thread survived shutdown: {worker}"


def test_stop_called_from_inside_a_callback_does_not_deadlock():
    """
    The UI stops the engine from an on_state callback, which runs on the engine
    thread. Joining yourself would hang the app forever.
    """
    t = ThreadTracker()
    done = threading.Event()
    eng = SpoofEngine(t, lambda *a: None, lambda *a: None)

    def on_update(fix, meta):
        if len(t.fixes) >= 3 and not done.is_set():
            eng.stop(timeout=1.0)      # called ON the engine thread
            done.set()

    eng._on_update = on_update
    eng.set_route(LINE)
    eng.speed_ms = 5.0
    eng.start()

    assert done.wait(5), "callback never ran — engine may be wedged"
    time.sleep(0.3)
    assert eng.state is EngineState.IDLE


def test_callback_that_raises_does_not_kill_the_trip():
    """A broken UI callback must not silently end playback."""
    t = ThreadTracker()

    def explode(*a, **k):
        raise RuntimeError("UI blew up")

    eng = SpoofEngine(t, explode, explode)
    eng.set_route(LINE)
    eng.speed_ms = 100.0          # 0.12 s tick, so 0.5 s is several fixes
    try:
        eng.start()
        time.sleep(0.5)
        assert len(t.fixes) > 2, "playback stopped when the UI callback raised"
        assert eng.state is EngineState.RUNNING
    finally:
        eng.stop()
