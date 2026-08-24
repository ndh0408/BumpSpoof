"""
route_cache.py — remember snapped route geometry between runs.

Snapping is done one leg at a time against a public routing server, so a
320-stop tour costs ~320 requests and roughly ten minutes. The result only
depends on the waypoints and the profile, and it does not change from day to
day — so computing it once and keeping it turns every later run into an
instant load. Without this a long tour is effectively unusable: the user
presses Play and waits.

"Does not change from day to day" is not "never changes", and "keep it" is not
"keep all of it forever". Roads get rebuilt, one-way systems get reversed, and
a cache entry from last spring will happily send the dot down a street that no
longer exists — so entries expire. The national route alone is ~30 MB of JSON,
so a few dozen big tours silently eat a gigabyte of the user's disk with
nothing to ever remove it — so the directory has a cap and evicts what has
been used least. Both limits are enforced on save, never on the read path: a
cache that walks its whole directory on every load has given back the time it
was built to save.
"""

import hashlib
import json
import os
import time
from typing import List, Optional, Tuple

from .logging_setup import get_logger

log = get_logger("route_cache")

Coord = Tuple[float, float]

CACHE_DIR = os.path.join(os.path.expanduser("~"), ".bumpspoof", "routes")

#: How long a snapped route stays trustworthy. Long enough that a tour replayed
#: all season never re-fetches, short enough that roadworks eventually win.
TTL_SECONDS = 30 * 24 * 60 * 60          # 30 days

#: Ceiling for the whole directory. Reached only by someone who has snapped a
#: lot of very long routes, which is exactly the person who cannot afford to
#: lose the recent ones — hence least-recently-used, not oldest-first.
MAX_CACHE_BYTES = 256 * 1024 * 1024      # 256 MB

#: A .part file this old belongs to a process that died mid-write.
_STALE_PART_SECONDS = 3600.0


def _key(waypoints: List[Coord], profile: str) -> str:
    h = hashlib.sha256()
    h.update(profile.encode())
    for lat, lon in waypoints:
        # Round before hashing so meaningless float noise can't miss the cache.
        h.update(f"{lat:.6f},{lon:.6f};".encode())
    return h.hexdigest()[:32]


def _path(waypoints: List[Coord], profile: str) -> str:
    return os.path.join(CACHE_DIR, f"{_key(waypoints, profile)}.json")


def _age_seconds(data: dict, path: str) -> float:
    """
    How long ago this entry was *fetched* (not last used).

    Freshness has to come from the payload, because the file's mtime is bumped
    every time the entry is read (see _touch) to keep the eviction order
    honest. Entries written before saved_at existed have no stamp; those fall
    back to mtime and are deliberately never touched, so they still age out —
    an un-stamped entry is by definition older than anything written since.
    """
    saved = data.get("saved_at")
    if isinstance(saved, (int, float)) and not isinstance(saved, bool) and saved > 0:
        return max(0.0, time.time() - float(saved))
    try:
        return max(0.0, time.time() - os.path.getmtime(path))
    except OSError:
        return 0.0


def _touch(path: str) -> None:
    """
    Mark an entry as just used, for the eviction order.

    Recency is stored as mtime rather than atime: NTFS ships with last-access
    updates disabled (`fsutil behavior set disablelastaccess`), and several
    Linux distributions mount with relatime, so atime on a read-mostly cache is
    somewhere between coarse and frozen. One utime syscall per cache *hit* —
    once per Play, not per tile — buys a recency signal that works everywhere.
    """
    try:
        os.utime(path, None)
    except OSError:
        pass    # a read-only or vanishing cache file is not worth failing over


def _discard(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


def load(waypoints: List[Coord], profile: str) -> Optional[dict]:
    """Return the stored snap for these waypoints, or None."""
    path = _path(waypoints, profile)
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or not data.get("points"):
            return None
        age = _age_seconds(data, path)
        if age > TTL_SECONDS:
            # Drop it here, where we already know this one entry is dead,
            # instead of making every load scan the directory for corpses.
            log.info("Bỏ cache tuyến quá hạn (%.0f ngày): %s",
                     age / 86400.0, os.path.basename(path))
            _discard(path)
            return None
        stamped = "saved_at" in data
        data["points"] = [tuple(p) for p in data["points"]]
        data["draw_points"] = [tuple(p) for p in data.get("draw_points") or []]
    except FileNotFoundError:
        return None          # an ordinary miss, not something to log
    except Exception:
        log.warning("Bỏ qua cache tuyến hỏng: %s", os.path.basename(path), exc_info=True)
        return None
    if stamped:
        _touch(path)
    return data


def save(waypoints: List[Coord], profile: str, points: List[Coord],
         waypoint_dists: List[float], sea_legs: int = 0,
         draw_points: Optional[List[Coord]] = None) -> None:
    path = _path(waypoints, profile)
    tmp = path + ".part"
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({
                "points": [[round(a, 6), round(b, 6)] for a, b in points],
                "waypoint_dists": [round(d, 1) for d in waypoint_dists],
                "sea_legs": int(sea_legs),
                "draw_points": [[round(a, 6), round(b, 6)] for a, b in (draw_points or [])],
                # When it was fetched, so it can expire. Wall clock, not
                # monotonic: this has to survive a reboot.
                "saved_at": time.time(),
            }, f)
        os.replace(tmp, path)   # readers never see a half file
    except Exception:
        # Failing to cache is never worth failing the route the user is waiting
        # for — but it used to be invisible, so a full disk or a locked profile
        # directory looked exactly like "snapping is just slow every time".
        log.warning("Không lưu được cache tuyến: %s", os.path.basename(path), exc_info=True)
        _discard(tmp)           # a half-written .part is dead weight
        return
    _prune()


def _entries() -> List[Tuple[float, int, str]]:
    """(mtime, size, path) for every cache file. Missing dir -> empty list."""
    out: List[Tuple[float, int, str]] = []
    try:
        names = os.listdir(CACHE_DIR)
    except OSError:
        return out
    now = time.time()
    for name in names:
        path = os.path.join(CACHE_DIR, name)
        try:
            st = os.stat(path)
        except OSError:
            continue            # vanished between listdir and stat
        if name.endswith(".part"):
            # Left by a process that died mid-write; os.replace never ran.
            if now - st.st_mtime > _STALE_PART_SECONDS:
                _discard(path)
            continue
        if name.endswith(".json"):
            out.append((st.st_mtime, st.st_size, path))
    return out


def _prune(limit_bytes: Optional[int] = None) -> int:
    """
    Evict least-recently-used entries until the cache fits. Returns bytes freed.

    Called after a successful save, which is the only moment the cache can grow
    — and a moment the user is already waiting through a network round trip, so
    one directory scan is invisible. Doing it on load instead would tax the
    exact operation this cache exists to make instant.
    """
    limit = MAX_CACHE_BYTES if limit_bytes is None else limit_bytes
    entries = _entries()
    total = sum(size for _m, size, _p in entries)
    if total <= limit:
        return 0
    entries.sort()              # oldest use first
    freed = 0
    removed = 0
    for _mtime, size, path in entries:
        if total - freed <= limit:
            break
        try:
            os.remove(path)
        except OSError:
            continue
        freed += size
        removed += 1
    if removed:
        log.info("Đã dọn %d tuyến cũ khỏi cache (%.1f MB, giới hạn %.0f MB)",
                 removed, freed / (1024 * 1024), limit / (1024 * 1024))
    return freed
