"""
status.py — structured transport status, shared by UI, Doctor and logs.

Before v2.1 the only way to know which Android backend was live was to read
the private `_mode` attribute or parse the human-readable `status()` string.
That made three consumers (device screen, doctor, debug bundle) each
re-implement their own fragile version of the same question.

One dataclass answers all of them. The rule that matters most:

**Mock status is reported honestly, never optimistically.** A fix delivered
through an Android *test provider* (companion APK or `cmd location`) carries
Android's mock flag — that is what the API is for. The emulator console's
`geo fix` injects at the virtual-hardware layer, below Android, so the guest
OS sees a normal GPS reading. iOS has no public mock flag at all. Nothing in
this module claims a backend hides anything from third-party apps: reporting
what the OS does with a fix is diagnostics, not evasion.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class BackendId(Enum):
    """Which delivery path a transport actually chose."""

    COMPANION = "companion"          # companion APK over adb-forwarded TCP
    EMULATOR = "emu"                 # emulator console (`adb emu geo fix`)
    CMD = "cmd"                      # `adb shell cmd location` test providers
    IOS_DVT = "ios_dvt"              # pymobiledevice3 DVT location simulation
    IOS_DTSIMULATE = "ios_dtsimulate"  # legacy DtSimulate fallback


class MockState(Enum):
    """
    How the platform labels fixes from this backend.

    TRUE / FALSE are facts about what the OS does with the fix, not promises
    about what a third-party app will accept. UNKNOWN means exactly that —
    e.g. a companion handshake never confirmed which path delivered the fix.
    """

    TRUE = "true"
    FALSE = "false"
    UNKNOWN = "unknown"
    NOT_APPLICABLE = "not_applicable"


#: Vietnamese explanation per mock state. Honest wording on purpose: the
#: companion note does NOT say "isMock=false" and never will — test-provider
#: fixes are typically flagged as mock by Android, and some apps reject those.
MOCK_NOTE_VI = {
    MockState.TRUE:
        "Vị trí do test provider cung cấp — Android có thể đánh dấu là mock. "
        "Một số ứng dụng kiểm tra cờ này và từ chối nhận.",
    MockState.FALSE:
        "Vị trí nạp ở lớp phần cứng giả lập — hệ điều hành thấy như GPS thật.",
    MockState.UNKNOWN:
        "Không xác định được cách hệ thống đánh dấu vị trí từ backend này.",
    MockState.NOT_APPLICABLE:
        "Nền tảng này không có khái niệm cờ mock công khai.",
}


class ErrorCode(Enum):
    """
    Stable machine codes for what last went wrong on a device link.

    The user-facing sentence lives here so every surface (toast, HUD, debug
    bundle) says the same thing; technical detail stays in the sanitized log.
    """

    DEVICE_DISCONNECTED = "DEVICE_DISCONNECTED"
    ADB_UNAVAILABLE = "ADB_UNAVAILABLE"
    COMPANION_DISCONNECTED = "COMPANION_DISCONNECTED"
    COMPANION_VERSION_MISMATCH = "COMPANION_VERSION_MISMATCH"
    FALLBACK_BLOCKED = "FALLBACK_BLOCKED"
    IOS_TUNNEL_DROPPED = "IOS_TUNNEL_DROPPED"
    IOS_DEVICE_LOCKED = "IOS_DEVICE_LOCKED"
    IOS_DDI_NOT_MOUNTED = "IOS_DDI_NOT_MOUNTED"
    TRANSPORT_TIMEOUT = "TRANSPORT_TIMEOUT"
    LOCATION_REJECTED = "LOCATION_REJECTED"
    UNKNOWN = "UNKNOWN"


USER_MESSAGES_VI = {
    ErrorCode.DEVICE_DISCONNECTED:
        "Kết nối với thiết bị đã bị ngắt. BumpSpoof đang thử kết nối lại…",
    ErrorCode.ADB_UNAVAILABLE:
        "Không tìm thấy adb hoặc máy chưa bật USB debugging.",
    ErrorCode.COMPANION_DISCONNECTED:
        "Mất kết nối tới BumpSpoof Companion trên điện thoại.",
    ErrorCode.COMPANION_VERSION_MISMATCH:
        "Phiên bản Companion không tương thích — hãy cài lại Companion mới.",
    ErrorCode.FALLBACK_BLOCKED:
        "Backend dự phòng bị chính sách kết nối chặn — chọn backend thủ công.",
    ErrorCode.IOS_TUNNEL_DROPPED:
        "Tunnel tới iPhone đã đứt. BumpSpoof giữ nguyên tiến độ và thử nối lại…",
    ErrorCode.IOS_DEVICE_LOCKED:
        "iPhone đang khóa màn hình — mở khóa để tiếp tục.",
    ErrorCode.IOS_DDI_NOT_MOUNTED:
        "Developer Disk Image chưa được mount — xem hướng dẫn trong phần Hỗ trợ.",
    ErrorCode.TRANSPORT_TIMEOUT:
        "Thiết bị phản hồi quá lâu.",
    ErrorCode.LOCATION_REJECTED:
        "Thiết bị từ chối vị trí gửi tới.",
    ErrorCode.UNKNOWN:
        "Có lỗi không xác định ở kết nối thiết bị.",
}


@dataclass(frozen=True)
class TransportStatus:
    """
    One snapshot of a device link. Everything the UI/Doctor/log needs.

    All strings reaching `device_label` must already be sanitized by the
    producer (no UDID, no serial beyond what the device screen already shows).
    """

    platform: str = ""                        # "android" | "ios" | ""
    backend_id: Optional[str] = None          # BackendId.value, None when none
    connection_type: str = ""                 # usb | wifi | adb-console | tcp-loopback
    mock_state: MockState = MockState.UNKNOWN
    connected: bool = False
    healthy: bool = False
    supports_ack: bool = False                # protocol confirms applied fixes
    requires_mock_location_app: bool = False  # needs "Select mock location app"
    device_label: str = ""
    last_error_code: str = ""
    last_error_message: str = ""
    detail: dict = field(default_factory=dict)  # backend-specific extras

    def to_dict(self) -> dict:
        return {
            "platform": self.platform,
            "backend_id": self.backend_id,
            "connection_type": self.connection_type,
            "mock_state": self.mock_state.value,
            "mock_note": MOCK_NOTE_VI.get(self.mock_state, ""),
            "connected": self.connected,
            "healthy": self.healthy,
            "supports_ack": self.supports_ack,
            "requires_mock_location_app": self.requires_mock_location_app,
            "device_label": self.device_label,
            "last_error_code": self.last_error_code,
            "last_error_message": self.last_error_message,
            "detail": dict(self.detail),
        }


def user_message_for_code(code) -> str:
    """Vietnamese sentence for an ErrorCode (or its value). Never raises."""
    if isinstance(code, ErrorCode):
        return USER_MESSAGES_VI[code]
    try:
        return USER_MESSAGES_VI[ErrorCode(str(code))]
    except (ValueError, KeyError):
        return USER_MESSAGES_VI[ErrorCode.UNKNOWN]
