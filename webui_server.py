"""
webui_server.py — the tiny local HTTP server the web UI is loaded from.

Two jobs, and it exists only because of the second one:

  1. Serve `webui/` (index.html, css, js). Loading the UI over http:// instead
     of file:// keeps fetch(), relative URLs and the tile <img> loads on one
     origin, which file:// blocks in WebView2.

  2. Proxy map tiles through the SAME on-disk cache the Tk build used
     (`~/.bumpspoof/tiles`). If the browser fetched tile.openstreetmap.org
     directly we would silently lose `core/tiles.py`: no disk cache, no offline
     re-viewing, no shared keep-alive session, and no User-Agent — which the
     OSM tile policy rate-limits on.

The server binds 127.0.0.1 on an OS-assigned port, so nothing is reachable from
outside the machine and two copies of the app never fight over a port.
"""

import base64
import mimetypes
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional, Tuple

from core.logging_setup import get_logger
from core.tiles import CACHE_DIR, _cache_path, _get_session

log = get_logger("webui")

WEBUI_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "webui")

#: Upstream tile template. Kept here rather than in the JS so the browser never
#: learns an outside origin — every tile request the page makes is local.
TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
TILE_SERVER = "https://tile.openstreetmap.org"

#: A 1x1 transparent PNG, returned when a tile cannot be fetched. Sending a 404
#: instead makes the browser draw its broken-image glyph across the map.
_BLANK_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42m"
    "NkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)


def _safe_static_path(url_path: str) -> Optional[str]:
    """Map a URL path to a file inside webui/, or None if it escapes."""
    rel = url_path.lstrip("/") or "index.html"
    full = os.path.normpath(os.path.join(WEBUI_DIR, rel))
    root = os.path.normpath(WEBUI_DIR)
    if not full.startswith(root + os.sep) and full != root:
        return None
    return full if os.path.isfile(full) else None


def _parse_tile(url_path: str) -> Optional[Tuple[int, int, int]]:
    """`/tiles/12/3245/1789.png` -> (12, 3245, 1789)."""
    parts = url_path.strip("/").split("/")
    if len(parts) != 4 or parts[0] != "tiles":
        return None
    try:
        z = int(parts[1])
        x = int(parts[2])
        y = int(os.path.splitext(parts[3])[0])
    except ValueError:
        return None
    # Reject nonsense before it becomes a path or an upstream request: a
    # negative zoom would build a cache path outside the cache root, and
    # out-of-range x/y are guaranteed 404s upstream.
    if not (0 <= z <= 19):
        return None
    span = 1 << z
    if not (0 <= x < span and 0 <= y < span):
        return None
    return z, x, y


def _tile_bytes(z: int, x: int, y: int) -> Optional[bytes]:
    """Cached PNG for one tile, downloading it once if needed."""
    path = _cache_path(TILE_SERVER, z, x, y)
    try:
        if os.path.isfile(path) and os.path.getsize(path) > 0:
            with open(path, "rb") as fh:
                return fh.read()
    except OSError:
        pass

    try:
        resp = _get_session().get(
            TILE_URL.format(z=z, x=x, y=y), timeout=8.0)
        if resp.status_code != 200 or not resp.content:
            return None
        data = resp.content
    except Exception:
        log.debug("Không tải được ảnh bản đồ %s/%s/%s", z, x, y, exc_info=True)
        return None

    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        # Write to a sibling temp file then replace, so a killed process never
        # leaves a half-written PNG that the cache would happily serve forever.
        tmp = path + ".part"
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)
    except OSError:
        log.debug("Không ghi được cache ảnh bản đồ %s", path, exc_info=True)
    return data


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "BumpSpoofUI"

    def log_message(self, fmt, *args):  # noqa: A003 - silence stderr spam
        pass

    def _send(self, status: int, body: bytes, ctype: str, cache: str = "no-store"):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionAbortedError):
            pass

    def do_GET(self):  # noqa: N802 - BaseHTTPRequestHandler API
        path = self.path.split("?", 1)[0]

        tile = _parse_tile(path)
        if tile is not None:
            data = _tile_bytes(*tile)
            if data is None:
                self._send(200, _BLANK_PNG, "image/png")
            else:
                # Tiles are immutable for our purposes; letting WebView2 keep
                # them in memory avoids a disk read on every pan.
                self._send(200, data, "image/png", cache="public, max-age=86400")
            return

        full = _safe_static_path(path)
        if full is None:
            self._send(404, b"not found", "text/plain; charset=utf-8")
            return
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript",):
            ctype += "; charset=utf-8"
        try:
            with open(full, "rb") as fh:
                self._send(200, fh.read(), ctype)
        except OSError:
            self._send(500, b"read error", "text/plain; charset=utf-8")


def start() -> str:
    """Start the server on a free loopback port. Returns the base URL."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    httpd.daemon_threads = True
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True,
                     name="bumpspoof-webui").start()
    log.info("Web UI phục vụ ở http://127.0.0.1:%d", port)
    return f"http://127.0.0.1:{port}"
