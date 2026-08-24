"""
The UI threading contract.

Two rules, both of which the app broke before this file existed:

  1. A worker thread never touches a widget and never calls `after()`.
  2. Whatever a worker wants done on screen goes through the dispatcher, which
     drains on the Tk thread.

The failure mode for breaking rule 1 is the reason it needs a test: calling
into Tcl from the wrong thread usually works, and when it does not it takes the
interpreter down with no Python traceback — so it reads as a hardware fault
rather than a threading bug, and never gets fixed.
"""

import threading
import time

import pytest

ctk = pytest.importorskip("customtkinter")

from ui.dispatcher import UiDispatcher, snapshot  # noqa: E402


@pytest.fixture
def root(live_app):
    """
    A widget to hang the dispatcher on — the session's single Tk root.

    These tests only need something with `.after()`. They used to build their
    own `tkinter.Tk()`, which is the second root in the process and therefore
    fails; the fixture turned that into a skip, so the whole file quietly
    stopped running. See the `live_app` note in conftest.py.
    """
    return live_app


def pump(root, seconds=0.5):
    """Run the Tk event loop for a while without blocking on mainloop()."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        root.update()
        time.sleep(0.01)


# ── dispatcher basics ─────────────────────────────────────────────────────

def test_post_runs_on_the_tk_thread(root):
    d = UiDispatcher(root, interval_ms=10)
    d.start()
    main_thread = threading.current_thread()
    ran_on = []

    def worker():
        d.post(lambda: ran_on.append(threading.current_thread()))

    t = threading.Thread(target=worker)
    t.start()
    t.join(2)
    pump(root)
    d.stop()

    assert ran_on, "the posted callable never ran"
    assert ran_on[0] is main_thread, \
        f"callback ran on {ran_on[0].name}, not the Tk thread"


def test_post_preserves_order(root):
    d = UiDispatcher(root, interval_ms=10)
    d.start()
    seen = []
    for i in range(50):
        d.post(lambda i=i: seen.append(i))
    pump(root)
    d.stop()
    assert seen == list(range(50))


def test_post_latest_coalesces_to_the_newest(root):
    """
    The engine emits ~8 fixes a second and the canvas cannot redraw that fast.

    Only the newest pending update for a key should survive, or the UI spends
    the trip rendering positions the dot has already left.
    """
    d = UiDispatcher(root, interval_ms=20)
    d.start()
    rendered = []
    for i in range(200):
        d.post_latest("fix", lambda i=i: rendered.append(i))
    pump(root, 0.3)
    d.stop()

    assert rendered, "nothing was rendered"
    assert len(rendered) < 10, f"coalescing failed, rendered {len(rendered)}"
    assert rendered[-1] == 199, "the newest update must be the one that lands"


def test_post_latest_keeps_different_keys_apart(root):
    d = UiDispatcher(root, interval_ms=10)
    d.start()
    seen = set()
    d.post_latest("a", lambda: seen.add("a"))
    d.post_latest("b", lambda: seen.add("b"))
    pump(root)
    d.stop()
    assert seen == {"a", "b"}


def test_a_raising_callback_does_not_stop_the_pump(root):
    """One bad callback must not freeze every future update in the app."""
    d = UiDispatcher(root, interval_ms=10)
    errors = []
    d.start(on_error=errors.append)
    after = []

    def explode():
        raise RuntimeError("bad callback")

    d.post(explode)
    d.post(lambda: after.append("still alive"))
    pump(root)
    d.stop()

    assert errors and isinstance(errors[0], RuntimeError)
    assert after == ["still alive"], "the pump died on the first exception"


def test_stop_drops_pending_work(root):
    d = UiDispatcher(root, interval_ms=10)
    d.start()
    ran = []
    d.post(lambda: ran.append(1))
    d.post_latest("k", lambda: ran.append(2))
    d.stop()
    pump(root, 0.2)
    assert ran == [], "work queued before stop() must not run afterwards"


def test_post_after_stop_is_ignored(root):
    d = UiDispatcher(root, interval_ms=10)
    d.start()
    d.stop()
    ran = []
    d.post(lambda: ran.append(1))
    d.post_latest("k", lambda: ran.append(2))
    pump(root, 0.2)
    assert ran == []


def test_start_is_idempotent(root):
    d = UiDispatcher(root, interval_ms=10)
    d.start()
    d.start()
    d.start()
    seen = []
    d.post(lambda: seen.append(1))
    pump(root, 0.2)
    d.stop()
    assert seen == [1], f"a callable ran {len(seen)} times — duplicate pumps"


def test_many_threads_posting_concurrently(root):
    d = UiDispatcher(root, interval_ms=5)
    d.start()
    got = []
    barrier = threading.Barrier(8)

    def worker(n):
        barrier.wait()
        for i in range(25):
            d.post(lambda n=n, i=i: got.append((n, i)))

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(5)
    pump(root, 1.0)
    d.stop()

    assert len(got) == 200, f"lost updates: {len(got)}/200"
    for n in range(8):
        own = [i for m, i in got if m == n]
        assert own == list(range(25)), f"thread {n} arrived out of order"


# ── snapshot ──────────────────────────────────────────────────────────────

def test_snapshot_reads_every_getter():
    values = snapshot({"a": lambda: 1, "b": lambda: "two", "c": lambda: True})
    assert values == {"a": 1, "b": "two", "c": True}


def test_snapshot_survives_a_getter_that_raises():
    """A missing widget must not abort the whole start sequence."""
    def boom():
        raise RuntimeError("widget is gone")

    values = snapshot({"ok": lambda: 5, "bad": boom})
    assert values == {"ok": 5, "bad": None}


# ── the app's own contract ────────────────────────────────────────────────

def test_engine_callbacks_never_touch_tk_directly():
    """
    `_on_update` and `_on_state` run on the engine thread.

    Anything they do must land on the dispatcher, so the assertion here is that
    calling them from a non-Tk thread neither raises nor mutates a widget.
    """
    import ui.app as appmod

    posted = []

    class FakeDispatch:
        def post(self, fn):
            posted.append(("post", fn))
        def post_latest(self, key, fn):
            posted.append(("latest", fn))

    app = appmod.BumpSpoofApp.__new__(appmod.BumpSpoofApp)
    app.dispatch = FakeDispatch()

    fix = {"lat": 10.0, "lon": 106.0, "speed": 5.0, "altitude": 12.0,
           "bearing": 90.0, "accuracy": 6.0}
    meta = {"mode": "route", "pct": 42, "eta_s": 60.0, "resting": False}

    errors = []

    def worker():
        try:
            app._on_update(fix, meta)
            app._on_state("thử", "info")
        except Exception as exc:
            errors.append(exc)

    t = threading.Thread(target=worker)
    t.start()
    t.join(2)

    assert not errors, f"engine callback raised off the Tk thread: {errors}"
    assert [kind for kind, _ in posted] == ["latest", "post"], \
        "position updates must coalesce; state changes must not"


def test_engine_callbacks_defer_every_widget_access():
    """
    Not one widget may be touched *while still on the engine thread*.

    The distinction matters: the callables `_on_update` and `_on_state` hand to
    the dispatcher are absolutely allowed to touch widgets — that is their
    entire job, and they run on the Tk thread. What must not happen is a widget
    access inside `_on_update`/`_on_state` themselves, before the hand-off.

    Tripwires stand in for every widget attribute, so any access at all during
    those two calls raises and names what was reached for.
    """
    import ui.app as appmod

    posted = []

    class FakeDispatch:
        def post(self, fn):
            posted.append(fn)
        def post_latest(self, key, fn):
            posted.append(fn)

    app = appmod.BumpSpoofApp.__new__(appmod.BumpSpoofApp)
    app.dispatch = FakeDispatch()
    for name in ("cp", "map", "lbl_coord", "lbl_speed", "lbl_prog",
                 "lbl_state", "_dot"):
        setattr(app, name, _Tripwire(name))

    fix = {"lat": 10.0, "lon": 106.0, "speed": 5.0, "altitude": 12.0,
           "bearing": 90.0, "accuracy": 6.0}
    meta = {"mode": "route", "pct": 42, "eta_s": 60.0, "resting": False}

    touched = []

    def worker():
        for call in (lambda: app._on_update(fix, meta),
                     lambda: app._on_state("thử", "info")):
            try:
                call()
            except _WidgetTouched as exc:
                touched.append(str(exc))
            except Exception:
                pass

    t = threading.Thread(target=worker)
    t.start()
    t.join(2)

    assert not touched, f"widget touched on the engine thread: {touched}"
    assert len(posted) == 2, "both callbacks must reach the dispatcher"


class _WidgetTouched(Exception):
    pass


class _Tripwire:
    """Any attribute access on this raises, naming what was reached for."""

    def __init__(self, label):
        object.__setattr__(self, "_label", label)

    def __getattr__(self, name):
        raise _WidgetTouched(f"{object.__getattribute__(self, '_label')}.{name}")

    def __setattr__(self, name, value):
        raise _WidgetTouched(f"{object.__getattribute__(self, '_label')}.{name} =")


def test_snapshot_settings_covers_everything_the_worker_reads():
    """
    Whatever `_begin_worker` consumes must be in the snapshot.

    Otherwise the worker goes back to the widget for it — a Tcl call from the
    wrong thread, and the exact bug the snapshot exists to prevent.
    """
    import inspect

    import ui.app as appmod

    source = inspect.getsource(appmod.BumpSpoofApp._begin_worker)
    assert "self.cp." not in source, (
        "_begin_worker reads a widget directly; add it to _snapshot_settings "
        "and pass it through instead"
    )

    keys = set()
    for line in inspect.getsource(appmod.BumpSpoofApp._snapshot_settings).splitlines():
        line = line.strip()
        if line.startswith('"') and ":" in line:
            keys.add(line.split('"')[1])
    for used in ("snap", "snap_profile", "terrain", "noise", "loop",
                 "pingpong", "rest", "speed_ms"):
        assert used in keys, f"{used!r} is read by the worker but never snapshotted"
