"""Live-window smoke tests. Skipped automatically where no display exists.

These construct the real Tk app, so they also exercise that the control panel,
map, engine wiring and callbacks build without error (startup audit)."""

import pytest

ctk = pytest.importorskip("customtkinter")

#: customtkinter/tkintermapview daemon threads (tile downloads, animation) can still
#: touch Tk while the shared window is being destroyed, which pytest reports as an
#: unhandled thread exception. That is harmless *here* and only here.
#:
#: This used to be a global `filterwarnings` ignore in pyproject.toml, which meant a
#: genuine crash in an engine or transport worker thread — anywhere in the suite —
#: was silently swallowed. Scoped to this module, the rest of the suite still fails
#: loudly on a dead background thread.
pytestmark = [
    pytest.mark.ui,
    pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning"),
]


# The window itself comes from the session-scoped `live_app` fixture in
# conftest.py — see the note there about only one Tk root being creatable per
# process.


#: Attributes these tests routinely stub out. Sharing one window across the
#: module is what makes that dangerous: a stub installed by one test used to
#: stay installed for every test after it, so a later test could silently be
#: exercising the previous test's fake dispatcher. Snapshot and restore them.
_STUBBED = ("_set_status", "_fail_start", "_refresh_menus", "after")


@pytest.fixture
def app(live_app):
    saved = {name: live_app.__dict__.get(name, _MISSING) for name in _STUBBED}
    saved_post = live_app.dispatch.post
    saved_latest = live_app.dispatch.post_latest
    try:
        yield live_app
    finally:
        for name, value in saved.items():
            if value is _MISSING:
                live_app.__dict__.pop(name, None)
            else:
                live_app.__dict__[name] = value
        live_app.dispatch.post = saved_post
        live_app.dispatch.post_latest = saved_latest
        live_app.waypoints = []
        live_app.engine = None
        live_app.transport = None
        live_app._stopping = False


class _Missing:
    pass


_MISSING = _Missing()


def test_app_constructs(app):
    from core import __version__
    assert app.title() == f"BumpSpoof {__version__} — Giả lập vị trí GPS"
    # core widgets exist
    assert app.cp is not None
    assert app.map is not None
    assert app.cp.platform.get() in ("iOS", "Android")


def test_start_route_needs_two_waypoints(app):
    """Pressing Run with <2 points must warn, not start or crash."""
    warned = {}
    app._set_status = lambda text, kind="idle": warned.update(text=text, kind=kind)
    # stub the modal so the test never blocks on a dialog
    import ui.app as appmod
    orig = appmod.messagebox.showwarning
    appmod.messagebox.showwarning = lambda *a, **k: None
    try:
        app.waypoints = []
        app._begin("route")
    finally:
        appmod.messagebox.showwarning = orig
    assert warned.get("kind") == "warn"
    assert app.engine is None


def test_begin_worker_failure_is_reported_not_swallowed(app):
    """Regression for UI-001: when start fails on the worker thread, the error
    must reach _fail_start. The reporting lambda runs LATER on the Tk thread,
    so referencing the (by-then-deleted) exception variable would NameError and
    the user would see nothing. We emulate Tk by deferring, then running."""
    deferred = []
    calls = []
    # Capture what the worker hands to the dispatcher instead of letting the
    # Tk poll run it, so the deferred lambdas can be invoked deliberately.
    app.dispatch.post = lambda fn: deferred.append(fn)
    app._fail_start = lambda msg, transport=None: calls.append((msg, transport))
    app._set_status = lambda *a, **k: None

    class RaisingTransport:
        mode = "usb"
        def __init__(self):
            self.disconnects = 0
        def available(self):
            return True
        def connect(self):
            raise RuntimeError("simulated connect failure")
        def disconnect(self):
            self.disconnects += 1

    transport = RaisingTransport()
    app._begin_worker("free", transport, (10.0, 106.0), [], {})
    # Now run everything Tk would have run on the main loop afterwards.
    for fn in deferred:
        fn()  # must not raise NameError
    assert any("RuntimeError" in msg and "simulated connect failure" in msg
               for msg, _ in calls), calls


def test_failed_start_releases_a_transport_that_had_connected(app):
    """
    A transport that connected before a later step failed owns a live thread
    and an open tunnel; abandoning it leaks both.

    `_fail_start` used to disconnect `self.transport`, which is only assigned
    *after* the point where these failures happen — so it was always None and
    the connection was simply dropped on the floor.
    """
    import threading
    deferred = []
    app.dispatch.post = lambda fn: deferred.append(fn)
    app._set_status = lambda *a, **k: None
    import ui.app as appmod
    orig_error = appmod.messagebox.showerror
    appmod.messagebox.showerror = lambda *a, **k: None

    closed = threading.Event()

    class ConnectsThenBreaks:
        mode = "usb"
        def available(self):
            return True
        def connect(self):
            return True
        def status(self):
            return ""
        def disconnect(self):
            closed.set()

    transport = ConnectsThenBreaks()
    try:
        # set_static is reached after connect(); make it blow up there.
        orig = appmod.SpoofEngine.set_static
        appmod.SpoofEngine.set_static = lambda self, c: (_ for _ in ()).throw(
            RuntimeError("boom after connect"))
        try:
            app._begin_worker("free", transport, (10.0, 106.0), [], {})
        finally:
            appmod.SpoofEngine.set_static = orig
        for fn in deferred:
            fn()
        assert closed.wait(5), "the connected transport was never disconnected"
    finally:
        appmod.messagebox.showerror = orig_error


def test_parse_and_speed_roundtrip_on_live_panel(app):
    """The speed label always spells out a concrete km/h."""
    app.cp.speed_mode.set("Ô tô")
    app.on_speed_change()
    assert "60 km/h" in app.cp.speed_label.cget("text")


def test_builtin_tour_loads_waypoints(app):
    """A built-in tour must actually populate the route (not be an orphan)."""
    from core.tours import tour_names
    app._set_status = lambda *a, **k: None
    app.cp.tour_var.set(tour_names()[0])  # the full Xuyên Việt tour
    app.on_load_tour()
    assert len(app.waypoints) == 320


def test_builtin_tour_appears_in_menu(app):
    app._refresh_menus()
    from core.tours import tour_names
    values = app.cp.tour_menu.cget("values")
    for name in tour_names():
        assert name in values


def test_about_dialog_does_not_crash(app):
    import ui.app as appmod
    orig = appmod.messagebox.showinfo
    appmod.messagebox.showinfo = lambda *a, **k: None
    try:
        app.on_about()
    finally:
        appmod.messagebox.showinfo = orig


def test_export_then_import_route_roundtrip(app, tmp_path):
    import ui.app as appmod
    from tkinter import filedialog
    app._set_status = lambda *a, **k: None
    p = str(tmp_path / "r.gpx")

    # export current waypoints
    app.waypoints = [(10.5, 106.5), (16.0, 108.0), (21.0, 105.8)]
    orig_save = filedialog.asksaveasfilename
    filedialog.asksaveasfilename = lambda *a, **k: p
    try:
        app.on_export_route()
    finally:
        filedialog.asksaveasfilename = orig_save
    import os
    assert os.path.exists(p)

    # clear, then import it back
    app.on_clear_route()
    assert app.waypoints == []
    orig_open = filedialog.askopenfilename
    filedialog.askopenfilename = lambda *a, **k: p
    orig_warn = appmod.messagebox.showwarning
    appmod.messagebox.showwarning = lambda *a, **k: None
    try:
        app.on_import_route()
    finally:
        filedialog.askopenfilename = orig_open
        appmod.messagebox.showwarning = orig_warn
    assert len(app.waypoints) == 3


def test_diagnostics_worker_builds_report(app):
    """
    The doctor must actually produce a report, and show it.

    The old assertion was `"info" in shown or "err" in shown`, which passes
    whether the run succeeds or fails — so it only ever proved the call did not
    raise. Check the content instead: every check must appear in the dialog.
    """
    import ui.app as appmod
    from core import diagnostics

    shown = {}
    deferred = []
    orig_info, orig_err = appmod.messagebox.showinfo, appmod.messagebox.showerror
    appmod.messagebox.showinfo = lambda *a, **k: shown.update(info=a)
    appmod.messagebox.showerror = lambda *a, **k: shown.update(err=a)
    app.dispatch.post = lambda fn: deferred.append(fn)
    statuses = []
    app._set_status = lambda text, kind="idle": statuses.append((text, kind))
    try:
        # Network probes are skipped: this test asserts on report content, and
        # reaching OSRM/Nominatim would make the result depend on the LAN.
        orig_run = diagnostics.run_diagnostics
        diagnostics.run_diagnostics = lambda **kw: orig_run(check_network=False)
        try:
            app._diagnostics_worker()
        finally:
            diagnostics.run_diagnostics = orig_run
        assert deferred, "the worker must marshal its result back to the UI"
        for fn in deferred:
            fn()
    finally:
        appmod.messagebox.showinfo, appmod.messagebox.showerror = orig_info, orig_err

    assert ("info" in shown) != ("err" in shown), \
        "exactly one dialog — info when healthy, error when something FAILs"
    report = (shown.get("info") or shown.get("err"))[1]
    for check in orig_run(check_network=False):
        assert check.name in report, f"{check.name!r} missing from the report"
    assert statuses, "the status line must be updated too"


def test_closing_while_a_stop_is_in_flight_waits_for_the_disconnect(app):
    """
    Regression for the shutdown race found in the second-pass audit.

    `_request_stop()` clears `self.engine`/`self.transport` *before* handing
    them to its worker. `_on_close` read only those two fields, concluded there
    was nothing to release, and exited immediately — killing the daemon stop
    worker mid-`disconnect()`. The tunnel stayed open and the phone kept the
    fake location, which is precisely what the six-second grace period exists
    to prevent.

    Pressing ■ Dừng and then X is enough to hit it; a route that finishes on
    its own fires the same stop with no clicking at all.
    """
    import threading
    import time

    released = threading.Event()
    disconnect_started = threading.Event()

    class SlowTransport:
        def disconnect(self):
            disconnect_started.set()
            time.sleep(0.4)          # the window the old code closed through
            released.set()

    class QuietEngine:
        def stop(self, timeout=None):
            pass

    # Put the app into "a stop is running" exactly as _request_stop leaves it.
    with app._run_lock:
        app.engine = QuietEngine()
        app.transport = SlowTransport()
    assert app._request_stop() is True
    assert disconnect_started.wait(2), "the stop worker never started"

    app._closing = False             # this fixture's app may have been closed
    finished = []
    app._finish_close = lambda: finished.append(True)
    try:
        app._on_close()
        # _await_release polls with after(); pump the loop until it resolves.
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline and not finished:
            app.update()
            time.sleep(0.02)
    finally:
        app._closing = False
        del app._finish_close

    assert finished, "shutdown never completed"
    assert released.is_set(), \
        "the window closed before the in-flight disconnect had finished"
