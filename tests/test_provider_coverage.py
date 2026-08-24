"""
Provider coverage, friendly device names and the Maps validation action.

Background: the companion used to claim only GPS_PROVIDER. Android showed the
mock location happily, but anything built on Play Services reads the *fused*
provider and therefore sat on its last real fix — the app looked connected and
delivered nothing to most consumers. The companion now claims gps + network +
fused and reports which of them it actually got, so the gap is visible instead
of being a mystery. These tests pin that reporting, the sanitising around it,
and the two smaller v2.1 gaps fixed alongside it.
"""

import json
import socket

import pytest

from core.transport.android_adb import (
    COMPANION_PROTOCOL,
    AndroidTransport,
    _clean_model,
)


# Local doubles rather than importing from test_transport_status: tests/ is not
# a package, and a shared helper that two modules pin makes each one harder to
# read on its own.

class _Proc:
    """Stand-in for subprocess.CompletedProcess."""

    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class LineSock:
    """Socket double that speaks JSON-lines: `replies` is popped by recv()."""

    def __init__(self):
        self.sent = []
        self.replies = []
        self.closed = False

    def settimeout(self, t):
        pass

    def sendall(self, data):
        self.sent.append(data)

    def recv(self, n):
        if self.replies:
            return self.replies.pop(0)
        # Nothing queued = the peer is simply not answering, which is exactly
        # what a legacy v1 companion does. Returning b"" instead would mean a
        # clean EOF, and the handshake treats those very differently.
        raise socket.timeout()

    def close(self):
        self.closed = True

    def shutdown(self, how):
        pass


# ── companion provider coverage ──────────────────────────────────────────────

def _handshake_socket(providers=None, protocol=COMPANION_PROTOCOL,
                      version="2.1.0"):
    reply = {"type": "hello_ack", "protocol": protocol,
             "companion_version": version}
    if providers is not None:
        reply["providers"] = providers
    sock = LineSock()
    sock.replies.append(json.dumps(reply).encode() + b"\n")
    return sock


def test_handshake_records_reported_providers(monkeypatch):
    t = AndroidTransport()
    monkeypatch.setattr(t, "_sock",
                        _handshake_socket(["gps", "network", "fused"]),
                        raising=False)
    assert t._companion_handshake() is True
    assert t.companion_providers == ["gps", "network", "fused"]
    t.disconnect()


def test_status_lists_providers_without_a_note_when_fused_is_covered(monkeypatch):
    t = AndroidTransport()
    monkeypatch.setattr(t, "_sock",
                        _handshake_socket(["gps", "network", "fused"]),
                        raising=False)
    t._companion_handshake()
    t._mode = "companion"
    detail = t.backend_status()["detail"]
    assert detail["providers"] == ["gps", "network", "fused"]
    assert "provider_note" not in detail
    t.disconnect()


def test_status_warns_when_fused_is_missing(monkeypatch):
    """gps-only is exactly the state that made Play Services apps look broken."""
    t = AndroidTransport()
    monkeypatch.setattr(t, "_sock", _handshake_socket(["gps"]), raising=False)
    t._companion_handshake()
    t._mode = "companion"
    detail = t.backend_status()["detail"]
    assert detail["providers"] == ["gps"]
    assert "fused" in detail["provider_note"]
    t.disconnect()


def test_unknown_provider_names_are_dropped(monkeypatch):
    """The list comes off the phone, so it is untrusted: only known names pass."""
    t = AndroidTransport()
    monkeypatch.setattr(
        t, "_sock",
        _handshake_socket(["gps", "../../etc/passwd", "<script>", "fused"]),
        raising=False)
    assert t._companion_handshake() is True
    assert t.companion_providers == ["gps", "fused"]
    t.disconnect()


@pytest.mark.parametrize("bogus", ["gps", 42, {"gps": True}, None])
def test_non_list_providers_field_is_ignored(monkeypatch, bogus):
    t = AndroidTransport()
    monkeypatch.setattr(t, "_sock", _handshake_socket(bogus), raising=False)
    assert t._companion_handshake() is True
    assert t.companion_providers == []
    t.disconnect()


def test_legacy_companion_reports_no_providers(monkeypatch):
    """A v1 companion never says, and silence must not become a fake list."""
    t = AndroidTransport()
    monkeypatch.setattr(t, "_sock", LineSock(), raising=False)  # never replies
    assert t._companion_handshake() is True
    assert t.companion_providers == []
    assert "providers" not in t.backend_status()["detail"]


# ── friendly device names ────────────────────────────────────────────────────

_DEVICES_L = (
    "List of devices attached\n"
    "emulator-5554          device product:sdk_gphone model:Pixel_8 "
    "device:emu64x transport_id:4\n"
    "R58М1234ABC            device product:a52q model:SM_A525F "
    "device:a52q transport_id:5\n"
)


def _adb_returns(monkeypatch, stdout):
    import core.transport.android_adb as mod
    monkeypatch.setattr(mod.subprocess, "run",
                        lambda cmd, *a, **k: _Proc(0, stdout=stdout))


def test_list_devices_detailed_reads_model(monkeypatch):
    _adb_returns(monkeypatch, _DEVICES_L)
    rows = AndroidTransport().list_devices_detailed()
    assert [r["serial"] for r in rows] == ["emulator-5554", "R58М1234ABC"]
    assert [r["label"] for r in rows] == ["Pixel_8", "SM_A525F"]


def test_list_devices_still_returns_plain_serials(monkeypatch):
    """The old API keeps its shape — callers that only want serials still work."""
    _adb_returns(monkeypatch, _DEVICES_L)
    assert AndroidTransport().list_devices() == ["emulator-5554", "R58М1234ABC"]


def test_label_falls_back_to_serial_without_a_model(monkeypatch):
    _adb_returns(monkeypatch,
                 "List of devices attached\nemulator-5554\tdevice\n")
    rows = AndroidTransport().list_devices_detailed()
    assert rows == [{"serial": "emulator-5554", "model": "",
                     "label": "emulator-5554"}]


def test_offline_and_unauthorized_devices_are_skipped(monkeypatch):
    _adb_returns(monkeypatch,
                 "List of devices attached\n"
                 "aaa  offline\n"
                 "bbb  unauthorized\n"
                 "ccc  device model:Real_One\n")
    assert [r["serial"] for r in AndroidTransport().list_devices_detailed()] \
        == ["ccc"]


def test_ldplayer_twin_still_deduped(monkeypatch):
    """The dedupe that hides LDPlayer's duplicate entry must survive the rewrite."""
    _adb_returns(monkeypatch,
                 "List of devices attached\n"
                 "emulator-5554  device model:LD\n"
                 "127.0.0.1:5555  device model:LD\n")
    assert [r["serial"] for r in AndroidTransport().list_devices_detailed()] \
        == ["emulator-5554"]


def test_device_label_prefers_model(monkeypatch):
    _adb_returns(monkeypatch, _DEVICES_L)
    t = AndroidTransport(device_serial="emulator-5554")
    t.list_devices_detailed()          # what the device picker does first
    assert t.backend_status()["device_label"] == "Pixel_8"


def test_backend_status_never_shells_out(monkeypatch):
    """
    The UI polls this several times a second.

    An adb subprocess per poll was the first version of this feature and it is
    exactly the wrong shape: models are cached by list_devices_detailed()
    instead, so a status snapshot stays pure.
    """
    import core.transport.android_adb as mod

    def boom(*a, **k):
        raise AssertionError("backend_status() must not run a subprocess")

    t = AndroidTransport(device_serial="emulator-5554")
    monkeypatch.setattr(mod.subprocess, "run", boom)
    assert t.backend_status()["device_label"] == "emulator-5554"


def test_device_label_survives_adb_disappearing(monkeypatch):
    """A status snapshot is diagnostics — cosmetics must never make it raise."""
    import core.transport.android_adb as mod

    def boom(*a, **k):
        raise OSError("adb went away")

    monkeypatch.setattr(mod.subprocess, "run", boom)
    t = AndroidTransport(device_serial="emulator-5554")
    t.list_devices_detailed()          # fails, fills nothing
    assert t.backend_status()["device_label"] == "emulator-5554"


@pytest.mark.parametrize("raw, expect", [
    ("Pixel 8", "Pixel 8"),
    ("  SM-A525F  ", "SM-A525F"),
    ("a\nb\tc", "abc"),                       # control chars stripped
    # Parens stay: real model names use them ("SM-A525F (Global)"). What must
    # go is anything that could break out of the label — angle brackets, quotes,
    # separators.
    ("<script>alert(1)</script>", "scriptalert(1)script"),
    ("Pixel 8 (Global)", "Pixel 8 (Global)"),
    ('a"b|c;d', "abcd"),
    ("x" * 80, "x" * 32),                     # bounded
    ("", ""),
])
def test_clean_model_sanitises(raw, expect):
    assert _clean_model(raw) == expect


# ── Maps validation ──────────────────────────────────────────────────────────

def test_open_maps_sends_a_geo_intent(monkeypatch):
    seen = {}

    def fake_run(self, *args, timeout=8):
        seen["args"] = args
        return _Proc(0, stdout="Starting: Intent { act=android.intent.action.VIEW }")

    monkeypatch.setattr(AndroidTransport, "_run", fake_run)
    t = AndroidTransport(device_serial="emulator-5554")
    assert t.open_maps(21.028511, 105.854444) is True
    assert "android.intent.action.VIEW" in seen["args"]
    assert any(a.startswith("geo:21.028511,105.854444") for a in seen["args"])


def test_open_maps_reports_failure_when_nothing_handles_it(monkeypatch):
    """No maps app on the phone: say so, do not claim we opened something."""
    monkeypatch.setattr(
        AndroidTransport, "_run",
        lambda self, *a, timeout=8: _Proc(0, stderr="Error: No Activity found"))
    assert AndroidTransport().open_maps(1.0, 2.0) is False


def test_open_maps_swallows_adb_errors(monkeypatch):
    def boom(self, *a, **k):
        raise OSError("adb gone")

    monkeypatch.setattr(AndroidTransport, "_run", boom)
    assert AndroidTransport().open_maps(1.0, 2.0) is False


# ── the bundled APK is a shipped artifact, not build litter ──────────────────

def test_bundled_companion_apk_is_present():
    """
    A checkout without this file has a dead "Cài Companion" button.

    It was silently missing for a release: `.gitignore` carried a blanket
    `*.apk`, so `git add` skipped it and the commit that claimed to bundle it
    shipped only a gradle tweak. The negation in .gitignore is what keeps this
    passing — do not "tidy" it away.
    """
    import os

    from core import resources

    apk = resources.find_companion_apk()
    assert apk is not None, "bundled companion APK missing from the checkout"
    assert os.path.getsize(apk) > 100_000, "APK looks truncated"
