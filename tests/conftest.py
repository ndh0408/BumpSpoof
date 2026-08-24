"""Shared fixtures. Isolate all on-disk state under a tmp dir so tests never
touch the real ~/.bumpspoof, and never hit the network."""

import logging
import sys
import os

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class _Recorder(logging.Handler):
    """Collects records so a test can assert that a failure was reported."""

    def __init__(self):
        super().__init__(logging.DEBUG)
        self.records = []

    def emit(self, record):
        self.records.append(record)

    def messages(self, level=logging.NOTSET):
        return [r.getMessage() for r in self.records if r.levelno >= level]


@pytest.fixture
def log_capture():
    """
    Capture what the app logged.

    pytest's own `caplog` cannot see any of it: the 'bumpspoof' logger sets
    propagate=False (so app output never leaks into a host application's root
    logger), and caplog works by hooking the root. Attach to our own logger
    instead — `log_capture("route_cache")` returns the recorder.
    """
    attached = []

    def _attach(name=""):
        from core.logging_setup import get_logger

        logger = get_logger(name)
        handler = _Recorder()
        logger.addHandler(handler)
        previous = logger.level
        logger.setLevel(logging.DEBUG)
        attached.append((logger, handler, previous))
        return handler

    yield _attach
    for logger, handler, previous in attached:
        logger.removeHandler(handler)
        logger.setLevel(previous)


@pytest.fixture
def isolated_storage(tmp_path, monkeypatch):
    """Point storage + route_cache at a throwaway directory."""
    import core.storage as storage
    import core.route_cache as rc

    app = tmp_path / ".bumpspoof"
    monkeypatch.setattr(storage, "APP_DIR", str(app))
    monkeypatch.setattr(storage, "TOURS_FILE", str(app / "tours.json"))
    monkeypatch.setattr(storage, "FAVS_FILE", str(app / "favorites.json"))
    monkeypatch.setattr(storage, "DEVICES_FILE", str(app / "devices.json"))
    monkeypatch.setattr(rc, "CACHE_DIR", str(app / "routes"))
    return tmp_path


class DummyTransport:
    """
    The one fake transport for the whole suite. Records fixes, no hardware.

    Import it (`from conftest import DummyTransport`) rather than growing a
    private stub per test file: test_engine.py used to carry its own `Recorder`
    that had drifted apart from this one, so a change to `BaseTransport` had two
    places to be mirrored into and only ever got mirrored into one.

    Signature matches `core.transport.base.BaseTransport` exactly — including the
    keyword defaults — so anything the engine can do to a real transport it can
    also do to this. The knobs cover the failure modes the engine has to survive:

      * `connect_seq`  — a scripted list of connect() results, popped one per
        call. This is what reconnect tests need: "fails twice, then works" is a
        *sequence*, not a flag. Once exhausted, `connect_ok` takes over, so
        `[False, False, True]` means exactly that and then stays healthy.
      * `connect_ok`   — the steady-state answer for every unscripted connect().
      * `fail_after`   — send_location() starts returning False after N fixes,
        i.e. a link that drops mid-trip rather than one that never opened.

    `connect_calls` / `disconnects` are counters, not booleans, because the
    interesting assertion is usually "it retried three times and tore the old
    link down before each" rather than "it reconnected at some point".
    """

    def __init__(self, fail_after=None, connect_ok=True, connect_seq=None):
        self.fixes = []
        self.connected = False
        self.disconnects = 0
        self.connect_calls = 0
        self._fail_after = fail_after
        self._connect_ok = connect_ok
        self._connect_seq = list(connect_seq) if connect_seq else None

    def connect(self):
        self.connect_calls += 1
        ok = self._connect_seq.pop(0) if self._connect_seq else self._connect_ok
        self.connected = ok
        return ok

    def disconnect(self):
        self.connected = False
        self.disconnects += 1

    def send_location(self, lat, lon, alt=12.0, accuracy=8.0, bearing=0.0, speed=0.0):
        if self._fail_after is not None and len(self.fixes) >= self._fail_after:
            return False
        self.fixes.append((lat, lon, alt, accuracy, bearing, speed))
        return True

    def status(self):
        return "dummy"


# ── the one Tk root ───────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def live_app():
    """
    The single BumpSpoofApp window for the whole test session.

    This is session-scoped, and shared between every UI test file, for a
    specific reason: **only one Tk root can be created per process here.**
    Building a second one fails with

        TclError: Can't find a usable tk.tcl ...
        This probably means that tk wasn't installed properly.

    Each UI module used to make its own, so whichever ran second got that
    error — and both fixtures answered it with `pytest.skip`. The result was
    the worst possible outcome: nine tests reported green in every full run
    while never executing, and only showed up as skips under `--cov`, where
    the timing happened to differ. One root, created once, removes the failure
    mode instead of hiding it.

    Note this is NOT torn down between tests; per-test fixtures are
    responsible for undoing their own stubs.
    """
    from ui.app import BumpSpoofApp

    try:
        instance = BumpSpoofApp()
    except Exception as exc:        # genuinely headless runner
        pytest.skip(f"no GUI available: {type(exc).__name__}: {exc}")
    instance.update()
    yield instance
    try:
        instance._on_close()
        instance.update()
    except Exception:
        pass
