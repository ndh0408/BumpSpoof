"""
tiles.py — a caching tile loader for TkinterMapView.

TkinterMapView fetches every map tile with a bare `requests.get(...)`: no
connection reuse, so each of the 25 loader threads pays a fresh TCP + TLS
handshake per tile, and its only cache is an in-memory dict that dies with the
process. Its `database_path` option is read-only — downloaded tiles are never
written back — so every run re-downloads the same tiles.

CachedMapView overrides the one method responsible and adds:
  • a shared requests.Session (keep-alive, pooled) instead of one-shot GETs
  • an on-disk PNG cache under ~/.bumpspoof/tiles, so a second look at the
    same area is instant and works offline
  • a real User-Agent, which the OSM tile policy requires and rate-limits on
"""

import os
import threading
from typing import Optional

import requests
import tkintermapview
from PIL import Image, ImageTk

from . import __version__
from .logging_setup import get_logger

log = get_logger("tiles")

CACHE_DIR = os.path.join(os.path.expanduser("~"), ".bumpspoof", "tiles")
# Read the version rather than repeating it: a hardcoded "BumpSpoof/2.0" here
# is a third place to remember on every release, and the one nobody remembers.
USER_AGENT = f"BumpSpoof/{__version__} (personal GPS simulator; contact: local user)"

#: Cap the on-disk tile cache. Without a limit it grows for the life of the
#: install — panning around the country at high zoom is tens of thousands of
#: PNGs — and nothing ever removes them.
MAX_CACHE_MB = 512.0

_session: Optional[requests.Session] = None
_session_lock = threading.Lock()


def _get_session() -> requests.Session:
    global _session
    with _session_lock:
        if _session is None:
            s = requests.Session()
            s.headers["User-Agent"] = USER_AGENT
            adapter = requests.adapters.HTTPAdapter(
                pool_connections=8, pool_maxsize=32, max_retries=1
            )
            s.mount("https://", adapter)
            s.mount("http://", adapter)
            _session = s
        return _session


def _cache_path(server: str, zoom: int, x: int, y: int) -> str:
    # One directory per zoom/x keeps any single directory small enough for
    # Windows to stat quickly.
    host = server.split("//")[-1].split("/")[0].replace(":", "_")
    return os.path.join(CACHE_DIR, host, str(zoom), str(x), f"{y}.png")


def _cache_key(zoom: int, x: int, y: int) -> str:
    """
    A key that cannot collide.

    Plain concatenation does: zoom=1, x=23, y=4 and zoom=12, x=3, y=4 both
    render as "1234", so one tile is served in the other's place — a patch of
    the map from a different zoom level, which reads as a rendering glitch
    rather than a cache bug.
    """
    return f"{zoom}/{x}/{y}"


class CachedMapView(tkintermapview.TkinterMapView):
    def request_image(self, zoom: int, x: int, y: int, db_cursor=None):
        key = _cache_key(zoom, x, y)
        cached = self.tile_image_cache.get(key)
        if cached is not None:
            return cached

        path = _cache_path(self.tile_server, zoom, x, y)
        if os.path.exists(path):
            try:
                image = Image.open(path)
                image.load()
                if self.running:
                    image_tk = ImageTk.PhotoImage(image)
                    self.tile_image_cache[key] = image_tk
                    return image_tk
                return self.empty_tile_image
            except Exception:
                try:
                    os.remove(path)      # corrupt/partial file — refetch below
                except OSError:
                    pass

        url = (self.tile_server.replace("{x}", str(x))
                               .replace("{y}", str(y))
                               .replace("{z}", str(zoom)))
        try:
            resp = _get_session().get(url, timeout=10)
            resp.raise_for_status()
            body = resp.content
        except Exception:
            return self.empty_tile_image

        tmp = path + ".part"
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(tmp, "wb") as f:
                f.write(body)
            os.replace(tmp, path)        # atomic: readers never see a half file
        except Exception:
            # The tile itself is fine — it is already in `body` and gets shown
            # below — so a cache miss must never fail the render. But swallowing
            # this silently is how a full disk, a read-only profile directory or
            # a locked file turns into "the map is slow and eats bandwidth
            # forever" with nothing anywhere to say why: every tile is
            # re-downloaded on every pan, every run. One warning per failure is
            # noisy in that state, and that noise is the point — it is the only
            # signal the cache has stopped working. Matches route_cache.save().
            log.warning("Không lưu được ảnh bản đồ vào cache: %s", path, exc_info=True)
            try:
                os.remove(tmp)           # a half-written .part is dead weight
            except Exception:
                # Deliberately as broad as the handler it lives in. Whatever
                # made the write fail can make the cleanup fail the same way
                # (an unusable `path` produces the same exception twice, and
                # not always an OSError — `os.remove` raises ValueError on a
                # malformed path). An exception thrown *out of* an except block
                # is not a tidier failure, it is a crashed tile render.
                pass

        try:
            import io as _io
            image = Image.open(_io.BytesIO(body))
            image.load()
            if not self.running:
                return self.empty_tile_image
            image_tk = ImageTk.PhotoImage(image)
            self.tile_image_cache[key] = image_tk
            return image_tk
        except Exception:
            return self.empty_tile_image


def _tile_files():
    for root, _dirs, files in os.walk(CACHE_DIR):
        for name in files:
            path = os.path.join(root, name)
            try:
                stat = os.stat(path)
            except OSError:
                continue
            yield path, stat.st_size, stat.st_atime


def cache_size_mb() -> float:
    return sum(size for _p, size, _a in _tile_files()) / (1024 * 1024)


def prune_cache(limit_mb: float = MAX_CACHE_MB) -> int:
    """
    Delete least-recently-used tiles until the cache fits. Returns how many.

    Called once at startup rather than per tile: walking the tree on every
    fetch would cost more than the download it is meant to save.
    """
    entries = sorted(_tile_files(), key=lambda e: e[2])   # oldest access first
    total = sum(size for _p, size, _a in entries)
    limit = limit_mb * 1024 * 1024
    removed = 0
    for path, size, _atime in entries:
        if total <= limit:
            break
        try:
            os.remove(path)
        except OSError:
            continue
        total -= size
        removed += 1
    if removed:
        log.info("Đã dọn %d ảnh bản đồ cũ (cache > %.0f MB)", removed, limit_mb)
    return removed
