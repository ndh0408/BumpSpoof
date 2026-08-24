"""
base.py — transport interface.

A transport knows how to deliver a single GPS fix to one device and how to
open/close that channel. The playback engine only talks to this interface.
"""

from abc import ABC, abstractmethod
from typing import Optional


class BaseTransport(ABC):
    name = "base"

    #: True when the protocol confirms the device actually APPLIED each fix
    #: (companion protocol >= 2 acks). False means send_location's True only
    #: proves the bytes left this machine — telemetry must label those fixes
    #: "best_effort", never pretend they were device-acknowledged.
    supports_ack = False

    def __init__(self) -> None:
        #: Outcome of the most recent push, when the link can tell:
        #: True = applied, False = rejected/dropped, None = unknown/best-effort.
        self.last_send_accepted: Optional[bool] = None

    @abstractmethod
    def connect(self) -> bool:
        """Open the channel. Return True on success."""

    @abstractmethod
    def disconnect(self, clear_location: bool = True) -> None:
        """Close the channel; optionally restore the device's real GPS."""

    @abstractmethod
    def send_location(
        self,
        lat: float,
        lon: float,
        alt: float = 12.0,
        accuracy: float = 8.0,
        bearing: float = 0.0,
        speed: float = 0.0,
    ) -> bool:
        """Push one fix. Return True on success, False if the link dropped."""

    def status(self) -> str:
        """Human-readable connection status / last error."""
        return ""

    def backend_status(self) -> dict:
        """
        Structured status snapshot (`core.transport.status.TransportStatus`).

        Subclasses with a real notion of "which backend am I using" override
        this; the base version is honest about knowing nothing. Returns the
        plain dict shape so callers never import private fields.
        """
        from .status import TransportStatus

        return TransportStatus(
            connected=False,
            healthy=False,
            last_error_message=self.status(),
        ).to_dict()
