"""Emulator console auth (new AVDs) — detection + per-fix sending."""

import io


import core.transport.android_adb as mod
from core.transport.android_adb import (
    AndroidTransport,
    _console_port_for,
)


class _Proc:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


# ── port mapping ─────────────────────────────────────────────────────────────

def test_console_port_mapping():
    assert _console_port_for("emulator-5554") == 5554
    assert _console_port_for("127.0.0.1:5555") == 5554   # LDPlayer twin
    assert _console_port_for("R58N1234567") is None
    assert _console_port_for(None) is None
    assert _console_port_for("emulator-junk") is None


# ── fake console socket ──────────────────────────────────────────────────────

class FakeConsole:
    """
    Scripted emulator console. `stream` is the WHOLE server→client session as
    one string (the socket's read side is a single stream; banner, auth ack
    and command replies arrive on it in order).
    """

    def __init__(self, stream):
        self.stream = stream
        self.written = []
        self.closed = False

    # socket API used by _console_request
    def settimeout(self, t):
        pass

    def close(self):
        self.closed = True

    def makefile(self, mode, **k):
        if "r" in mode:
            return io.StringIO(self.stream)
        console = self

        class _W:
            def write(self, data):
                console.written.append(data)

            def flush(self):
                pass

        return _W()


def _install_console(monkeypatch, stream):
    fake = FakeConsole(stream)
    monkeypatch.setattr(mod.socket, "create_connection",
                        lambda addr, timeout=None: fake)
    return fake


# ── detection ────────────────────────────────────────────────────────────────

def test_try_emu_via_authed_console(monkeypatch):
    """New AVD: adb emu help says 'Authentication required'; direct console
    with the token lists geo -> emu mode claimed."""
    monkeypatch.setattr(mod, "_console_token", lambda: "SECRET-1")

    def fake_run(cmd, *a, **k):
        return _Proc(0, stdout="Android Console: Authentication required\nOK\n")

    monkeypatch.setattr(mod.subprocess, "run", fake_run)
    fake = _install_console(monkeypatch,
        "Android Console: Authentication required\nOK\n"
        "OK\n"
        "help, ping, geo fix lon lat [alt], quit\nOK\n")
    t = AndroidTransport(device_serial="emulator-5554")
    assert t._try_emu() is True
    assert any("auth SECRET-1" in w for w in fake.written)
    assert fake.closed


def test_try_emu_auth_without_token_falls_back_to_adb_probe(monkeypatch):
    monkeypatch.setattr(mod, "_console_token", lambda: "")
    monkeypatch.setattr(mod.time, "sleep", lambda *_: None)

    def fake_run(cmd, *a, **k):
        if "help" in cmd:
            return _Proc(0, stdout="Android Console: Authentication required\n")
        if "geo" in cmd:
            return _Proc(0)
        if "dumpsys" in cmd:
            return _Proc(0, stdout="gps: Location[gps 8.654321,102.345678]")
        return _Proc(0)

    monkeypatch.setattr(mod.subprocess, "run", fake_run)
    # No console listener: direct attempt raises like a refused connection.
    def refused(addr, timeout=None):
        raise ConnectionRefusedError()
    monkeypatch.setattr(mod.socket, "create_connection", refused)

    t = AndroidTransport(device_serial="emulator-5554")
    assert t._try_emu() is True     # classic adb probe still saves the day


def test_try_emu_rejects_bad_token_then_adb_probe(monkeypatch):
    monkeypatch.setattr(mod, "_console_token", lambda: "WRONG")
    monkeypatch.setattr(mod.time, "sleep", lambda *_: None)

    def fake_run(cmd, *a, **k):
        if "help" in cmd:
            return _Proc(0, stdout="Android Console: Authentication required\n")
        if "geo" in cmd:
            return _Proc(0)
        if "dumpsys" in cmd:
            return _Proc(0, stdout="gps: Location[gps 8.654321,102.345678]")
        return _Proc(0)

    monkeypatch.setattr(mod.subprocess, "run", fake_run)
    _install_console(monkeypatch,
        "Android Console: Authentication required\nOK\n"
        "KO: invalid authentication token\n")   # auth rejected
    t = AndroidTransport(device_serial="emulator-5554")
    assert t._try_emu() is True


# ── per-fix sending through the authed console ───────────────────────────────

def test_send_emu_falls_back_to_console_when_adb_blocked(monkeypatch):
    monkeypatch.setattr(mod, "_console_token", lambda: "SECRET-2")
    captured = {}

    def fake_run(cmd, *a, **k):
        captured["cmd"] = cmd
        return _Proc(0, stdout="Android Console: Authentication required\n")

    monkeypatch.setattr(mod.subprocess, "run", fake_run)
    fake = _install_console(monkeypatch,
        "Android Console: Authentication required\nOK\n"
        "OK\n"                                   # auth ack
        "OK\n")                                  # geo fix ack
    t = AndroidTransport(device_serial="emulator-5554")
    assert t._send_emu(21.0, 105.0, 10.0, 0.0) is True
    assert "emu" in captured["cmd"]               # adb tried first
    assert any("geo fix" in w for w in fake.written)
    assert fake.closed


def test_send_emu_still_true_on_plain_adb_ok(monkeypatch):
    """Classic emulators: adb path answers without auth text — no console call."""
    monkeypatch.setattr(mod, "_console_token", lambda: "SHOULD-NOT-BE-USED")
    monkeypatch.setattr(
        mod.subprocess, "run",
        lambda cmd, *a, **k: _Proc(0, stdout="OK"))
    t = AndroidTransport(device_serial="emulator-5554")
    assert t._send_emu(21.0, 105.0, 10.0, 0.0) is True


def test_console_request_never_uses_a_shell(monkeypatch):
    """The console channel is a direct TCP socket — assert no subprocess at all."""
    monkeypatch.setattr(mod, "_console_token", lambda: "T")
    called = []
    monkeypatch.setattr(mod.subprocess, "run",
                        lambda *a, **k: called.append(a) or _Proc(0))
    _install_console(monkeypatch,
        "OK\n"                                   # banner, không cần auth
        "geo fix, help, ping\nOK\n")
    t = AndroidTransport(device_serial="emulator-5554")
    assert "geo" in t._console_request(5554, ["help"]).lower()
    assert not called
