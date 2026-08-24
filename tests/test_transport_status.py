"""Structured transport status, fallback policy, companion protocol v2."""

import json
import threading

import pytest

from core.transport.android_adb import (
    COMPANION_ACK_WAIT_S,
    COMPANION_PROTOCOL,
    AndroidTransport,
)
from core.transport.base import BaseTransport
from core.transport.status import ErrorCode, MockState


# ── helpers ──────────────────────────────────────────────────────────────────

class _Proc:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def _adb_off(monkeypatch):
    """Every adb subprocess answers; nothing is installed anywhere."""
    import core.transport.android_adb as mod

    monkeypatch.setattr(
        mod.subprocess, "run",
        lambda cmd, *a, **k: _Proc(0, stdout="") if False else _Proc(0))


class LineSock:
    """
    A socket that speaks JSON-lines both ways, for handshake/ack tests.

    `replies` is a list the test fills with bytes to hand back on recv.
    """

    def __init__(self):
        self.sent = []
        self.replies = []
        self.closed = False
        self._lock = threading.Lock()

    def settimeout(self, t):
        pass

    def connect(self, addr):
        pass

    def sendall(self, data):
        self.sent.append(data)

    def recv(self, n):
        with self._lock:
            if self.replies:
                return self.replies.pop(0)
        raise TimeoutError()

    def close(self):
        self.closed = True


# ── structured status / mock honesty ────────────────────────────────────────

def test_base_transport_status_is_honestly_empty():
    class Bare(BaseTransport):
        def connect(self):
            return False

        def disconnect(self, clear_location=True):
            pass

        def send_location(self, *a, **k):
            return False

    st = Bare().backend_status()
    assert st["connected"] is False
    assert st["backend_id"] is None
    assert st["mock_state"] == "unknown"


def test_companion_backend_reports_test_provider_mock_truth():
    """Companion fixes come from a test provider — Android flags them mock.

    The report must NOT claim companion == isMock=false (that claim was the
    one thing v2.1 explicitly bans); it states what the OS does and lets the
    UI explain the consequences."""
    t = AndroidTransport()
    t._mode = "companion"
    st = t.backend_status()
    assert st["backend_id"] == "companion"
    assert st["mock_state"] == MockState.TRUE.value
    assert st["requires_mock_location_app"] is True
    assert "mock" in st["mock_note"].lower()


def test_emu_backend_reports_non_mock():
    t = AndroidTransport()
    t._mode = "emu"
    st = t.backend_status()
    assert st["backend_id"] == "emu"
    assert st["mock_state"] == MockState.FALSE.value


def test_cmd_backend_lists_providers_and_warns():
    t = AndroidTransport()
    t._mode = "cmd"
    t._providers = ["gps", "fused"]
    st = t.backend_status()
    assert st["backend_id"] == "cmd"
    assert st["mock_state"] == MockState.TRUE.value
    assert st["detail"]["providers"] == ["gps", "fused"]


def test_device_label_is_shortened():
    t = AndroidTransport(device_serial="emulator-5554")
    t._mode = "emu"
    assert t.backend_status()["device_label"] == "emulator-5554"
    long_serial = "R58NABCDEFGH12345"          # 17 chars -> masked
    t2 = AndroidTransport(device_serial=long_serial)
    t2._mode = "emu"
    label = t2.backend_status()["device_label"]
    assert long_serial not in label and "…" in label


# ── fallback policy ──────────────────────────────────────────────────────────

@pytest.fixture()
def no_companion_no_emu(monkeypatch):
    monkeypatch.setattr(AndroidTransport, "_try_companion", lambda self: False)
    monkeypatch.setattr(AndroidTransport, "_try_emu", lambda self: False)
    monkeypatch.setattr(AndroidTransport, "_remove_forward", lambda self: None)


def test_invalid_policy_rejected():
    with pytest.raises(ValueError):
        AndroidTransport(fallback_policy="yolo")


def test_strict_policy_blocks_cmd_fallback(no_companion_no_emu, monkeypatch):
    monkeypatch.setattr(AndroidTransport, "_try_cmd", lambda self: True)
    t = AndroidTransport(fallback_policy="strict")
    assert t.connect() is False
    assert t._mode is None
    assert t._last_error_code is ErrorCode.FALLBACK_BLOCKED
    assert "strict" in t.status()


def test_warn_policy_falls_back_but_flags_warning(no_companion_no_emu,
                                                  monkeypatch):
    monkeypatch.setattr(AndroidTransport, "_try_cmd", lambda self: True)
    t = AndroidTransport(fallback_policy="warn")
    assert t.connect() is True
    assert t._mode == "cmd"
    assert t.fallback_warning, "warn policy must produce a visible warning"
    assert "Mock Location" in t.fallback_warning
    st = t.backend_status()
    assert st["detail"]["fallback_warning"] == t.fallback_warning


def test_auto_policy_falls_back_silently(no_companion_no_emu, monkeypatch):
    monkeypatch.setattr(AndroidTransport, "_try_cmd", lambda self: True)
    t = AndroidTransport(fallback_policy="auto")
    assert t.connect() is True
    assert t._mode == "cmd"
    assert not t.fallback_warning


def test_connect_failure_records_error_code(no_companion_no_emu, monkeypatch):
    monkeypatch.setattr(AndroidTransport, "_try_cmd", lambda self: False)
    t = AndroidTransport(fallback_policy="auto")
    assert t.connect() is False
    assert t._last_error_code is ErrorCode.DEVICE_DISCONNECTED


# ── auto-install companion on connect ────────────────────────────────────────

def test_connect_auto_installs_missing_companion(monkeypatch):
    """Companion absent + bundled APK present -> install runs before connect."""
    import core.transport.android_adb as mod
    calls = []

    def fake_run(cmd, *a, **k):
        calls.append(cmd)
        if "install" in cmd:
            return _Proc(0, stdout="Success")
        if "pm" in cmd and "list" in cmd:
            # Not installed before the install call, present afterwards.
            after = any("install" in c for c in calls)
            return _Proc(0,
                         stdout="package:co.bumpspoof.companion\n" if after else "")
        return _Proc(0)

    monkeypatch.setattr(mod.subprocess, "run", fake_run)
    monkeypatch.setattr(mod, "find_companion_apk",
                        lambda: r"C:\fake\bumpspoof-companion.apk", raising=False)
    # resources lives at core.resources; patch where the function resolves it
    import core.resources as res
    monkeypatch.setattr(res, "find_companion_apk",
                        lambda: r"C:\fake\bumpspoof-companion.apk")
    monkeypatch.setattr(AndroidTransport, "_forward", lambda self: True)
    monkeypatch.setattr(AndroidTransport, "_open_socket",
                        lambda self, timeout=1.2: False)
    monkeypatch.setattr(AndroidTransport, "_try_emu", lambda self: True)
    # Không đợi poll 8s của ensure_ready trong unit test.
    monkeypatch.setattr(AndroidTransport, "ensure_ready",
                        lambda self, timeout_s=8.0:
                        {"ok": False, "notes": ["stub"]})

    t = AndroidTransport()
    assert t.connect() is True
    installs = [c for c in calls if "install" in c]
    assert installs, "connect() must attempt the bundled APK install"
    argv = installs[0]
    assert isinstance(argv, list) and "-r" in argv      # reinstall flag
    assert t.auto_install_note.startswith("Đã TỰ CÀI")
    assert t._mode == "emu"          # companion socket vẫn hỏng -> backend kế


def test_connect_auto_setups_installed_but_silent_companion(monkeypatch):
    """Companion đã cài mà chưa nghe -> connect() tự ensure_ready rồi thử lại;
    lần 2 nghe được thì chọn companion (không hạ xuống cmd)."""
    monkeypatch.setattr(AndroidTransport, "_try_emu", lambda self: False)
    monkeypatch.setattr(AndroidTransport, "_try_cmd", lambda self: True)
    monkeypatch.setattr(AndroidTransport, "_remove_forward", lambda self: None)
    state = {"tries": 0, "setup": 0}

    def fake_try_companion(self):
        state["tries"] += 1
        return state["tries"] >= 2      # lần 1 câm, lần 2 (sau setup) nghe

    def fake_ensure(self, timeout_s=8.0):
        state["setup"] += 1
        return {"ok": True, "notes": []}

    monkeypatch.setattr(AndroidTransport, "_try_companion", fake_try_companion)
    monkeypatch.setattr(AndroidTransport, "ensure_ready", fake_ensure)

    t = AndroidTransport()
    assert t.connect() is True
    assert t._mode == "companion"
    assert state["setup"] == 1
    assert state["tries"] == 2


def test_auto_install_skipped_when_apk_not_bundled(monkeypatch):
    import core.resources as res
    monkeypatch.setattr(res, "find_companion_apk", lambda: None)
    monkeypatch.setattr(AndroidTransport, "_companion_installed",
                        lambda self: False)
    monkeypatch.setattr(AndroidTransport, "_try_companion", lambda self: False)
    monkeypatch.setattr(AndroidTransport, "_try_emu", lambda self: False)
    monkeypatch.setattr(AndroidTransport, "_remove_forward", lambda self: None)
    monkeypatch.setattr(AndroidTransport, "_try_cmd", lambda self: True)

    t = AndroidTransport(fallback_policy="auto")
    assert t.connect() is True
    assert "chưa kèm APK" in t.auto_install_note


# ── companion protocol v2 ────────────────────────────────────────────────────

def _handshake_socket(protocol=COMPANION_PROTOCOL, version="2.1.0"):
    sock = LineSock()
    sock.replies.append(
        json.dumps({"type": "hello_ack", "protocol": protocol,
                    "companion_version": version}).encode() + b"\n")
    return sock


def test_handshake_v2_starts_ack_support(monkeypatch):
    t = AndroidTransport()
    sock = _handshake_socket()
    monkeypatch.setattr(t, "_sock", sock, raising=False)
    assert t._companion_handshake() is True
    assert t.companion_protocol == COMPANION_PROTOCOL
    assert t.supports_ack is True
    hello = json.loads(sock.sent[0].decode())
    assert hello["type"] == "hello"
    assert hello["protocol"] == COMPANION_PROTOCOL
    t.disconnect()


def test_handshake_legacy_v1_stays_usable_without_ack(monkeypatch):
    t = AndroidTransport()
    sock = LineSock()               # never replies — exactly what a v1 does
    monkeypatch.setattr(t, "_sock", sock, raising=False)
    assert t._companion_handshake() is True
    assert t.companion_protocol == 0
    assert t.supports_ack is False


def test_handshake_old_version_flagged_as_mismatch(monkeypatch):
    """A companion speaking protocol 1 explicitly must be flagged, not silently
    treated as healthy."""
    t = AndroidTransport()
    sock = _handshake_socket(protocol=1, version="1.9.9")
    monkeypatch.setattr(t, "_sock", sock, raising=False)
    assert t._companion_handshake() is True
    assert t.supports_ack is False
    # Status carries the version detail for Doctor/UI (check BEFORE teardown:
    # disconnect() resets protocol state by design).
    t._mode = "companion"
    st = t.backend_status()
    assert st["detail"].get("companion_version") == "1.9.9"
    assert st["supports_ack"] is False
    assert st["detail"]["expected_protocol"] == COMPANION_PROTOCOL
    t.disconnect()
    assert t.backend_status()["detail"].get("companion_version") is None


def test_handshake_garbage_closes_connection(monkeypatch):
    t = AndroidTransport()
    sock = LineSock()
    sock.replies.append(b"\x00\xffnot-json\n")
    monkeypatch.setattr(t, "_sock", sock, raising=False)
    assert t._companion_handshake() is False
    assert sock.closed


def test_ack_confirms_fix(monkeypatch):
    t = AndroidTransport()
    t.supports_ack = True
    t.companion_protocol = COMPANION_PROTOCOL
    t._handle_frame(json.dumps({"type": "ack", "fix_id": 7}).encode())
    assert t._wait_for_ack(7) is True


def test_error_frame_rejects_fix(monkeypatch):
    t = AndroidTransport()
    t.supports_ack = True
    t._handle_frame(json.dumps(
        {"type": "error", "fix_id": 3, "code": "PROVIDER_ERROR"}).encode())
    assert t._wait_for_ack(3) is False
    assert t._last_error_code is ErrorCode.LOCATION_REJECTED


def test_ack_timeout_means_best_effort(monkeypatch):
    t = AndroidTransport()
    t.supports_ack = True
    # No frame ever arrives: bounded by COMPANION_ACK_WAIT_S (~0.25s), fine.
    result = t._wait_for_ack(99)
    assert result is None
    assert COMPANION_ACK_WAIT_S < 1.0   # must never approach an engine tick


def test_malformed_frames_never_crash_reader():
    t = AndroidTransport()
    for junk in (b"", b"\n", b"{oops", json.dumps({"type": "ack"}).encode(),
                 json.dumps({"type": "future-thing", "x": 1}).encode()):
        t._handle_frame(junk)           # must not raise


def test_disconnect_resets_protocol_state():
    t = AndroidTransport()
    t.companion_protocol = 2
    t.companion_version = "2.1.0"
    t.supports_ack = True
    t.disconnect()
    assert t.companion_protocol == 0
    assert t.supports_ack is False
