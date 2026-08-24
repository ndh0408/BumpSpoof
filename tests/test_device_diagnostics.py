"""Device doctors + the structured-status/companion bridge APIs (v2.1)."""


import pytest

from core import diagnostics, storage
import ui_bridge


# ── shared helpers ───────────────────────────────────────────────────────────

class _Proc:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def _isolated_store(tmp_path, monkeypatch):
    app = tmp_path / ".bumpspoof"
    monkeypatch.setattr(storage, "APP_DIR", str(app))
    monkeypatch.setattr(storage, "TOURS_FILE", str(app / "tours.json"))
    monkeypatch.setattr(storage, "FAVS_FILE", str(app / "favorites.json"))
    monkeypatch.setattr(storage, "DEVICES_FILE", str(app / "devices.json"))
    monkeypatch.setattr(storage, "RUN_FILE", str(app / "active_run.json"))
    return app


# ── android doctor ───────────────────────────────────────────────────────────

def test_android_doctor_without_adb_fails_fast(monkeypatch):
    monkeypatch.setattr(diagnostics.shutil, "which", lambda name: None)
    checks = diagnostics.android_diagnostics()
    assert checks[0].status == diagnostics.FAIL
    assert "adb" in checks[0].name.lower()


def _android_env(monkeypatch, *, state="device", companion=True,
                 version="2.1.0", mock_app="null"):
    """Standard adb fixture: one authorized device with a companion."""
    monkeypatch.setattr(diagnostics.shutil, "which", lambda name: "adb")

    def fake_run(cmd, *a, **k):
        joined = " ".join(cmd)
        if joined.startswith("adb devices"):
            return _Proc(0, stdout=f"List of devices attached\nABC123\t{state}\n")
        if "pm list packages" in joined:
            return _Proc(
                0, stdout=f"package:{diagnostics._COMPANION_PKG}\n"
                if companion else "")
        if "dumpsys package" in joined:
            return _Proc(0, stdout=f"  versionName={version}\n")
        if "settings get secure mock_location" in joined:
            return _Proc(0, stdout=mock_app)
        return _Proc(0)

    monkeypatch.setattr(diagnostics.subprocess, "run", fake_run)


def test_android_doctor_happy_path(monkeypatch):
    _android_env(monkeypatch)
    checks = diagnostics.android_diagnostics(serial="ABC123")
    by_name = {c.name: c for c in checks}
    assert by_name["Thiết bị"].status == diagnostics.PASS
    assert by_name["Companion APK"].status == diagnostics.PASS
    assert by_name["Companion phiên bản"].detail == "2.1.0"
    # ROM did not answer about the mock-location app -> UNKNOWN, never FAIL.
    assert by_name["Mock location app"].status == diagnostics.UNKNOWN
    # No live session -> backend check is UNKNOWN, not invented.
    assert by_name["Backend đang chạy"].status == diagnostics.UNKNOWN


def test_android_doctor_flags_unauthorized_device(monkeypatch):
    _android_env(monkeypatch, state="unauthorized")
    checks = diagnostics.android_diagnostics(serial="ABC123")
    device = next(c for c in checks if c.name == "Thiết bị")
    assert device.status == diagnostics.FAIL
    assert "Cho phép" in device.detail


def test_android_doctor_reports_live_backend_from_transport(monkeypatch):
    _android_env(monkeypatch)

    class LiveTransport:
        def backend_status(self):
            return {
                "connected": True, "backend_id": "companion",
                "mock_state": "true", "mock_note": "test provider",
                "last_error_code": "",
            }

    checks = diagnostics.android_diagnostics(serial="ABC123",
                                             transport=LiveTransport())
    backend = next(c for c in checks if c.name == "Backend đang chạy")
    assert backend.status == diagnostics.PASS
    assert "Companion" in backend.detail
    flag = next(c for c in checks if c.name == "Cờ mock của vị trí")
    assert flag.status == diagnostics.UNKNOWN   # honest, no bypass claims


# ── ios doctor ───────────────────────────────────────────────────────────────

def test_ios_doctor_without_pymobiledevice3(monkeypatch):
    """pm3 missing -> FAIL with the pip hint (never a crash)."""
    monkeypatch.setattr(diagnostics, "_pm3_version", lambda: "")
    checks = diagnostics.ios_diagnostics()
    pm3 = next(c for c in checks if "pymobiledevice3" in c.name)
    assert pm3.status == diagnostics.FAIL
    assert "pip install" in pm3.detail


def test_ios_doctor_with_connected_iphone(monkeypatch):
    class FakeTransport:
        @staticmethod
        def available():
            return True

        def probe_device(self, timeout=8.0):
            return {"version": "18.2", "name": "Kayn", "udid": "X"}

    import core.transport.ios as ios_mod
    monkeypatch.setattr(ios_mod, "IOSTransport", FakeTransport)
    checks = diagnostics.ios_diagnostics()
    usb = next(c for c in checks if c.name == "iPhone qua USB")
    assert usb.status == diagnostics.PASS
    assert "18.2" in usb.detail
    ddi = next(c for c in checks if "DDI" in c.name)
    assert ddi.status == diagnostics.UNKNOWN   # cannot judge without tunnel


def test_device_summary_counts_unknowns():
    checks = [
        diagnostics.Check("a", diagnostics.PASS),
        diagnostics.Check("b", diagnostics.UNKNOWN),
        diagnostics.Check("c", diagnostics.WARN),
    ]
    text = diagnostics.device_summary(checks)
    assert "1 cảnh báo" in text and "1 mục cần tự kiểm" in text


# ── bridge APIs ──────────────────────────────────────────────────────────────

def test_transport_status_idle_shape(tmp_path, monkeypatch):
    _isolated_store(tmp_path, monkeypatch)
    api = ui_bridge.Api(ui_bridge.UiBus())
    data = api.transport_status()["data"]
    assert data["telemetry"]["state"] == "idle"
    assert data["backend"] is None


def test_transport_status_merges_engine_and_backend(tmp_path, monkeypatch):
    _isolated_store(tmp_path, monkeypatch)
    api = ui_bridge.Api(ui_bridge.UiBus())

    class FakeEngine:
        def telemetry(self):
            return {"state": "running", "stay_enabled": True,
                    "stay_elapsed_s": 12.5}

    class FakeTransport:
        supports_ack = True

        def backend_status(self):
            return {"connected": True, "backend_id": "emu",
                    "mock_state": "false"}

    with api._lock:
        api._engine = FakeEngine()
        api._transport = FakeTransport()
    data = api.transport_status()["data"]
    assert data["backend"]["backend_id"] == "emu"
    assert data["telemetry"]["stay_elapsed_s"] == 12.5


def test_start_stay_rejected_while_running(tmp_path, monkeypatch):
    _isolated_store(tmp_path, monkeypatch)
    api = ui_bridge.Api(ui_bridge.UiBus())

    class BusyEngine:
        running = True

    with api._lock:
        api._engine = BusyEngine()
    result = api.start_stay(10.0, 106.0)
    assert result["ok"] is False
    assert "đang chạy" in result["error"]


def test_companion_apis_require_an_android_device(tmp_path, monkeypatch):
    _isolated_store(tmp_path, monkeypatch)
    api = ui_bridge.Api(ui_bridge.UiBus())
    res = api.companion_install()          # default settings have no device
    assert res["ok"] is False
    res = api.open_developer_options()
    assert res["ok"] is False


def test_stay_settings_live_apply(tmp_path, monkeypatch):
    _isolated_store(tmp_path, monkeypatch)
    api = ui_bridge.Api(ui_bridge.UiBus())

    class FakeStay:
        enabled = False
        duration_seconds = None
        tick_seconds = 1.5

    class FakeEngine:
        stay = FakeStay()
        speed_ms = 1.0
        noise = type("N", (), {"sigma_m": 0.0})()
        rest_seconds = 0.0
        walk_speed = 1.0
        loop = pingpong = False

    eng = FakeEngine()
    with api._lock:
        api._engine = eng
    snap = api.set_settings({"stay_minutes": 10, "stay_tick_s": 2.0,
                             "stay_enabled": True})["data"]
    assert snap["stay_minutes"] == 10
    assert eng.stay.enabled is True
    assert eng.stay.duration_seconds == pytest.approx(600.0)
    assert eng.stay.tick_seconds == pytest.approx(2.0)
    # Unlimited preset.
    api.set_settings({"stay_minutes": 0})
    assert eng.stay.duration_seconds is None
