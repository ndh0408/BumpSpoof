"""
diagnostics.py — self-check ("doctor") so a user can see what is and isn't ready
without reading logs or source.

Every check returns a (name, status, detail) triple where status is PASS / WARN /
FAIL. Nothing here raises: a check that cannot run reports WARN with the reason.
The same function backs both the CLI (`py -3.13 main.py --doctor`) and the in-app
Diagnostics dialog.
"""

import os
import shutil
import socket
import subprocess
import sys
from dataclasses import dataclass
from typing import List, Optional

PASS, WARN, FAIL = "PASS", "WARN", "FAIL"
#: A fourth verdict for "this build cannot judge this here" — e.g. whether a
#: ROM has a mock-location app selected, or whether DDI is mounted. Reporting
#: UNKNOWN is honest; inventing a FAIL is not.
UNKNOWN = "UNKNOWN"


@dataclass
class Check:
    name: str
    status: str
    detail: str = ""


def _ok(name, detail=""):
    return Check(name, PASS, detail)


def _unknown(name, detail=""):
    return Check(name, UNKNOWN, detail)


def device_summary(checks: List[Check]) -> str:
    """Summary line for the per-platform doctors (tolerates UNKNOWN)."""
    n_fail = sum(c.status == FAIL for c in checks)
    n_warn = sum(c.status == WARN for c in checks)
    n_unk = sum(c.status == UNKNOWN for c in checks)
    bits = []
    if n_fail:
        bits.append(f"{n_fail} lỗi")
    if n_warn:
        bits.append(f"{n_warn} cảnh báo")
    if n_unk:
        bits.append(f"{n_unk} mục cần tự kiểm trên máy")
    return ("; ".join(bits) or "Mọi thứ sẵn sàng ✅") if bits else \
        "Mọi thứ sẵn sàng ✅"


def _python() -> Check:
    v = sys.version_info
    ver = f"{v.major}.{v.minor}.{v.micro}"
    if v[:2] >= (3, 13):
        return Check("Python", PASS, f"{ver} — đủ cho cả USB và WiFi")
    if v[:2] == (3, 12):
        return Check("Python", WARN, f"{ver} — chạy được nhưng WiFi cần 3.13+ (TLS-PSK)")
    return Check("Python", FAIL, f"{ver} — quá cũ, cần 3.12+ (khuyến nghị 3.13)")


def _module(mod: str, label: str, hard: bool = True, pip_name: str = "") -> Check:
    # pip_name: khi tên gói pip khác tên module (pywebview cài ra module
    # `webview`) — vừa để câu gợi ý cài đúng, vừa để tra được version.
    pip = pip_name or mod.replace("_", "-")
    try:
        m = __import__(mod)
    except Exception as e:
        return Check(label, FAIL if hard else WARN,
                     f"chưa cài ({type(e).__name__}) — pip install {pip}")
    ver = ""
    try:
        from importlib.metadata import version
        ver = version(pip)
    except Exception:
        ver = getattr(m, "__version__", "")
    return _ok(label, ver or "đã cài")


def _webview2_runtime() -> Check:
    """WebView2 Evergreen runtime — giao diện web không mở được cửa sổ nếu thiếu.

    Đọc Registry thay vì import webview rồi thử mở cửa sổ: doctor phải chạy
    headless được, và ba vị trí dưới đây là nơi Microsoft ghi phiên bản
    Evergreen (per-machine 64-bit, per-machine 32-bit, per-user).
    """
    label = "WebView2 Runtime"
    if sys.platform != "win32":
        return Check(label, WARN, "chỉ kiểm được trên Windows")
    import winreg

    guid = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    locations = (
        (winreg.HKEY_LOCAL_MACHINE,
         rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{guid}"),
        (winreg.HKEY_LOCAL_MACHINE,
         rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{guid}"),
        (winreg.HKEY_CURRENT_USER,
         rf"Software\Microsoft\EdgeUpdate\Clients\{guid}"),
    )
    for hive, path in locations:
        try:
            with winreg.OpenKey(hive, path) as key:
                version = winreg.QueryValueEx(key, "pv")[0]
        except OSError:
            continue
        # "0.0.0.0" là dấu vết gỡ cài đặt, không phải bản chạy được.
        if version and version != "0.0.0.0":
            return _ok(label, version)
    return Check(label, FAIL,
                 "chưa cài — giao diện web không mở được. Cài từ "
                 "https://developer.microsoft.com/microsoft-edge/webview2/")


def _wifi_capability() -> Check:
    try:
        from .transport.ios_wifi import tls_psk_supported
        if tls_psk_supported():
            return _ok("iOS WiFi (TLS-PSK)", "hỗ trợ")
        return Check("iOS WiFi (TLS-PSK)", WARN,
                     "không khả dụng trên Python này — dùng USB hoặc chạy py -3.13")
    except Exception as e:
        return Check("iOS WiFi (TLS-PSK)", WARN, f"không kiểm được ({type(e).__name__})")


def _adb() -> Check:
    if shutil.which("adb") is None:
        return Check("adb (Android)", WARN, "không thấy adb trong PATH (chỉ cần nếu dùng Android)")
    try:
        r = subprocess.run(["adb", "devices"], capture_output=True, text=True, timeout=5)
        lines = [l for l in r.stdout.strip().splitlines()[1:] if "\tdevice" in l]
        n = len(lines)
        return _ok("adb (Android)", f"có adb, {n} thiết bị 'device'")
    except Exception as e:
        return Check("adb (Android)", WARN, f"adb có nhưng lỗi chạy ({type(e).__name__})")


def _appdir_writable() -> Check:
    app = os.path.join(os.path.expanduser("~"), ".bumpspoof")
    try:
        os.makedirs(app, exist_ok=True)
        probe = os.path.join(app, ".doctor_probe")
        with open(probe, "w") as f:
            f.write("ok")
        os.remove(probe)
        return _ok("Thư mục dữ liệu", app)
    except Exception as e:
        return Check("Thư mục dữ liệu", FAIL, f"không ghi được {app} ({type(e).__name__})")


def _reach(host: str, port: int, label: str, timeout: float) -> Check:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return _ok(label, f"kết nối được {host}:{port}")
    except Exception as e:
        return Check(label, WARN, f"không tới được {host} ({type(e).__name__}) — chỉ ảnh hưởng tính năng cần mạng")


def run_diagnostics(check_network: bool = True, timeout: float = 4.0) -> List[Check]:
    """Full self-check. Network probes are optional and never FAIL (only WARN)."""
    checks = [
        _python(),
        _module("pymobiledevice3", "pymobiledevice3 (iOS)"),
        # Giao diện mặc định là web: pywebview + WebView2 là bắt buộc.
        _module("webview", "pywebview (giao diện web)", pip_name="pywebview"),
        _webview2_runtime(),
        # UI Tk cũ chỉ còn sau cờ --tk → thiếu là WARN, không phải FAIL.
        # tkintermapview/PIL thì vẫn bắt buộc: tile_server → core.tiles import
        # cả hai ở module scope, bản web thiếu chúng là chết theo.
        _module("customtkinter", "customtkinter (UI cũ --tk)", hard=False),
        _module("tkintermapview", "tkintermapview (bản đồ)"),
        _module("PIL", "Pillow (ảnh bản đồ)"),
        _module("requests", "requests (mạng)"),
        _wifi_capability(),
        _adb(),
        _appdir_writable(),
    ]
    if check_network:
        checks.append(_reach("router.project-osrm.org", 443, "Định tuyến (OSRM)", timeout))
        checks.append(_reach("nominatim.openstreetmap.org", 443, "Tìm địa điểm (Nominatim)", timeout))
        checks.append(_reach("tile.openstreetmap.org", 443, "Ảnh bản đồ (OSM tiles)", timeout))
    return checks


def summary(checks: List[Check]) -> str:
    n_fail = sum(c.status == FAIL for c in checks)
    n_warn = sum(c.status == WARN for c in checks)
    if n_fail:
        return f"{n_fail} lỗi nghiêm trọng, {n_warn} cảnh báo — xem chi tiết."
    if n_warn:
        return f"Sẵn sàng, {n_warn} cảnh báo (thường là tính năng tuỳ chọn)."
    return "Mọi thứ sẵn sàng ✅"


def format_report(checks: List[Check]) -> str:
    icon = {PASS: "✅", WARN: "⚠️ ", FAIL: "❌", UNKNOWN: "❔"}
    lines = [f"{icon.get(c.status, '·')} {c.name:24} {c.detail}" for c in checks]
    return "\n".join(lines) + "\n\n" + summary(checks)


def main(argv=None) -> int:
    print("BumpSpoof — Chẩn đoán hệ thống\n" + "=" * 40)
    checks = run_diagnostics()
    print(format_report(checks))
    return 1 if any(c.status == FAIL for c in checks) else 0


# ── per-platform doctors (v2.1) ──────────────────────────────────────────────

_COMPANION_PKG = "co.bumpspoof.companion"
_COMPANION_PROTOCOL = 2


def _adb_run(serial: Optional[str], *args, timeout: float = 6):
    cmd = ["adb"]
    if serial:
        cmd += ["-s", serial]
    cmd += list(args)
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def android_diagnostics(serial: Optional[str] = None,
                        transport=None) -> List[Check]:
    """
    Doctor chuyên Android: adb, thiết bị, Companion, backend đang chạy.

    `transport` cho phép tái dùng link đang sống (nếu có) thay vì mở kết nối
    mới — doctor không bao giờ giành thiết bị với phiên mô phỏng đang chạy.
    """
    from core.transport.status import ErrorCode

    checks: List[Check] = []
    if shutil.which("adb") is None:
        checks.append(Check(
            "ADB", FAIL,
            "không thấy adb trong PATH — cài Android Platform Tools."))
        return checks
    try:
        r = subprocess.run(["adb", "devices"], capture_output=True, text=True,
                           timeout=5)
    except Exception as e:
        checks.append(Check("ADB", WARN, f"adb có nhưng lỗi chạy ({type(e).__name__})"))
        r = None

    devices: dict = {}
    if r is not None:
        for line in (r.stdout or "").strip().splitlines()[1:]:
            if "\t" not in line:
                continue
            s, state_str = line.split("\t", 1)
            devices[s] = state_str.strip()

    if serial:
        state = devices.get(serial)
        if state == "device":
            checks.append(_ok("Thiết bị", f"{serial} đã cấp quyền USB debugging"))
        elif state == "unauthorized":
            checks.append(Check(
                "Thiết bị", FAIL,
                f"{serial} chưa bấm 'Cho phép USB debugging' trên máy — "
                "rút cắm, mở khoá, cắm lại rồi bấm Cho phép."))
        elif state is None:
            checks.append(Check(
                "Thiết bị", WARN, f"không thấy {serial} — kiểm tra cáp/cổng."))
        else:
            checks.append(Check("Thiết bị", WARN, f"{serial}: {state}"))
    else:
        n = sum(1 for st in devices.values() if st == "device")
        checks.append(Check("Thiết bị", PASS if n else WARN,
                            f"{n} máy Android ở trạng thái 'device'"))

    # Companion: installed? version? protocol?
    installed = False
    if serial and devices.get(serial) == "device":
        try:
            r = _adb_run(serial, "shell", "pm", "list", "packages",
                         _COMPANION_PKG)
            installed = _COMPANION_PKG in (r.stdout or "")
        except Exception:
            installed = False
        if installed:
            checks.append(_ok("Companion APK", "đã cài"))
            ver = ""
            try:
                rr = _adb_run(serial, "shell", "dumpsys", "package",
                              _COMPANION_PKG)
                for ln in (rr.stdout or "").splitlines():
                    ln = ln.strip()
                    if ln.startswith("versionName="):
                        ver = ln.split("=", 1)[1].strip()
                        break
            except Exception:
                pass
            checks.append(_ok("Companion phiên bản", ver or "không đọc được"))
            checks.append(_unknown(
                "Giao thức companion",
                f"app nói v{_COMPANION_PROTOCOL} — xác nhận khi bắt đầu một "
                "phiên (hello/ack)."))
        else:
            checks.append(Check(
                "Companion APK", WARN,
                "chưa cài — bấm 'Cài Companion' trong màn Thiết bị để tự cài "
                "từ APK đi kèm."))
        # Mock location app selection: ROM-dependent, never invent a FAIL.
        mock_app = ""
        try:
            rm = _adb_run(serial, "shell", "settings", "get", "secure",
                          "mock_location")
            mock_app = str((rm.stdout or "")).strip()
        except Exception:
            mock_app = ""
        if mock_app and mock_app not in ("null", "none", ""):
            shown = mock_app[:40]
            checks.append(_ok("Mock location app", f"đã chọn ({shown})"))
        else:
            checks.append(_unknown(
                "Mock location app",
                "ROM không trả lời được — kiểm tay: Developer Options › "
                "'Select mock location app'."))
    else:
        checks.append(Check(
            "Companion APK", UNKNOWN,
            "cần một máy Android đã cấp quyền mới kiểm được."))

    # Active backend / live link.
    if transport is not None:
        try:
            st = transport.backend_status()
        except Exception:
            st = {}
        backend = st.get("backend_id")
        if st.get("connected"):
            label = {"companion": "Companion", "emu": "Console giả lập",
                     "cmd": "cmd location"}.get(backend, backend or "?")
            checks.append(_ok("Backend đang chạy", label))
            covered = (st.get("detail") or {}).get("providers") or []
            if backend == "companion" and covered:
                # Naming the providers turns "app X does not see me" from a
                # mystery into a checkable fact.
                if "fused" in covered:
                    checks.append(_ok(
                        "Phủ provider", " · ".join(covered)))
                else:
                    checks.append(Check(
                        "Phủ provider", WARN,
                        " · ".join(covered) + " — thiếu 'fused', ứng dụng dùng "
                        "Google Play Services có thể vẫn giữ vị trí cũ."))
            note = st.get("mock_note") or ""
            if st.get("mock_state") == "true":
                checks.append(Check(
                    "Cờ mock của vị trí", UNKNOWN,
                    note or "Vị trí do test provider cung cấp."))
        else:
            checks.append(_unknown("Backend đang chạy", "chưa có phiên nào."))
        err = st.get("last_error_code") or ""
        if err:
            try:
                msg = ErrorCode(err)
                from core.transport.status import user_message_for_code
                checks.append(Check("Lỗi gần nhất", WARN,
                                    user_message_for_code(msg)))
            except ValueError:
                checks.append(Check("Lỗi gần nhất", WARN, err))
    else:
        checks.append(_unknown("Backend đang chạy",
                               "chưa có phiên nào đang chạy để đọc."))
    return checks


def _pm3_version() -> str:
    """pymobiledevice3 version string, '' when absent (seam for tests)."""
    try:
        from importlib.metadata import version as _v
        return _v("pymobiledevice3")
    except Exception:
        pass
    try:
        import pymobiledevice3
        return getattr(pymobiledevice3, "__version__", "?")
    except Exception:
        return ""


def ios_diagnostics() -> List[Check]:
    """Doctor chuyên iOS: pymobiledevice3, thiết bị, trust, WiFi, DDI."""
    from core import storage as _storage

    checks: List[Check] = []
    pm3_ver = _pm3_version()
    if not pm3_ver:
        checks.append(Check(
            "pymobiledevice3", FAIL,
            "chưa cài — pip install pymobiledevice3 (bắt buộc cho iOS)."))
        return checks
    checks.append(_ok("pymobiledevice3", pm3_ver or "đã cài"))

    # USB device probe (bounded; never raises).
    info = None
    try:
        from core.transport.ios import IOSTransport
        t = IOSTransport()
        if t.available():
            info = t.probe_device(timeout=6.0)
    except Exception:
        info = None
    if info and info.get("version"):
        checks.append(_ok("iPhone qua USB",
                          f"{info.get('name', 'iPhone')} · iOS {info['version']}"))
    elif isinstance(info, dict) and info.get("error"):
        err_text = str(info["error"])
        if "Pair" in err_text or "Password" in err_text:
            checks.append(Check(
                "Tin cậy / Pairing", WARN,
                "iPhone chưa tin cậy máy này — mở khoá, bấm 'Tin cậy'."))
        elif "Developer" in err_text:
            checks.append(Check(
                "Developer Mode", WARN,
                "bật Developer Mode: Cài đặt › Quyền riêng tư & Bảo mật."))
        else:
            checks.append(Check("iPhone qua USB", WARN,
                                err_text[:160]))
    else:
        checks.append(_unknown(
            "iPhone qua USB",
            "không thấy iPhone — cắm cáp, mở khoá màn hình rồi thử lại."))

    # Developer Mode / DDI cannot be judged without a tunnel: say so.
    checks.append(_unknown(
        "Developer Mode",
        "iOS 16+ cần bật trong Cài đặt › Quyền riêng tư & Bảo mật › "
        "Developer Mode."))
    checks.append(_unknown(
        "DDI (Developer Disk Image)",
        "app tự mount khi chạy trên iOS 16-; nếu được nhắc, làm theo hướng "
        "dẫn trong app. Không kiểm trước được từ đây."))

    from .transport.ios_wifi import tls_psk_supported

    wifi = tls_psk_supported()
    checks.append(Check(
        "iOS WiFi (TLS-PSK)", PASS if wifi else WARN,
        "hỗ trợ" if wifi else
        "Python này không có TLS-PSK — dùng USB hoặc Python 3.13+."))

    last_wifi = _storage.last_wifi()
    if last_wifi:
        checks.append(_ok(
            "Điểm WiFi đã nhớ",
            f"{last_wifi.get('ip')}:{last_wifi.get('port')} — sẽ thử điểm này "
            "trước khi quét mạng."))
    else:
        checks.append(_unknown(
            "Điểm WiFi đã nhớ",
            "chưa có — cắm USB một lần và bật 'Bật WiFi cho iPhone'."))
    return checks


if __name__ == "__main__":
    raise SystemExit(main())
