"""ensure_ready — one-click Android setup over adb (no shell, all argv+timeout)."""


import core.transport.android_adb as mod
from core.transport.android_adb import AndroidTransport


class _Proc:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def test_ensure_ready_full_auto_when_companion_present(monkeypatch):
    t = AndroidTransport(device_serial="emulator-5554")
    monkeypatch.setattr(t, "_companion_installed", lambda: True)
    calls = []
    monkeypatch.setattr(t, "_run",
                        lambda *a, **k: calls.append(a) or _Proc(0))
    # Companion nghe ngay ở lần poll đầu
    monkeypatch.setattr(t, "_forward", lambda: True)
    monkeypatch.setattr(t, "_open_socket", lambda timeout=1.2: True)
    monkeypatch.setattr(t, "_close_socket", lambda: None)

    result = t.ensure_ready(timeout_s=2.0)

    assert result["ok"] is True
    joined = [" ".join(a) for a in calls]
    # pm grant cả hai quyền vị trí runtime
    assert any("pm grant co.bumpspoof.companion android.permission.ACCESS_FINE_LOCATION" in s
               for s in joined)
    assert any("android.permission.ACCESS_COARSE_LOCATION" in s for s in joined)
    # appops mock_location thay bước chọn tay
    assert any("appops set co.bumpspoof.companion android:mock_location allow" in s
               for s in joined)
    # am start mở service trên máy
    assert any("am start -n co.bumpspoof.companion/.MainActivity" in s
               for s in joined)
    # không cài lại khi đã có
    assert not any("install" in s for s in joined)


def test_ensure_ready_installs_missing_apk(monkeypatch):
    t = AndroidTransport(device_serial="emulator-5554")
    state = {"installed": False}

    def installed():
        return state["installed"]

    def auto_install():
        state["installed"] = True
        t.auto_install_note = "Đã TỰ CÀI"
        return True

    monkeypatch.setattr(t, "_companion_installed", installed)
    monkeypatch.setattr(t, "_auto_install_companion", auto_install)
    monkeypatch.setattr(t, "_run", lambda *a, **k: _Proc(0))
    monkeypatch.setattr(t, "_forward", lambda: True)
    monkeypatch.setattr(t, "_open_socket", lambda timeout=1.2: True)
    monkeypatch.setattr(t, "_close_socket", lambda: None)

    result = t.ensure_ready(timeout_s=2.0)
    assert result["ok"] is True
    assert state["installed"] is True


def test_ensure_ready_reports_manual_step_when_appops_refused(monkeypatch):
    """ROM chặn appops qua adb -> note hướng dẫn, không im lặng."""
    t = AndroidTransport(device_serial="emulator-5554")
    monkeypatch.setattr(t, "_companion_installed", lambda: True)

    def fake_run(*a, **k):
        cmd = " ".join(a)
        if "appops" in cmd:
            return _Proc(1, stderr="not allowed")   # ROM từ chối
        return _Proc(0)

    monkeypatch.setattr(t, "_run", fake_run)
    monkeypatch.setattr(t, "_forward", lambda: True)
    monkeypatch.setattr(t, "_open_socket", lambda timeout=1.2: True)
    monkeypatch.setattr(t, "_close_socket", lambda: None)

    result = t.ensure_ready(timeout_s=2.0)
    assert result["ok"] is True          # companion vẫn nghe được
    assert any("Select mock location app" in n for n in result["notes"])


def test_ensure_ready_times_out_with_actionable_note(monkeypatch):
    t = AndroidTransport(device_serial="emulator-5554")
    monkeypatch.setattr(t, "_companion_installed", lambda: True)
    monkeypatch.setattr(t, "_run", lambda *a, **k: _Proc(0))
    monkeypatch.setattr(t, "_forward", lambda: False)
    monkeypatch.setattr(mod.time, "sleep", lambda *_: None)

    result = t.ensure_ready(timeout_s=1.0)
    assert result["ok"] is False
    assert any("12345" in n for n in result["notes"])


def test_ensure_ready_every_subprocess_has_timeout(monkeypatch):
    """Một lệnh adb treo phải không bao giờ treo luồng thiết lập."""
    t = AndroidTransport(device_serial="emulator-5554")
    monkeypatch.setattr(t, "_companion_installed", lambda: True)
    missing = []

    def fake_run(*a, **k):
        if "timeout" not in k or not k["timeout"]:
            missing.append(a)
        return _Proc(0)

    monkeypatch.setattr(t, "_run", fake_run)
    monkeypatch.setattr(t, "_forward", lambda: True)
    monkeypatch.setattr(t, "_open_socket", lambda timeout=1.2: True)
    monkeypatch.setattr(t, "_close_socket", lambda: None)

    t.ensure_ready(timeout_s=2.0)
    assert not missing
