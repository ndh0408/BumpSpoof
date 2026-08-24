"""
models.py — the vocabulary the rest of the app speaks.

Coordinates used to be bare `(lat, lon)` tuples passed everywhere, which is
fine right up until somebody writes `(lon, lat)` — the two orders are both
valid Python and the mistake only shows up as a dot in the wrong ocean. The
transports genuinely disagree about order (the Android emulator console wants
lon first, OSRM wants lon first, iOS wants lat first), so the ambiguity is not
hypothetical.

`Coordinate` keeps the tuple interface — it unpacks and indexes exactly like
`(lat, lon)`, so existing code and saved files keep working — while adding a
name to each half and refusing impossible values at construction time.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from typing import Iterator, Optional, Tuple

from .errors import ValidationError

CoordTuple = Tuple[float, float]


def _finite(value: object, field: str) -> float:
    """Reject NaN/Infinity early — they poison every later computation."""
    try:
        out = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise ValidationError(
            f"{field} không phải số: {value!r}",
            user_message=f"Giá trị {field} không hợp lệ.",
        ) from exc
    if not math.isfinite(out):
        raise ValidationError(
            f"{field} không hữu hạn: {out!r}",
            user_message=f"Giá trị {field} không hợp lệ (NaN/vô cực).",
        )
    return out


@dataclass(frozen=True)
class Coordinate:
    """
    One WGS-84 position. Immutable, validated, and tuple-compatible.

    Iterating or indexing yields (lat, lon) in that order, so anything that
    used to accept a plain tuple keeps working unchanged.
    """

    lat: float
    lon: float
    alt: Optional[float] = None

    def __post_init__(self) -> None:
        lat = _finite(self.lat, "vĩ độ")
        lon = _finite(self.lon, "kinh độ")
        if not -90.0 <= lat <= 90.0:
            raise ValidationError(
                f"vĩ độ ngoài khoảng [-90, 90]: {lat}",
                user_message=f"Vĩ độ {lat} không hợp lệ (phải trong khoảng -90…90).",
            )
        if not -180.0 <= lon <= 180.0:
            raise ValidationError(
                f"kinh độ ngoài khoảng [-180, 180]: {lon}",
                user_message=f"Kinh độ {lon} không hợp lệ (phải trong khoảng -180…180).",
            )
        alt = None if self.alt is None else _finite(self.alt, "độ cao")
        # frozen dataclass: write the normalised values through object.__setattr__
        object.__setattr__(self, "lat", lat)
        object.__setattr__(self, "lon", lon)
        object.__setattr__(self, "alt", alt)

    # ── tuple compatibility ──────────────────────────────────────────────────

    def __iter__(self) -> Iterator[float]:
        yield self.lat
        yield self.lon

    def __getitem__(self, index: int) -> float:
        return (self.lat, self.lon)[index]

    def __len__(self) -> int:
        return 2

    def as_tuple(self) -> CoordTuple:
        return (self.lat, self.lon)

    @classmethod
    def of(cls, value: "Coordinate | CoordTuple") -> "Coordinate":
        """Accept either a Coordinate or a plain (lat, lon) pair."""
        if isinstance(value, Coordinate):
            return value
        lat, lon = value  # raises ValueError on the wrong shape — caught by callers
        return cls(lat, lon)

    def __repr__(self) -> str:  # keeps log lines short
        return f"({self.lat:.6f}, {self.lon:.6f})"


class EngineState(Enum):
    """
    Where the movement engine is, as one value instead of four booleans.

    The old code carried `_running`, `_paused` and `_done` separately, which
    made states like "stopped but still marked paused" representable — and
    reachable. One enum makes every invalid combination unspellable.
    """

    IDLE = "idle"                  # constructed, or cleanly stopped
    STARTING = "starting"          # worker asked for, not yet ticking
    RUNNING = "running"
    PAUSED = "paused"
    RECONNECTING = "reconnecting"  # link dropped, position held, retrying
    STOPPING = "stopping"          # stop requested, worker winding down
    DONE = "done"                  # route finished with nowhere left to go
    ERROR = "error"                # gave up (reconnect budget spent, etc.)

    @property
    def is_active(self) -> bool:
        """True while a worker thread exists or is about to."""
        return self in _ACTIVE_STATES

    @property
    def is_terminal(self) -> bool:
        """True once the run is over, whether it ended well or badly."""
        return self in (EngineState.IDLE, EngineState.DONE, EngineState.ERROR)


_ACTIVE_STATES = frozenset(
    {
        EngineState.STARTING,
        EngineState.RUNNING,
        EngineState.PAUSED,
        EngineState.RECONNECTING,
        EngineState.STOPPING,
    }
)


#: Which transitions the engine permits. A transition that is absent is simply
#: refused: `can_transition()` returns False and `SpoofEngine._set_state()`
#: leaves the state untouched. Refusing rather than raising is deliberate —
#: the losing side of a stop/finish race should stand down quietly, not throw
#: from inside a worker thread. `InvalidStateError` exists for a caller that
#: wants to treat a refusal as fatal; the engine does not.
ALLOWED_TRANSITIONS: dict = {
    EngineState.IDLE: {EngineState.STARTING},
    EngineState.STARTING: {
        EngineState.RUNNING,
        EngineState.STOPPING,
        EngineState.ERROR,
    },
    EngineState.RUNNING: {
        EngineState.PAUSED,
        EngineState.RECONNECTING,
        EngineState.STOPPING,
        EngineState.DONE,
        EngineState.ERROR,
    },
    EngineState.PAUSED: {
        EngineState.RUNNING,
        EngineState.STOPPING,
        EngineState.ERROR,
    },
    EngineState.RECONNECTING: {
        EngineState.RUNNING,
        EngineState.STOPPING,
        EngineState.ERROR,
    },
    EngineState.STOPPING: {EngineState.IDLE},
    EngineState.DONE: {EngineState.STARTING, EngineState.STOPPING, EngineState.IDLE},
    EngineState.ERROR: {EngineState.STARTING, EngineState.STOPPING, EngineState.IDLE},
}


def can_transition(src: EngineState, dst: EngineState) -> bool:
    return dst is src or dst in ALLOWED_TRANSITIONS.get(src, frozenset())


class TransportState(Enum):
    """
    Health of one device link, as the transport itself reports it.

    **Not wired up yet** — no transport reports one and nothing reads it. The
    engine still infers link health from `send_location()` returning False.
    Kept because the vocabulary is what a `health_check()` will speak; flagged
    because an unused enum reads as a working feature. See ARCHITECTURE.md §9.
    """

    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    DEGRADED = "degraded"      # channel alive but fixes are not landing
    FAILED = "failed"


class Platform(Enum):
    IOS = "ios"
    ANDROID = "android"


class LinkType(Enum):
    USB = "usb"
    WIFI = "wifi"


@dataclass(frozen=True)
class Capabilities:
    """
    What one transport can actually do.

    Not every link supports every feature — the Android emulator console takes
    an altitude but ignores bearing, and only iOS can clear the simulated
    location on the way out.

    **Not wired up yet.** The intent is that the UI reads this instead of
    hardcoding "if platform == iOS", so adding a transport does not mean
    editing the UI. Today no transport declares its capabilities and nothing
    consumes them; the shape is defined here so the eventual `DeviceManager`
    has something to fill in. Said plainly because a type that looks load-
    bearing but is inert is worse than no type at all.
    See ARCHITECTURE.md §9 and AUDIT_REPORT.md §10.
    """

    supports_altitude: bool = True
    supports_bearing: bool = True
    supports_speed: bool = True
    supports_reset_location: bool = True
    supports_health_check: bool = False


@dataclass(frozen=True)
class Device:
    """
    One discovered device, however it was discovered.

    **Not wired up yet.** The UI still parses `adb devices` output and iOS
    probe dicts directly; nothing constructs a `Device`. See ARCHITECTURE.md §9
    — replacing that parsing is the next structural step.
    """

    id: str
    name: str
    platform: Platform
    link: LinkType = LinkType.USB
    os_version: str = ""
    status: str = ""

    def label(self) -> str:
        bits = [self.name or self.id or "thiết bị"]
        if self.os_version:
            bits.append(f"{'iOS' if self.platform is Platform.IOS else 'Android'} "
                        f"{self.os_version}")
        return " · ".join(bits)
