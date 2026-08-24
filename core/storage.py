"""
storage.py — persist saved tours and favorite places under ~/.bumpspoof/.

A "tour" is a named list of waypoints plus the movement settings used with it,
so you can rebuild a route and replay it later.

Two properties matter more than anything else here, because both were missing
and both lose the user's work silently:

  1. **Writes are atomic.** The old code opened the real file and wrote JSON
     straight into it. A crash — or a power cut — during that write left a
     truncated file, and since a parse failure was answered with `{}`, every
     saved tour vanished with no error and no backup. Now the write goes to a
     temp file in the same directory and is swapped in with os.replace(), which
     is atomic on both Windows and POSIX: a reader sees either the whole old
     file or the whole new one.

  2. **A corrupt file is quarantined, not discarded.** If the JSON cannot be
     parsed the file is renamed aside (`tours.json.corrupt-1`) before defaults
     are used, so the data still exists to be recovered by hand.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from typing import Any, Dict, List, Optional, Tuple

from .logging_setup import get_logger

log = get_logger("storage")

Coord = Tuple[float, float]

APP_DIR = os.path.join(os.path.expanduser("~"), ".bumpspoof")
TOURS_FILE = os.path.join(APP_DIR, "tours.json")
FAVS_FILE = os.path.join(APP_DIR, "favorites.json")
DEVICES_FILE = os.path.join(APP_DIR, "devices.json")
RUN_FILE = os.path.join(APP_DIR, "active_run.json")
WIZARD_FILE = os.path.join(APP_DIR, "wizard.json")

#: Wizard progress schema.
#:   v1 (legacy) lived inside settings.json as one global boolean — it could
#:   not say WHICH platform was set up. v2 is this file: per-platform flags
#:   so finishing Android does not silently claim iOS was finished too.
WIZARD_SCHEMA_VERSION = 2

WIZARD_PLATFORMS = ("android", "ios")


def load_wizard_state() -> dict:
    """
    Read the wizard progress file, normalised to the v2 shape.

    Missing file / junk fields are tolerated: anything unrecognisable becomes
    an incomplete platform rather than a crash on boot.
    """
    data = _load(WIZARD_FILE)
    if not data or data.get("schema_version") != WIZARD_SCHEMA_VERSION:
        return {
            "schema_version": WIZARD_SCHEMA_VERSION,
            "platforms": {p: {"completed": False} for p in WIZARD_PLATFORMS},
        }
    platforms = {}
    raw = data.get("platforms")
    for name in WIZARD_PLATFORMS:
        entry = raw.get(name) if isinstance(raw, dict) else None
        platforms[name] = {
            "completed": bool(entry.get("completed")) if isinstance(entry, dict)
            else False,
        }
    return {"schema_version": WIZARD_SCHEMA_VERSION, "platforms": platforms}


def save_wizard_state(state: dict) -> None:
    """Persist wizard progress atomically (same machinery as tours)."""
    payload = {
        "schema_version": WIZARD_SCHEMA_VERSION,
        "platforms": state.get("platforms") or {},
    }
    _save(WIZARD_FILE, payload)


def mark_wizard_platform(platform: str, completed: bool = True) -> dict:
    """Set one platform's completion flag and return the new full state."""
    if platform not in WIZARD_PLATFORMS:
        raise ValueError(f"nền tảng lạ: {platform!r}")
    state = load_wizard_state()
    state["platforms"][platform] = {"completed": bool(completed)}
    save_wizard_state(state)
    return state

#: Bumped when the on-disk shape changes. Readers migrate forward.
#:
#: A file written by a NEWER version is still read — the keys we understand are
#: usable and refusing them would lose the user their tours — but note the
#: consequence: the next save rewrites it at OUR version, so any field only the
#: newer build knows about is dropped. That is a downgrade, not preservation.
#: It is logged when detected. Making it truly non-destructive would mean
#: round-tripping unknown keys, which is worth doing the day a v3 exists.
SCHEMA_VERSION = 2

_MAX_CORRUPT_BACKUPS = 5


# ── low-level file access ──────────────────────────────────────────────────

def _quarantine(path: str) -> Optional[str]:
    """Move an unreadable file aside so it is preserved but out of the way."""
    for n in range(1, _MAX_CORRUPT_BACKUPS + 1):
        candidate = f"{path}.corrupt-{n}"
        if not os.path.exists(candidate):
            try:
                shutil.move(path, candidate)
                log.warning("File hỏng, đã giữ lại bản sao: %s", candidate)
                return candidate
            except OSError:
                return None
    return None


def _load(path: str) -> dict:
    """
    Read a JSON object. Returns {} when the file is absent.

    A file that exists but cannot be parsed is quarantined first, so a corrupt
    save never silently erases the user's tours.
    """
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}
    except (json.JSONDecodeError, UnicodeDecodeError, OSError) as exc:
        log.warning("Không đọc được %s (%s)", os.path.basename(path),
                    type(exc).__name__)
        _quarantine(path)
        return {}
    if not isinstance(data, dict):
        log.warning("%s không phải object JSON — bỏ qua", os.path.basename(path))
        _quarantine(path)
        return {}
    return _migrate(data)


def _migrate(data: dict) -> dict:
    """
    Bring an older file forward to SCHEMA_VERSION.

    Version 1 had no wrapper at all: the file *was* the mapping. Version 2 adds
    a `schema_version` key alongside it, which is why an unversioned dict is
    read as v1 rather than rejected.
    """
    version = data.get("schema_version")
    if version is None:
        return data                      # v1: bare mapping, already usable
    if not isinstance(version, int) or version > SCHEMA_VERSION:
        log.warning("File có schema_version=%r mới hơn app — đọc ở chế độ an toàn",
                    version)
    return data


def _save(path: str, data: dict) -> None:
    """
    Write `data` atomically: temp file in the same directory, then rename.

    Same directory matters — os.replace() is only atomic within one filesystem,
    and the system temp dir is often on another volume.
    """
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    payload = dict(data)
    payload["schema_version"] = SCHEMA_VERSION

    fd, tmp = tempfile.mkstemp(prefix=os.path.basename(path) + ".", suffix=".tmp",
                               dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.flush()
            # Without the fsync the rename can land before the bytes do, so a
            # power cut leaves a correctly-named but empty file.
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _payload(data: dict) -> dict:
    """The user's entries, with our bookkeeping keys removed."""
    return {k: v for k, v in data.items() if k != "schema_version"}


# ── validation ─────────────────────────────────────────────────────────────

def _valid_coord(value: Any) -> Optional[Coord]:
    """
    Coerce one stored entry into a (lat, lon) pair, or None if it is junk.

    Hand-edited and half-written files reach this. Without the check a string
    fell through `tuple(v)` as a tuple of characters and a 4-element list stayed
    4 long, both of which crashed much later at the point of use with an error
    that named neither the file nor the entry.
    """
    if isinstance(value, (list, tuple)) and len(value) == 2:
        try:
            lat, lon = float(value[0]), float(value[1])
        except (TypeError, ValueError):
            return None
        if -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0:
            return (lat, lon)
    return None


def _valid_waypoints(raw: Any) -> List[Coord]:
    if not isinstance(raw, (list, tuple)):
        return []
    out = []
    for item in raw:
        coord = _valid_coord(item)
        if coord is not None:
            out.append(coord)
    return out


# ── tours ──────────────────────────────────────────────────────────────────

def save_tour(name: str, waypoints: List[Coord], settings: dict) -> None:
    data = _load(TOURS_FILE)
    data[name] = {
        "waypoints": [[float(lat), float(lon)] for lat, lon in waypoints],
        "settings": settings,
    }
    _save(TOURS_FILE, data)


def list_tours() -> List[str]:
    return sorted(_payload(_load(TOURS_FILE)).keys())


def load_tour(name: str) -> Optional[dict]:
    entry = _payload(_load(TOURS_FILE)).get(name)
    if not isinstance(entry, dict):
        return None
    waypoints = _valid_waypoints(entry.get("waypoints", []))
    if not waypoints:
        log.warning("Tour %r không có waypoint hợp lệ", name)
        return None
    settings = entry.get("settings")
    return {"waypoints": waypoints,
            "settings": settings if isinstance(settings, dict) else {}}


def delete_tour(name: str) -> None:
    data = _load(TOURS_FILE)
    if name in data:
        del data[name]
        _save(TOURS_FILE, data)


# ── active run checkpoint ─────────────────────────────────────────────────

def save_run_checkpoint(checkpoint: dict) -> None:
    """Atomically persist one resumable trip snapshot."""
    if not isinstance(checkpoint, dict):
        raise TypeError("checkpoint phải là dict")
    _save(RUN_FILE, checkpoint)


def load_run_checkpoint() -> Optional[dict]:
    data = _payload(_load(RUN_FILE))
    if not data or not isinstance(data.get("mode"), str):
        return None
    waypoints = _valid_waypoints(data.get("waypoints", []))
    if data["mode"] in ("route", "journey") and len(waypoints) < 2:
        log.warning("Checkpoint tuyến không có đủ waypoint — bỏ qua")
        return None
    if waypoints:
        data["waypoints"] = waypoints
    return data


def clear_run_checkpoint() -> None:
    try:
        os.unlink(RUN_FILE)
    except FileNotFoundError:
        pass
    except OSError:
        log.warning("Không xoá được checkpoint chuyến đi", exc_info=True)


# ── favorites ──────────────────────────────────────────────────────────────

def save_favorite(name: str, coord: Coord) -> None:
    data = _load(FAVS_FILE)
    data[name] = [float(coord[0]), float(coord[1])]
    _save(FAVS_FILE, data)


def list_favorites() -> Dict[str, Coord]:
    """Saved places. Entries that are not a valid coordinate are dropped."""
    out: Dict[str, Coord] = {}
    for key, value in _payload(_load(FAVS_FILE)).items():
        coord = _valid_coord(value)
        if coord is None:
            log.warning("Bỏ qua mục yêu thích hỏng: %r", key)
            continue
        out[key] = coord
    return out


def delete_favorite(name: str) -> None:
    data = _load(FAVS_FILE)
    if name in data:
        del data[name]
        _save(FAVS_FILE, data)


# ── known devices ──────────────────────────────────────────────────────────
# RemotePairing over WiFi needs the iPhone's UDID, but mDNS only advertises a
# hostname and port. Remember the UDID from the USB session so a later WiFi
# session can address the same phone without it being plugged in.

def remember_device(udid: str, name: str, version: str = "") -> None:
    data = _load(DEVICES_FILE)
    # Re-inserting an existing key keeps its ORIGINAL position in a dict, so
    # "most recent" cannot be read off insertion order. Store the sequence
    # explicitly: plugging phone A, then B, then A again must leave A last.
    seq = 0
    for entry in data.values():
        if isinstance(entry, dict):
            seq = max(seq, int(entry.get("seq", 0) or 0))
    data[udid] = {"name": name, "version": version, "seq": seq + 1}
    _save(DEVICES_FILE, data)


def list_devices() -> Dict[str, dict]:
    # Keys beginning with "_" are this file's own bookkeeping (e.g. "_wifi"),
    # not devices. Leaking one out here once handed a UDID of "_wifi" to
    # RemotePairing, which failed with a connection error that pointed nowhere
    # near the real cause.
    return {
        k: v for k, v in _payload(_load(DEVICES_FILE)).items()
        if not k.startswith("_") and isinstance(v, dict)
    }


def last_device() -> Optional[Tuple[str, dict]]:
    """
    The most recently remembered iPhone, or None if we've never seen one.

    WiFi pairing addresses the phone by the UDID this returns, so picking the
    wrong entry means trying to reach a phone that is not there. It used to
    take the last key in the file, which is insertion order — unchanged when an
    existing device is seen again — so re-plugging an earlier phone still
    handed back the other one's UDID.
    """
    data = list_devices()
    if not data:
        return None
    udid = max(data, key=lambda k: int(data[k].get("seq", 0) or 0))
    return udid, data[udid]


# ── last known WiFi address ────────────────────────────────────────────────
# Sweeping a /24 and then 16k ports takes ~35s. The phone's address rarely
# changes between sessions, so remember where it answered and try that first;
# a hit turns reconnecting into a single sub-second probe.

def remember_wifi(ip: str, port: int, name: str = "", ports=None) -> None:
    data = _load(DEVICES_FILE)
    data["_wifi"] = {"ip": ip, "port": int(port), "name": name,
                     "ports": [int(p) for p in (ports or [port])]}
    _save(DEVICES_FILE, data)


def last_wifi() -> Optional[dict]:
    entry = _load(DEVICES_FILE).get("_wifi")
    if isinstance(entry, dict) and entry.get("ip") and entry.get("port"):
        return entry
    return None
