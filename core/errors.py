"""
errors.py — the exception hierarchy the whole app throws and catches.

Two audiences, one object. Every error carries a `user_message` written for
somebody who has never read this source, and keeps the technical detail in
`str(exc)` for the log. The UI shows the first and logs the second, which is
why it can stop pasting tracebacks into dialog boxes.

Catch `BumpSpoofError` to mean "something we anticipated went wrong"; anything
else escaping is a bug and should be logged with its traceback.
"""

from __future__ import annotations


class BumpSpoofError(Exception):
    """Base class for every error this application raises deliberately."""

    #: Shown to the user verbatim. Subclasses override with something concrete.
    default_message = "Đã xảy ra lỗi không mong muốn."

    def __init__(self, detail: str = "", user_message: str = "") -> None:
        super().__init__(detail or user_message or self.default_message)
        self.detail = detail
        self._user_message = user_message

    @property
    def user_message(self) -> str:
        """A sentence safe to put in a dialog box — never a traceback."""
        return self._user_message or self.default_message


# ── transport ────────────────────────────────────────────────────────────────


class TransportError(BumpSpoofError):
    default_message = "Không giao tiếp được với thiết bị."


class DeviceNotFoundError(TransportError):
    default_message = (
        "Không tìm thấy thiết bị.\n\n"
        "Hãy kiểm tra:\n"
        "• Máy đã cắm cáp (hoặc cùng mạng WiFi)\n"
        "• Màn hình đang mở khoá"
    )


class DeviceLockedError(TransportError):
    default_message = (
        "Thiết bị đang khoá màn hình.\n\nMở khoá rồi thử lại."
    )


class DeviceNotTrustedError(TransportError):
    default_message = (
        "Thiết bị chưa tin cậy máy tính này.\n\n"
        "Mở khoá máy, bấm 'Tin cậy' khi hộp thoại hiện ra, rồi thử lại."
    )


class DeveloperModeRequiredError(TransportError):
    default_message = (
        "iPhone chưa bật Developer Mode.\n\n"
        "Cài đặt › Quyền riêng tư & Bảo mật › Chế độ nhà phát triển → Bật, "
        "rồi khởi động lại máy."
    )


class DeveloperImageMissingError(TransportError):
    default_message = (
        "iPhone chưa mount Developer Disk Image (DDI).\n\n"
        "Mount bằng Xcode / 3uTools, hoặc chạy:\n"
        "  pymobiledevice3 mounter auto-mount"
    )


class UnsupportedDeviceError(TransportError):
    default_message = "Phiên bản hệ điều hành này chưa được hỗ trợ."


class TransportConnectionError(TransportError):
    default_message = (
        "Mất kết nối tới thiết bị.\n\n"
        "Thường là do rút cáp, khoá màn hình, hoặc WiFi chập chờn."
    )


class TransportUnavailableError(TransportError):
    default_message = (
        "Thiếu thư viện cần thiết cho thiết bị này.\n\n"
        "Chạy: pip install -U pymobiledevice3"
    )


# ── routing / network ────────────────────────────────────────────────────────


class NetworkError(BumpSpoofError):
    default_message = (
        "Không kết nối được tới máy chủ.\n\nKiểm tra mạng rồi thử lại."
    )


class RouteError(BumpSpoofError):
    default_message = "Không dựng được tuyến đường."


class RouteServiceError(RouteError, NetworkError):
    default_message = (
        "Máy chủ tìm đường không trả lời.\n\n"
        "Có thể bỏ chọn 'Bám đường thật' để đi theo đường thẳng."
    )


# ── files / configuration ────────────────────────────────────────────────────


class FileImportError(BumpSpoofError):
    default_message = "Không đọc được file tuyến."


class ConfigurationError(BumpSpoofError):
    default_message = "Cấu hình không hợp lệ."


class ValidationError(BumpSpoofError):
    default_message = "Dữ liệu không hợp lệ."


# ── engine ───────────────────────────────────────────────────────────────────


class EngineError(BumpSpoofError):
    default_message = "Lỗi bộ điều khiển chuyển động."


class InvalidStateError(EngineError):
    """A transition that the state machine forbids was requested."""

    default_message = "Thao tác không hợp lệ ở trạng thái hiện tại."


def user_message_for(exc: BaseException) -> str:
    """
    Best-effort friendly text for any exception.

    Domain errors know their own wording. Anything else is a bug, so give the
    generic apology and let the caller log the traceback — a user should never
    be shown `ConnectionResetError(10054, ...)`.
    """
    if isinstance(exc, BumpSpoofError):
        return exc.user_message
    return (
        "Đã xảy ra lỗi không mong muốn.\n\n"
        "Chi tiết kỹ thuật đã được ghi vào log "
        "(bấm '📁 Mở log' để xem hoặc gửi kèm khi báo lỗi)."
    )
