"""
android_adb.py — Android transport via ADB.

Tries three backends, in priority order:

  1. Companion APK  (adb forward tcp:12345 → MockLocationService)
  2. Emulator console  (`adb emu geo fix`) — AOSP AVD, LDPlayer, MuMu, and any
                    other QEMU-based emulator. This is the emulator's *own* GPS
                    control channel: the coordinate is injected at the
                    virtual-hardware layer, below Android, so the guest OS sees
                    an ordinary GPS reading. It is the standard way to give an
                    emulator a location, and it is why this path is preferred
                    where it exists. Physical devices have no such console.
  3. cmd location   (`adb shell cmd location providers set-test-provider-*`)
                    Android 10+, no APK. Works on physical devices and cloud
                    phones. Produces Location objects flagged
                    isFromMockProvider = true, which is what Android's test
                    provider API is for.

Some applications deliberately reject readings carrying the mock flag, because
they exist to let other people trust the location you share. Where that applies,
backend 3 will not satisfy them — that is those applications working as
designed, and this module does not try to defeat it.

Device setup:
  Developer Options → USB debugging: ON
  For companion: install APK, then Select mock location app → BumpSpoof Companion
  For cmd location: nothing else — we grant shell mock_location via appops.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import threading
import time
from typing import List, Optional

from .base import BaseTransport
from .status import BackendId, ErrorCode, MockState, TransportStatus
from ..logging_setup import get_logger

log = get_logger("android")

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_PROVIDERS = ("gps", "fused", "network")

#: Companion wire protocol this build speaks. v1 was fire-and-forget JSON with
#: no reply; v2 adds a hello/hello_ack handshake and per-fix ack/error frames.
#: A v1 companion simply ignores the extra "type"/"fix_id" keys (it reads only
#: the numeric fields it knows), so one frame shape serves both.
COMPANION_PROTOCOL = 2

#: Longest inbound line the reader will buffer before dropping the rest. A
#: wedged peer streaming garbage must cost memory, not the service.
_COMPANION_MAX_LINE = 64 * 1024

#: How long send_location waits for the companion's ack before labelling the
#: fix best-effort. Short on purpose: the engine tick is ~0.5 s and an unacked
#: fix is not a failure — it is exactly what telemetry's ack/best-effort split
#: exists to show.
COMPANION_ACK_WAIT_S = 0.25

VALID_FALLBACK_POLICIES = ("auto", "warn", "strict")


def _console_token() -> str:
    """Emulator console auth token (~/.emulator_console_auth_token), '' nếu không có."""
    try:
        with open(os.path.join(os.path.expanduser("~"),
                               ".emulator_console_auth_token"),
                  "r", encoding="utf-8") as fh:
            return fh.readline().strip()
    except OSError:
        return ""


def _console_port_for(serial: Optional[str]) -> Optional[int]:
    """
    Console port của giả lập suy từ serial adb.

    `emulator-5554` → console 5554 (adb là 5555). Dạng `127.0.0.1:5555`
    (LDPlayer đăng ký kép) → console 5554. Serial khác → None.
    """
    if not serial:
        return None
    if serial.startswith("emulator-"):
        try:
            return int(serial.split("-", 1)[1])
        except ValueError:
            return None
    if serial.startswith("127.0.0.1:"):
        try:
            return int(serial.split(":", 1)[1]) - 1
        except ValueError:
            return None
    return None


def _client_version() -> str:
    """App version for the companion hello frame."""
    from .. import __version__
    return __version__


def _clean_model(raw: str) -> str:
    """
    Make a device-supplied model string safe to show.

    The value comes off the phone, so it is untrusted input: keep it short,
    printable and free of the separators the UI builds labels with.
    """
    out = []
    for ch in raw.strip()[:32]:
        if ch.isalnum() or ch in " _-+.()":
            out.append(ch)
    return " ".join("".join(out).split())


def _dedupe_serials(serials: List[str]) -> List[str]:
    """
    Collapse the same device listed twice.

    LDPlayer (and some other emulators) register both `emulator-5554` and
    `127.0.0.1:5555` for one instance — adb's console port N pairs with adb
    port N+1. Showing both filled the device picker with duplicates and let a
    user pick a serial that behaves subtly differently. Keep the `emulator-*`
    form and drop the matching `127.0.0.1:(N+1)` twin.
    """
    emu_ports = set()
    for s in serials:
        if s.startswith("emulator-"):
            try:
                emu_ports.add(int(s.split("-", 1)[1]))
            except ValueError:
                pass
    out = []
    for s in serials:
        if s.startswith("127.0.0.1:"):
            try:
                port = int(s.split(":", 1)[1])
            except ValueError:
                port = -1
            if (port - 1) in emu_ports:
                continue  # same instance as emulator-(port-1)
        out.append(s)
    return out


class AndroidTransport(BaseTransport):
    name = "android"
    PORT = 12345

    def __init__(self, device_serial: Optional[str] = None,
                 fallback_policy: str = "warn"):
        super().__init__()
        if fallback_policy not in VALID_FALLBACK_POLICIES:
            raise ValueError(
                f"fallback_policy phải là một trong {VALID_FALLBACK_POLICIES}")
        self.device_serial = device_serial
        self.fallback_policy = fallback_policy
        self._sock: Optional[socket.socket] = None
        self._shell: Optional[subprocess.Popen] = None
        self._mode: Optional[str] = None  # companion | emu | cmd
        self._providers: List[str] = []
        self._status = ""
        # Structured error tracking (see core/transport/status.py).
        self._last_error_code: Optional[ErrorCode] = None
        self._last_error_message = ""
        #: True when connect() had to settle for a more limited backend than
        #: the preferred one - the UI surfaces this as a visible warning.
        self.fallback_warning = ""
        #: Ghi chú từ lượt tự thiết lập gần nhất (ROM chặn appops…). Được gán
        #: mới trong connect(), không append vào list class-level.
        self.setup_notes: List[str] = []
        # Companion protocol state.
        self.companion_protocol = 0          # 0 = unknown / legacy v1
        self.companion_version = ""
        #: Location providers the companion reported owning at handshake time.
        #: Empty for a legacy companion that never says (protocol < 2).
        self.companion_providers: List[str] = []
        #: serial -> friendly model, filled by list_devices_detailed(). Cached
        #: because backend_status() is polled by the UI several times a second
        #: and must stay free of subprocess calls.
        self._model_cache: dict = {}
        self._fix_seq = 0
        self._ack_lock = threading.Lock()
        self._acked_ids: set = set()
        self._ack_errors: dict = {}
        self._reader: Optional[threading.Thread] = None

    def status(self) -> str:
        return self._status

    # ── structured status ──────────────────────────────────────────────────

    def backend_status(self) -> dict:
        """
        One honest snapshot of the link, for UI + Doctor + debug bundle.

        Mock states are facts about how Android labels fixes from each path,
        not claims about fooling any app:
          companion/cmd -> test-provider fixes (flagged mock by the OS)
          emu           -> injected at the virtual-GPS layer (not flagged)
        """
        mode = self._mode
        detail: dict = {"fallback_policy": self.fallback_policy}
        if mode == "companion":
            mock_state = MockState.TRUE
            backend = BackendId.COMPANION.value
            connection_type = "adb-tcp"
            connected = self._sock is not None
            supports_ack = self.companion_protocol >= COMPANION_PROTOCOL
            detail.update({
                "companion_protocol": self.companion_protocol or None,
                "companion_version": self.companion_version or None,
                "expected_protocol": COMPANION_PROTOCOL,
            })
            if self.companion_providers:
                detail["providers"] = list(self.companion_providers)
                # Apps built on Play Services read the *fused* provider. A
                # companion that only owns gps still shows a location in
                # Settings while those apps sit on their last real fix, so the
                # gap is worth naming rather than leaving to guesswork.
                if "fused" not in self.companion_providers:
                    detail["provider_note"] = (
                        "Companion không chiếm được provider 'fused' trên máy "
                        "này — ứng dụng dùng Google Play Services có thể vẫn "
                        "giữ vị trí cũ. Cài lại Companion mới nhất; nếu vẫn "
                        "vậy thì ROM chặn.")
            if (self.companion_protocol
                    and self.companion_protocol < COMPANION_PROTOCOL):
                detail["protocol_note"] = (
                    "Companion cũ hơn app — vẫn chạy nhưng không có ACK. "
                    "Cài lại Companion để biết chắc fix đã áp dụng.")
        elif mode == "emu":
            mock_state = MockState.FALSE
            backend = BackendId.EMULATOR.value
            connection_type = "adb-console"
            connected = True
            supports_ack = False
        elif mode == "cmd":
            mock_state = MockState.TRUE
            backend = BackendId.CMD.value
            connection_type = "adb-shell"
            connected = bool(self._providers)
            supports_ack = False
            detail["providers"] = list(self._providers)
        else:
            mock_state = MockState.UNKNOWN
            backend = None
            connection_type = ""
            connected = False
            supports_ack = False

        if self.fallback_warning:
            detail["fallback_warning"] = self.fallback_warning
        if self.auto_install_note:
            # Chỉ hiển thị ở khối trạng thái (không toast khi connect) — người
            # dùng bấm 'Cài Companion' mới nhận toast kết quả.
            detail["auto_install_note"] = self.auto_install_note
        if self.setup_notes:
            detail["setup_notes"] = list(self.setup_notes)

        device_label = ""
        if self.device_serial:
            # Prefer the model ("Pixel 8") over the transport handle
            # ("emulator-5554"): the status block is read by a person deciding
            # whether the right phone is connected. Falls back to a shortened
            # serial when the ROM reports no model, or adb is gone.
            serial = self.device_serial
            device_label = (self._model_cache.get(serial)
                            or (serial if len(serial) <= 16
                                else f"{serial[:8]}…{serial[-4:]}"))

        st = TransportStatus(
            platform="android",
            backend_id=backend,
            connection_type=connection_type,
            mock_state=mock_state,
            connected=connected,
            healthy=connected,
            supports_ack=supports_ack,
            requires_mock_location_app=mode in ("companion", "cmd"),
            device_label=device_label,
            last_error_code=(self._last_error_code.value
                             if self._last_error_code else ""),
            last_error_message=(self._last_error_message
                                if self._last_error_code else ""),
            detail=detail,
        )
        return st.to_dict()

    def _note_error(self, code: ErrorCode, message: str = "") -> None:
        self._last_error_code = code
        self._last_error_message = message

    # ── discovery ──────────────────────────────────────────────────────────

    def list_devices(self) -> List[str]:
        return [d["serial"] for d in self.list_devices_detailed()]

    def list_devices_detailed(self) -> List[dict]:
        """
        Connected devices as ``{"serial", "model", "label"}``.

        `adb devices -l` already carries `model:` for every device, so the
        friendly name costs no extra round trip. It matters: a picker showing
        `emulator-5554` and `127.0.0.1:5556` tells the user nothing about which
        phone is which, while "Pixel 8" does. `label` is what the UI shows and
        always falls back to the serial when the ROM reports no model.
        """
        try:
            r = subprocess.run(
                ["adb", "devices", "-l"], capture_output=True, text=True, timeout=5
            )
        except (subprocess.TimeoutExpired, FileNotFoundError):
            self._status = "Không tìm thấy adb (cài Android Platform Tools)."
            return []
        except Exception:
            return []

        models: dict = {}
        serials: List[str] = []
        for ln in (r.stdout or "").strip().splitlines()[1:]:   # drop header
            if "\tdevice" not in ln and " device " not in f" {ln} ":
                continue
            parts = ln.split()
            if not parts or parts[1:2] != ["device"]:
                continue
            serial = parts[0]
            serials.append(serial)
            for token in parts[2:]:
                if token.startswith("model:"):
                    models[serial] = _clean_model(token.split(":", 1)[1])
                    break

        out = []
        for serial in _dedupe_serials(serials):
            model = models.get(serial, "")
            if model:
                self._model_cache[serial] = model
            out.append({"serial": serial, "model": model,
                        "label": model or serial})
        return out

    # ── helpers ────────────────────────────────────────────────────────────

    def _adb(self, *args) -> List[str]:
        cmd = ["adb"]
        if self.device_serial:
            cmd += ["-s", self.device_serial]
        return cmd + list(args)

    def _run(self, *args, timeout: float = 8) -> subprocess.CompletedProcess:
        return subprocess.run(
            self._adb(*args),
            capture_output=True,
            timeout=timeout,
            text=True,
        )

    def _forward(self) -> bool:
        try:
            r = subprocess.run(
                self._adb("forward", f"tcp:{self.PORT}", f"tcp:{self.PORT}"),
                capture_output=True, timeout=5,
            )
            return r.returncode == 0
        except Exception:
            return False

    def _remove_forward(self) -> None:
        try:
            subprocess.run(
                self._adb("forward", "--remove", f"tcp:{self.PORT}"),
                capture_output=True, timeout=3,
            )
        except Exception:
            pass

    def _open_socket(self, timeout: float = 1.2) -> bool:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(timeout)
            s.connect(("127.0.0.1", self.PORT))
            s.settimeout(None)
            self._sock = s
            return True
        except Exception:
            self._sock = None
            return False

    def _close_socket(self) -> None:
        self._stop_reader()
        if self._sock is None:
            return
        try:
            self._sock.close()
        except Exception:
            pass
        self._sock = None

    def _close_shell(self) -> None:
        if self._shell is None:
            return
        try:
            if self._shell.stdin:
                self._shell.stdin.close()
        except Exception:
            pass
        try:
            self._shell.kill()
        except Exception:
            pass
        self._shell = None

    def _open_shell(self) -> bool:
        self._close_shell()
        try:
            self._shell = subprocess.Popen(
                self._adb("shell"),
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                bufsize=0,
                creationflags=_CREATE_NO_WINDOW,
            )
            return self._shell.poll() is None
        except Exception:
            self._shell = None
            return False

    # ── lifecycle ──────────────────────────────────────────────────────────

    def connect(self) -> bool:
        self.disconnect()
        if self.device_serial and self.device_serial not in self._model_cache:
            # One adb round trip per session so the status block can say
            # "Pixel 8" instead of "emulator-5554". Best effort: a device that
            # answers `connect` but not `devices -l` still connects fine.
            try:
                self.list_devices_detailed()
            except Exception:
                log.debug("không đọc được model thiết bị", exc_info=True)
        self._last_error_code = None
        self._last_error_message = ""
        self.fallback_warning = ""
        # Companion chưa có trên máy mà build có sẵn APK đi kèm -> tự cài luôn,
        # không chỉ khuyến nghị. Thất bại (không APK, cài lỗi) không chặn các
        # backend sau: đây là nỗ lực tốt nhất, có log.
        if not self._companion_installed():
            self._auto_install_companion()
        if self._try_companion():
            self._mode = "companion"
            self._status = "Đã kết nối companion APK."
            if self.companion_protocol and self.companion_protocol < COMPANION_PROTOCOL:
                self.fallback_warning = (
                    f"Companion v{self.companion_version or '?'} dùng giao thức "
                    f"cũ hơn app (v{COMPANION_PROTOCOL}) — không có ACK xác nhận "
                    "fix đã áp dụng. Cài lại Companion.")
                self._note_error(ErrorCode.COMPANION_VERSION_MISMATCH)
            return True
        # Companion CÓ trên máy nhưng chưa nghe được cổng — tự thiết lập
        # (grant quyền + appops mock + am start) rồi thử đúng một lượt nữa
        # trước khi hạ xuống backend hạn chế hơn. Đây là phần làm cho
        # "một nút là xong" thành thật, kể cả khi máy vừa cài lại app.
        if self._companion_installed():
            try:
                ready = self.ensure_ready()
            except Exception:
                log.debug("ensure_ready trong connect lỗi", exc_info=True)
                ready = {"ok": False, "notes": []}
            self.setup_notes = list(ready.get("notes") or [])
            if self._try_companion():
                self._mode = "companion"
                self._status = "Đã kết nối companion APK (tự thiết lập)."
                if self.companion_protocol and \
                        self.companion_protocol < COMPANION_PROTOCOL:
                    self.fallback_warning = (
                        f"Companion v{self.companion_version or '?'} dùng giao "
                        "thức cũ hơn app — không có ACK. Cài lại Companion.")
                    self._note_error(ErrorCode.COMPANION_VERSION_MISMATCH)
                return True
        self._remove_forward()
        if self._try_emu():
            self._mode = "emu"
            self._status = "Đã kết nối giả lập Android qua console (geo fix)."
            return True

        # `cmd location` is the last resort: its fixes go through a test
        # provider, so Android flags them as mock and some apps refuse them.
        # Policy decides who is allowed to land there automatically.
        if self.fallback_policy == "strict":
            self._mode = None
            self._status = (
                "Companion và console giả lập đều không dùng được. Chính sách "
                "'strict' chặn tự chuyển sang cmd location (vị trí sẽ mang cờ "
                "mock) — chọn backend khác hoặc đổi chính sách trong Cài đặt.")
            self._note_error(
                ErrorCode.FALLBACK_BLOCKED,
                "strict policy blocked auto-fallback to cmd location")
            return False

        if self._try_cmd():
            self._mode = "cmd"
            self._status = "Đã kết nối Android qua cmd location (không cần APK)."
            if self.fallback_policy == "warn":
                self.fallback_warning = (
                    "Backend hiện tại là cmd location — Android có thể đánh dấu "
                    "vị trí là Mock Location, một số ứng dụng sẽ từ chối. "
                    "Bấm 'Cài Companion' bên trên để chuyển sang đường bơm tốt hơn.")
            return True
        self._status = (
            "Không kết nối được Android. "
            "Cài companion APK rồi chọn mock location app, "
            "hoặc dùng Android 10+ (giả lập/máy) có USB debugging.")
        self._mode = None
        self._note_error(ErrorCode.DEVICE_DISCONNECTED,
                         "all three android backends failed")
        return False

    COMPANION_PKG = "co.bumpspoof.companion"

    #: Kết quả của lần tự cài Companion gần nhất (chuỗi tiếng Việt cho UI/log).
    auto_install_note: str = ""
    #: Ghi chú từ lượt tự thiết lập gần nhất trong connect() (ROM chặn appops…).
    setup_notes: List[str] = []

    def _companion_installed(self) -> bool:
        """
        Is the companion APK actually on the device?

        This has to be asked outright. `adb forward` opens the local port
        whether or not anything is listening on the phone, so connecting to it
        always succeeds — which made the app report "connected to companion
        APK" on an emulator that had never seen the APK, then fail every send
        with no explanation and never fall through to the cmd-location path
        that would have worked.
        """
        try:
            r = self._run("shell", "pm", "list", "packages", self.COMPANION_PKG,
                          timeout=5)
        except Exception:
            return False
        return self.COMPANION_PKG in (r.stdout or "")

    def _auto_install_companion(self) -> bool:
        """
        Install the bundled Companion APK automatically when it is missing.

        Called from connect() right before the companion attempt, so a fresh
        device becomes usable without a manual install step. Best-effort by
        design: no bundled APK in this build, adb refusing, or a failed verify
        all just log a note (surfaced through `auto_install_note` / status)
        while connect() carries on to the next backend.
        """
        from ..resources import find_companion_apk

        apk = find_companion_apk()
        if apk is None:
            self.auto_install_note = (
                "Build này chưa kèm APK Companion — hãy tải/cài bản mới từ "
                "trang dự án.")
            return False
        try:
            r = self._run("install", "-r", apk, timeout=120)
        except Exception as exc:
            self.auto_install_note = (
                f"Tự cài Companion thất bại ({type(exc).__name__}).")
            return False
        if r.returncode != 0 or not self._companion_installed():
            tail = ((r.stderr or r.stdout or "").strip().splitlines() or [""])[-1]
            self.auto_install_note = (
                f"Tự cài Companion thất bại: {tail[:160] or 'lỗi adb'}.")
            return False
        self.auto_install_note = (
            "Đã TỰ CÀI Companion APK — giờ hãy vào Developer Options › "
            "'Select mock location app' và chọn BumpSpoof Companion.")
        return True

    def read_companion_version(self) -> str:
        """versionName của Companion đang cài trên máy, '' khi không đọc được."""
        try:
            r = self._run("shell", "dumpsys", "package", self.COMPANION_PKG,
                          timeout=6)
        except Exception:
            return ""
        for line in (r.stdout or "").splitlines():
            line = line.strip()
            if line.startswith("versionName="):
                return line.split("=", 1)[1].strip()
        return ""

    def open_maps(self, lat: float, lon: float) -> bool:
        """
        Open a maps app on the phone at (lat, lon) so the user can eyeball it.

        Uses Android's standard `geo:` VIEW intent — whatever map app the user
        has answers it. Returns False when no activity handles it (a device
        with no maps app at all), so the caller can show manual instructions
        instead of claiming something happened.
        """
        try:
            r = self._run(
                "shell", "am", "start", "-a", "android.intent.action.VIEW",
                "-d", f"geo:{lat:.6f},{lon:.6f}?q={lat:.6f},{lon:.6f}",
                timeout=8,
            )
        except Exception:
            log.debug("open_maps thất bại", exc_info=True)
            return False
        blob = ((r.stdout or "") + (r.stderr or "")).lower()
        return r.returncode == 0 and "no activity found" not in blob

    def open_developer_options(self) -> bool:
        """
        Mở màn Developer Options trên máy qua intent chuẩn của Android.

        Đây là cách chính thống (không đụng vào bảo mật hệ thống); một số ROM
        chặn intent này nên caller phải có hướng dẫn thủ công thay thế.
        """
        try:
            r = self._run(
                "shell", "am", "start", "-a",
                "android.settings.APPLICATION_DEVELOPMENT_SETTINGS",
                timeout=6,
            )
        except Exception:
            return False
        return r.returncode == 0

    # ── one-click setup ─────────────────────────────────────────────────────

    def ensure_ready(self, timeout_s: float = 8.0) -> dict:
        """
        Chuẩn bị thiết bị Android SẴN SÀNG để bơm vị trí — không cần người
        dùng làm gì tay. Trình tự (mọi lệnh đều argv, có timeout):

          1. Chưa có Companion  -> tự cài APK đi kèm (`adb install -r`).
          2. `pm grant` quyền vị trí runtime (Android 14+ đòi cho FGS location).
          3. `appops set ... mock_location allow` — thay bước "Select mock
             location app" trên phần lớn ROM (không phải tất cả; thất bại thì
             ghi note hướng dẫn thay vì im lặng).
          4. `am start` mở Companion -> service foreground tự chạy.
          5. Poll `adb forward` + socket tới khi Companion nghe được cổng.

        Trả {ok, notes} — `ok` nghĩa là cổng companion đã nghe được; `notes`
        là các câu tiếng Việt cho UI khi có bước nào phải làm tay.
        """
        notes: List[str] = []
        if not self._companion_installed() and not self._auto_install_companion():
            notes.append(self.auto_install_note)

        for perm in ("android.permission.ACCESS_FINE_LOCATION",
                     "android.permission.ACCESS_COARSE_LOCATION"):
            try:
                self._run("shell", "pm", "grant", self.COMPANION_PKG, perm,
                          timeout=5)
            except Exception:
                pass
        try:
            r = self._run("shell", "appops", "set", self.COMPANION_PKG,
                          "android:mock_location", "allow", timeout=5)
            if r.returncode != 0:
                notes.append(
                    "ROM không cho cấp quyền mock qua adb — vào Developer "
                    "Options › 'Select mock location app' rồi chọn "
                    "BumpSpoof Companion.")
        except Exception:
            notes.append(
                "ROM không cho cấp quyền mock qua adb — vào Developer Options "
                "› 'Select mock location app' rồi chọn BumpSpoof Companion.")
        try:
            self._run("shell", "am", "start", "-n",
                      f"{self.COMPANION_PKG}/.MainActivity", timeout=6)
        except Exception:
            notes.append("Không mở được app Companion qua adb — mở tay trên máy.")

        deadline = time.monotonic() + max(1.0, timeout_s)
        while time.monotonic() < deadline:
            if self._forward() and self._open_socket():
                self._close_socket()   # connect() sẽ tự mở lại sau handshake
                return {"ok": True, "notes": notes}
            time.sleep(0.5)
        notes.append(
            "Companion chưa nghe được cổng 12345 — nhìn màn hình máy xem có "
            "hộp thoại quyền nào đang chờ bấm Allow không.")
        return {"ok": False, "notes": notes}

    def _try_companion(self) -> bool:
        if not self._companion_installed():
            return False
        if not self._forward():
            self._note_error(ErrorCode.ADB_UNAVAILABLE,
                             "adb forward failed")
            return False
        for attempt in (1, 2):
            if not self._open_socket():
                self._note_error(ErrorCode.COMPANION_DISCONNECTED,
                                 "forward open but socket connect failed "
                                 "(companion service not running?)")
                return False
            # A forwarded socket with nothing behind it reports readable-at-EOF
            # straight away; a live companion just stays quiet (it never
            # replies). EOF ngay lần ĐẦU cũng là dấu hiệu service vừa start
            # chưa kịp accept — thử đúng một nhịp nữa trước khi kết luận.
            quiet = False
            try:
                self._sock.settimeout(0.4)
                quiet = self._sock.recv(1) == b""
            except socket.timeout:
                quiet = False           # im lặng = companion sống
            except Exception:
                self._close_socket()
                return False
            finally:
                if self._sock is not None:
                    try:
                        self._sock.settimeout(None)
                    except Exception:
                        pass
            if not quiet:
                return self._companion_handshake()
            self._close_socket()
            if attempt == 1:
                time.sleep(0.6)
        self._note_error(ErrorCode.COMPANION_DISCONNECTED,
                         "EOF ngay khi nối — forward mở nhưng không ai nghe "
                         "ở cổng 12345 trên máy")
        return False

    # ── companion protocol v2 ───────────────────────────────────────────────

    def _companion_handshake(self) -> bool:
        """
        Say hello and find out who is listening.

        Outcomes, all of which must leave the link usable or honestly closed:
          * v2+ companion replies `hello_ack` -> reader thread starts, acks flow.
          * legacy v1 companion says nothing  -> timeout; keep the socket,
            fire-and-forget exactly like the old build. NOT treated as healthy
            silence to hide behind: protocol stays 0 so status/Doctor report it.
          * anything else (garbage, EOF)      -> not a companion we speak for;
            close and let connect() try the next backend.
        """
        hello = json.dumps({
            "type": "hello",
            "protocol": COMPANION_PROTOCOL,
            "client_version": _client_version(),
        }) + "\n"
        try:
            self._sock.sendall(hello.encode())
            self._sock.settimeout(1.5)
            buf = b""
            while b"\n" not in buf and len(buf) < _COMPANION_MAX_LINE:
                chunk = self._sock.recv(4096)
                if not chunk:
                    # Clean EOF right after hello: a live companion never
                    # closes on us, so this link is not trustworthy either.
                    self._close_socket()
                    return False
                buf += chunk
        except (socket.timeout, TimeoutError):
            buf = b""       # silence = a legacy v1 companion doing its thing
        except Exception:
            # A v1 companion that died between the silence probe and now, or a
            # flaky forward — either way this socket is not trustworthy.
            self._close_socket()
            return False
        finally:
            try:
                self._sock.settimeout(None)
            except Exception:
                pass

        line = buf.split(b"\n", 1)[0].strip()
        if not line:
            # Silence after hello = legacy v1 companion. Still usable.
            self.companion_protocol = 0
            self.companion_version = ""
            self.companion_providers = []
            return True

        try:
            reply = json.loads(line.decode("utf-8"))
            if reply.get("type") != "hello_ack":
                raise ValueError(f"unexpected type {reply.get('type')!r}")
            protocol = int(reply.get("protocol") or 0)
            version = str(reply.get("companion_version") or "")
            # Only names we recognise, so a rogue peer cannot push arbitrary
            # strings into the UI or the debug bundle.
            raw_providers = reply.get("providers")
            providers = ([str(x) for x in raw_providers[:8]
                          if str(x) in _PROVIDERS]
                         if isinstance(raw_providers, list) else [])
        except Exception:
            # Bytes but not our protocol: some other service owns this port.
            self._close_socket()
            return False
        if protocol < 1:
            self._close_socket()
            return False
        self.companion_protocol = min(protocol, COMPANION_PROTOCOL)
        self.companion_version = version[:32]     # bounded, sanitized
        self.companion_providers = providers
        if protocol >= COMPANION_PROTOCOL:
            self.supports_ack = True
            self._start_reader()
        else:
            self.supports_ack = False
        return True

    def _start_reader(self) -> None:
        self._stop_reader()
        thread = threading.Thread(target=self._reader_loop,
                                  name="bumpspoof-companion-reader",
                                  daemon=True)
        self._reader = thread
        thread.start()

    def _stop_reader(self) -> None:
        self._reader = None
        # Closing the socket unblocks recv(); no separate signal needed.

    def _reader_loop(self) -> None:
        """
        Drain ack/error frames off the companion link until it dies.

        Runs on its own daemon thread; every failure path just ends the loop —
        a malformed frame from the phone must never take the transport down.
        """
        sock = self._sock
        if sock is None:
            return
        try:
            sock.settimeout(1.0)      # lets the loop notice a closed socket
        except Exception:
            return
        buf = b""
        try:
            while self._reader is not None and self._sock is sock:
                try:
                    chunk = sock.recv(4096)
                except socket.timeout:
                    continue
                except OSError:
                    break
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    self._handle_frame(line[:_COMPANION_MAX_LINE])
                if len(buf) > _COMPANION_MAX_LINE:
                    buf = b""         # oversized junk frame — drop, keep going
        except Exception:
            pass                      # reader must never crash the process
        finally:
            with self._ack_lock:
                pass                  # acked state survives reconnects by design

    def _handle_frame(self, raw: bytes) -> None:
        """One inbound JSON line. Malformed input is counted, never raised."""
        if not raw.strip():
            return
        try:
            msg = json.loads(raw.decode("utf-8"))
            kind = msg.get("type")
            if kind == "ack":
                fix_id = int(msg.get("fix_id"))
                with self._ack_lock:
                    self._acked_ids.add(fix_id)
            elif kind == "error":
                fix_id = int(msg.get("fix_id"))
                code = str(msg.get("code") or "UNKNOWN")[:64]
                with self._ack_lock:
                    self._ack_errors[fix_id] = code
            # Unknown types are ignored: newer companions may speak a superset.
        except Exception:
            return

    def _wait_for_ack(self, fix_id: int) -> Optional[bool]:
        """
        True/False once the companion confirmed/rejected `fix_id`, None on
        timeout (the fix is then best-effort, which telemetry states plainly).
        """
        deadline = time.monotonic() + COMPANION_ACK_WAIT_S
        while time.monotonic() < deadline:
            with self._ack_lock:
                if fix_id in self._acked_ids:
                    return True
                err = self._ack_errors.pop(fix_id, None)
            if err is not None:
                self._note_error(ErrorCode.LOCATION_REJECTED,
                                 f"companion error {err} on fix {fix_id}")
                return False
            time.sleep(0.02)
        return None

    def _try_emu(self) -> bool:
        """
        Set the location through the emulator's own console channel.

        This is the emulator equivalent of a GPS chip: `geo fix` hands the
        coordinate to the virtual hardware, so the guest Android sees a normal
        reading rather than a test provider. It is the documented way to give
        an emulator a position, and the reason it is tried before the
        test-provider route on anything QEMU-based.

        Works on: stock AOSP AVD, LDPlayer, MuMu, BlueStacks, and any
        QEMU-based emulator with a serial of the form emulator-NNNN. Physical
        devices have no console and fall through to `cmd location`.

        Detection strategy:
          1. Ask emu help — AOSP AVD lists "geo" in the output.
          2. Newer AVDs gate the console behind an auth token, so `adb emu`
             answers "Authentication required" and step 1 proves nothing. When
             we see that, talk to the console port DIRECTLY (127.0.0.1:NNNN),
             send `auth <token>` from ~/.emulator_console_auth_token, and ask
             help there. Same channel the adb shortcut wraps, one layer down.
          3. LDPlayer supports geo fix but omits it from emu help output.
             Fall through to a direct probe: send a recognisable fix and
             confirm it lands in dumpsys location. Only claim emu mode when
             the fix actually reaches the location service.
        """
        # Step 1: standard help advertisement (AOSP AVD)
        blob = ""
        try:
            r = subprocess.run(
                self._adb("emu", "help"),
                capture_output=True, timeout=3, text=True,
            )
            blob = (r.stdout or "") + (r.stderr or "")
            if r.returncode == 0 and "geo" in blob.lower():
                return True
        except Exception:
            pass

        # Step 2: auth-gated console (new AVDs). `adb emu` cannot authenticate
        # by itself; the console protocol wants `auth <token>` first. Only
        # entered when adb explicitly said so, so an unrelated listener on the
        # console port can never flip this transport into emu mode.
        if "authentic" in blob.lower():
            port = _console_port_for(self.device_serial)
            if port is not None:
                try:
                    help_out = self._console_request(port, ["help"])
                    if "geo" in help_out.lower():
                        return True
                    # Console reachable but geo hidden (LDPlayer-style behind
                    # auth): run the same distinctive probe through it.
                    probe_out = self._console_request(
                        port, ["geo fix 102.345678 8.654321 10.0"])
                    if "OK" in probe_out:
                        time.sleep(0.5)
                        out = self._run("shell", "dumpsys", "location",
                                        timeout=6).stdout or ""
                        return "8.654321" in out
                except Exception:
                    pass          # no token / refused → try the adb probe next

        # Step 3: LDPlayer / MuMu probe — geo fix works but isn't advertised.
        # Use a coordinate in the Gulf of Thailand (same area as _oneshot_delivers)
        # so it won't collide with a previous Vietnam-area spoof still in dumpsys.
        # 8.654321, 102.345678 → dumpsys shows "8.654321" — distinctive enough.
        try:
            probe = subprocess.run(
                self._adb("emu", "geo", "fix",
                          "102.345678", "8.654321", "10.0"),
                capture_output=True, timeout=3, text=True,
            )
            if probe.returncode != 0:
                return False
        except Exception:
            return False

        time.sleep(0.5)
        try:
            out = self._run("shell", "dumpsys", "location", timeout=6).stdout or ""
        except Exception:
            return False   # can't confirm — don't claim emu mode
        return "8.654321" in out

    @staticmethod
    def _read_console_block(reader) -> List[str]:
        """Read one console response block, up to its terminating OK/KO line."""
        lines: List[str] = []
        for _ in range(64):
            line = reader.readline()
            if not line:
                break
            text = line.strip()
            if text:
                lines.append(text)
            if text == "OK" or text.startswith("KO:") or text.startswith("OK:"):
                break
        return lines

    def _console_request(self, port: int, commands: List[str],
                         timeout: float = 2.5) -> str:
        """
        Speak the emulator console protocol directly over 127.0.0.1:port.

        `adb emu` is just a thin passthrough to this socket, but it cannot
        authenticate — newer emulators require `auth <token>` as the first
        command, using the token from ~/.emulator_console_auth_token. Loopback
        only, short timeout, argv-free: nothing here touches a shell.
        """
        token = _console_token()
        chunks: List[str] = []
        sock = socket.create_connection(("127.0.0.1", port), timeout=timeout)
        try:
            sock.settimeout(timeout)
            reader = sock.makefile("r", encoding="utf-8", errors="replace")
            writer = sock.makefile("w", encoding="utf-8", errors="replace")
            banner = self._read_console_block(reader)
            chunks.extend(banner)
            if any("authentication required" in ln.lower() for ln in banner):
                if not token:
                    raise PermissionError(
                        "console yêu cầu auth token nhưng không thấy "
                        "~/.emulator_console_auth_token")
                writer.write(f"auth {token}\n")
                writer.flush()
                reply = self._read_console_block(reader)
                chunks.extend(reply)
                if not any(ln == "OK" for ln in reply):
                    raise PermissionError("auth token bị console từ chối")
            for cmd in commands:
                writer.write(cmd + "\n")
                writer.flush()
                chunks.extend(self._read_console_block(reader))
        finally:
            try:
                sock.close()
            except Exception:
                pass
        return "\n".join(chunks)

    def _try_cmd(self) -> bool:
        try:
            help_r = self._run("shell", "cmd", "location", "-h", timeout=5)
        except (subprocess.TimeoutExpired, FileNotFoundError):
            return False
        except Exception:
            return False
        blob = (help_r.stdout or "") + (help_r.stderr or "")
        if "set-test-provider-location" not in blob:
            return False

        try:
            self._run(
                "shell", "appops", "set", "2000",
                "android:mock_location", "allow", timeout=5,
            )
            self._run(
                "shell", "appops", "set", "com.android.shell",
                "android:mock_location", "allow", timeout=5,
            )
        except Exception:
            pass

        providers: List[str] = []
        for name in _PROVIDERS:
            try:
                self._run(
                    "shell", "cmd", "location", "providers",
                    "add-test-provider", name,
                    "--supportsAltitude", "--supportsSpeed", "--supportsBearing",
                    timeout=5,
                )
                r = self._run(
                    "shell", "cmd", "location", "providers",
                    "set-test-provider-enabled", name, "true", timeout=5,
                )
            except Exception:
                continue
            if r.returncode == 0:
                providers.append(name)
        if not providers:
            return False
        self._providers = providers
        self._enable_location()

        # Confirm the mock actually reaches the location service (reliable
        # one-shot path). If it demonstrably does not, the device is missing the
        # mock-location permission — say so plainly instead of running a trip
        # that silently sets nothing ("đã kết nối nhưng không có vị trí").
        if not self._oneshot_delivers():
            for name in providers:
                try:
                    self._run("shell", "cmd", "location", "providers",
                              "remove-test-provider", name, timeout=3)
                except Exception:
                    pass
            self._providers = []
            self._status = (
                "Đã thêm test provider nhưng vị trí giả KHÔNG vào được máy.\n"
                "Vào Cài đặt › Tùy chọn nhà phát triển › 'Chọn ứng dụng vị trí giả' "
                "rồi chọn một app (hoặc cài companion APK). Không cần root.")
            return False

        # The persistent shell is only an optimisation. On some emulators it
        # accepts stdin writes but never executes them, so location would
        # silently never update. Keep it ONLY if a probe pushed through it
        # actually lands; otherwise fall to the (already-proven) one-shot path.
        if self._open_shell() and not self._shell_delivers():
            self._close_shell()
        return True

    def _oneshot_delivers(self) -> bool:
        """Prime a distinctive probe via the one-shot path and confirm it
        reaches the location service. Returns True when confirmed OR when it
        cannot be judged — never a false alarm that blocks a working device."""
        self._send_cmd_oneshot(8.888888, 100.111111, 5.0)
        time.sleep(0.4)
        try:
            out = self._run("shell", "dumpsys", "location", timeout=6).stdout or ""
        except Exception:
            return True
        if "provider" not in out:      # dumpsys unreadable/empty — can't judge
            return True
        return "8.888888" in out

    def _enable_location(self) -> None:
        """Best-effort: make sure location services are on (apps get nothing
        from a mock provider while the master switch is off)."""
        for args in (
            ("shell", "settings", "put", "secure", "location_mode", "3"),
            ("shell", "cmd", "location", "set-location-enabled", "true"),
        ):
            try:
                self._run(*args, timeout=4)
            except Exception:
                pass

    def _shell_delivers(self) -> bool:
        """Push a distinctive probe through the persistent shell and confirm it
        reaches the location service (via dumpsys). Proves the shell RUNS what
        we pipe to it, not just accepts the bytes.

        The probe uses exactly 6 decimals because dumpsys prints locations at 6
        dp — a longer probe would be rounded on display and never match."""
        probe = "7.654321"  # a latitude nothing else here would report
        if not self._write_shell(self._location_cmds(7.654321, 100.123456, 5.0)):
            return False
        time.sleep(0.5)
        try:
            r = self._run("shell", "dumpsys", "location", timeout=6)
        except Exception:
            return False
        return probe in (r.stdout or "")

    def disconnect(self, clear_location: bool = True) -> None:
        del clear_location  # Android teardown has no separate clear operation.
        self._close_socket()
        self._close_shell()
        self.companion_protocol = 0
        self.companion_version = ""
        self.supports_ack = False
        if self._mode == "cmd":
            for name in list(self._providers):
                try:
                    self._run(
                        "shell", "cmd", "location", "providers",
                        "remove-test-provider", name, timeout=3,
                    )
                except Exception:
                    pass
        self._providers = []
        self._mode = None
        self._remove_forward()

    # ── injection ──────────────────────────────────────────────────────────

    def send_location(
        self, lat, lon, alt=12.0, accuracy=8.0, bearing=0.0, speed=0.0
    ) -> bool:
        if self._sock is not None or self._mode == "companion":
            return self._send_companion(lat, lon, alt, accuracy, bearing, speed)
        if self._mode == "emu":
            return self._send_emu(lat, lon, alt, speed)
        if self._mode == "cmd":
            return self._send_cmd(lat, lon, accuracy)
        return False

    def _send_companion(self, lat, lon, alt, accuracy, bearing, speed) -> bool:
        if not self._sock and not self._open_socket():
            self._note_error(ErrorCode.COMPANION_DISCONNECTED,
                             "no socket and reconnect failed")
            return False
        self._fix_seq += 1
        fix_id = self._fix_seq
        payload = json.dumps({
            "type": "set_location",
            "fix_id": fix_id,
            "lat": lat, "lon": lon, "alt": alt,
            "accuracy": accuracy, "bearing": bearing, "speed": speed,
        }) + "\n"
        try:
            self._sock.sendall(payload.encode())
        except Exception:
            self._close_socket()
            self._note_error(ErrorCode.COMPANION_DISCONNECTED,
                             "send failed; socket closed")
            return False
        # Bytes on the wire != applied on the phone. When the link speaks v2+
        # we wait briefly for the ack/error frame; otherwise the fix is
        # explicitly best-effort and telemetry labels it that way.
        if self.supports_ack:
            outcome = self._wait_for_ack(fix_id)
            self.last_send_accepted = outcome      # True/False/None(timeout)
            if outcome is False:
                return False
        else:
            self.last_send_accepted = None
        return True

    def _send_emu(self, lat, lon, alt, speed) -> bool:
        # Emulator console convention: longitude first, then latitude.
        # Uses self._adb() so device_serial is respected — critical when
        # multiple emulators are running (LDPlayer multi-instance, etc.).
        args = ["emu", "geo", "fix",
                f"{float(lon):.7f}", f"{float(lat):.7f}", f"{float(alt):.1f}"]
        if speed:
            args += ["0", f"{float(speed):.2f}"]
        try:
            r = subprocess.run(
                self._adb(*args), capture_output=True, timeout=3, text=True,
            )
            blob = (r.stdout or "") + (r.stderr or "")
            if r.returncode == 0 and "authentic" not in blob.lower():
                return True
        except Exception:
            pass
        # Auth-gated console: `adb emu` cannot authenticate, so send the fix
        # through the console port directly (same protocol, one layer down).
        port = _console_port_for(self.device_serial)
        if port is None:
            return False
        try:
            cmd = f"geo fix {float(lon):.7f} {float(lat):.7f} {float(alt):.1f}"
            reply = self._console_request(port, [cmd])
            return "OK" in reply and "KO:" not in reply
        except Exception:
            return False

    def _location_cmds(self, lat, lon, accuracy) -> List[str]:
        loc = f"{float(lat):.7f},{float(lon):.7f}"
        acc = f"{float(accuracy):.1f}"
        return [
            f"cmd location providers set-test-provider-location {name} "
            f"--location {loc} --accuracy {acc}"
            for name in self._providers
        ]

    def _send_cmd(self, lat, lon, accuracy) -> bool:
        # A verified persistent shell is fastest; when it is absent or dies,
        # fall back to a single combined one-shot adb call (reliable everywhere).
        if self._shell is not None and self._write_shell(
            self._location_cmds(lat, lon, accuracy)
        ):
            return True
        return self._send_cmd_oneshot(lat, lon, accuracy)

    def _send_cmd_oneshot(self, lat, lon, accuracy) -> bool:
        """Set the location on every provider in ONE adb invocation (so 8 fixes
        a second is 8 processes, not 24). Reliable where the piped shell is not."""
        combined = " ; ".join(self._location_cmds(lat, lon, accuracy))
        try:
            r = self._run("shell", combined, timeout=6)
            return r.returncode == 0
        except Exception:
            return False

    def _write_shell(self, lines: List[str]) -> bool:
        if not self._shell or self._shell.poll() is not None or not self._shell.stdin:
            return False
        try:
            self._shell.stdin.write(("\n".join(lines) + "\n").encode())
            self._shell.stdin.flush()
            return True
        except Exception:
            self._close_shell()
            return False
