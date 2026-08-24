"""
tile_server.py — the loopback HTTP server the web UI and its map tiles come from.

Two jobs, and the second is the reason this exists at all:

  1. Serve `webui/` so the page loads over http:// instead of file://. WebView2
     treats every file:// document as its own opaque origin, which kills
     `fetch()`, breaks ES-module imports between our own files, and would force
     the CSP to be written wide enough to be pointless.

  2. Serve map tiles out of the app's OWN cache — the same `~/.bumpspoof/tiles`
     tree `core/tiles.py` fills for the Tk build. If Leaflet were pointed at
     tile.openstreetmap.org directly we would lose all of it in one line: no
     disk cache, no offline re-viewing of a route already looked at, no pooled
     keep-alive session, and no User-Agent — which the OSM tile usage policy
     rate-limits on, and blocks outright for anonymous bulk clients.

Nothing here re-implements the cache. `core/tiles.py` owns the layout and the
session; this module owns the HTTP surface in front of it. It deliberately
imports `core.tiles` as a MODULE and reaches through it (`tiles.CACHE_DIR`,
`tiles._cache_path`) rather than `from core.tiles import CACHE_DIR`: the
from-import binds a copy at import time, and the tests — plus anyone who ever
wants a second cache root — need to be able to move it.

The server binds 127.0.0.1 on an OS-assigned port. Loopback so nothing on the
network can reach it; port 0 so two copies of the app, or a colleague's dev
server already sitting on 8080, never collide.
"""

import base64
import mimetypes
import os
import re
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional, Tuple

import core.tiles as tiles
from core.logging_setup import get_logger

__all__ = ["TileServer", "start", "stop", "current", "ATTRIBUTION",
           "TILE_PATH_TEMPLATE", "WEBUI_DIR"]

log = get_logger("tileserver")

WEBUI_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "webui")

#: Upstream tile template. Kept on the Python side so the page never learns an
#: outside origin at all — every request the WebView makes is to 127.0.0.1,
#: which is what lets the CSP say `img-src 'self'` and mean it.
#:
#: The **subdomain matters**, and not for networking: `core.tiles._cache_path`
#: files tiles under the host it is handed, so this string is the cache key.
#: `ui/map_panel.py` builds `CachedMapView(master, corner_radius=0)` with no
#: override, so the Tk build inherits tkintermapview's default — the `a.`
#: flavour — and fills `~/.bumpspoof/tiles/a.tile.openstreetmap.org/`. Write the
#: bare origin here instead and the web UI politely re-downloads a cache it is
#: already sitting on, into a second directory beside it.
#:
#: A literal rather than whatever `_tk_default_tile_server()` finds, because the
#: only place that default is written on the installed version is the body of
#: `TkinterMapView.__init__` — reachable only through `inspect.getsource`, and
#: the shipped app is a PyInstaller one-folder build with no .py files to read.
#: Deriving it would work in a checkout and quietly fall back in the product,
#: which is the worst of both: dev and release disagreeing about where the cache
#: lives, with a comment claiming otherwise. The value is pinned here, and
#: `_warn_if_cache_key_drifted()` checks it against the installed widget at
#: startup — pyproject allows tkintermapview >=1.29,<2, so the user's copy is not
#: necessarily the one CI tested.
TILE_URL = "https://a.tile.openstreetmap.org/{z}/{x}/{y}.png"

#: The key `core.tiles._cache_path` turns into a directory name. It is the whole
#: template, not a bare origin, because that is what `CachedMapView` passes.
TILE_SERVER = TILE_URL


def _tk_default_tile_server() -> str:
    """
    The tile URL the Tk build ends up using, read from the installed widget.

    `ui/map_panel.py` builds `CachedMapView(master, corner_radius=0)` with no
    tile_server argument, so whatever tkintermapview defaults to is what fills
    `~/.bumpspoof/tiles`. Three places to look because the value has moved
    between versions: a class attribute, an `__init__` keyword default, and —
    on 1.29, the version pinned here — a plain assignment in the body, which
    only the source shows. The fallback is the same host as `TILE_URL`, so a
    machine where none of that is readable still shares one cache.
    """
    try:
        import tkintermapview

        default = getattr(tkintermapview.TkinterMapView, "tile_server", None)
        if isinstance(default, str) and "{z}" in default:
            return default

        import inspect

        param = inspect.signature(
            tkintermapview.TkinterMapView.__init__).parameters.get("tile_server")
        if isinstance(getattr(param, "default", None), str):
            return param.default
        source = inspect.getsource(tkintermapview.TkinterMapView.__init__)
        found = re.search(r"tile_server\s*=\s*[\"']([^\"']+)[\"']", source)
        if found:
            return found.group(1)
    except Exception:
        # Frozen build, no Tk installed, a version that hides it — none of which
        # is worth failing a startup over. TILE_URL is still right.
        log.debug("Không đọc được tile server mặc định của tkintermapview",
                  exc_info=True)
    return TILE_URL


def _warn_if_cache_key_drifted() -> None:
    """
    Say something if the two front ends would file tiles in different places.

    Not a crash and not a fix: the web UI works perfectly with its own cache
    directory, which is exactly why this bug is silent. It just re-downloads
    every tile the Tk build already has, on every run, forever — and the only
    visible symptom is that the map feels slow on a machine where it used not
    to be.
    """
    tk_url = _tk_default_tile_server()
    if tiles._cache_path(tk_url, 0, 0, 0) == tiles._cache_path(TILE_SERVER, 0, 0, 0):
        return
    log.warning(
        "tkintermapview đổi máy chủ ảnh mặc định (%s) — bản Tk và giao diện web "
        "sẽ dùng hai thư mục đệm khác nhau. Cần sửa TILE_URL trong tile_server.py.",
        tk_url)

#: What the page asks us for. Handed to Leaflet as-is.
TILE_PATH_TEMPLATE = "/tiles/{z}/{x}/{y}.png"

#: OSM's tile policy requires visible credit. The exact wording is the
#: design's — design/spec/01-chay-tuyen.md, the "Nguồn" card.
ATTRIBUTION = ("Ảnh bản đồ © OpenStreetMap  ·  Định tuyến OSRM / FOSSGIS  ·  "
               "Độ cao OpenTopoData")

#: OSM serves z0–z19. Anything above is a 404 upstream and a wasted round trip.
MAX_ZOOM = 19

FETCH_TIMEOUT = 8.0

#: Only these three fields, only ASCII digits, nothing else. `re.ASCII` is not
#: decoration: without it `\d` also matches ٣ and ３, and `int()` happily parses
#: both — so "/tiles/1/٢/٣.png" would sail through a "digits only" check.
_TILE_RE = re.compile(r"^/tiles/(\d{1,2})/(\d{1,10})/(\d{1,10})\.png$", re.ASCII)

#: PNG file signature, and the last 8 bytes of a complete PNG (the IEND chunk
#: type plus its CRC). Together they are a ~free check that a cached file is a
#: whole image rather than the front half of one — see `_read_cached`.
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_PNG_TAIL = b"IEND\xaeB`\x82"

#: A 1x1 transparent PNG for tiles we could not get. A 404 here makes the
#: browser paint its broken-image glyph in a neat grid across the whole map,
#: which reads as "the app is broken" rather than "you are offline".
_BLANK_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42m"
    "NkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)

#: Explicit, because Windows lets any installed program rewrite the MIME type
#: for an extension in HKCR. A machine where .js maps to text/plain — Visual
#: Studio and a few AV suites have both done this — serves app.js with a type
#: the browser refuses for `<script type="module">`, and the entire UI is a
#: blank window with one console line. mimetypes.guess_type() reads that
#: registry; this table does not.
_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".ttf": "font/ttf",
    ".map": "application/json; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
}


# ── tile plumbing ────────────────────────────────────────────────────────────

def is_tile_route(path: str) -> bool:
    """True for anything addressed at the tile endpoint, valid or not."""
    return path == "/tiles" or path.startswith("/tiles/")


def parse_tile(path: str) -> Optional[Tuple[int, int, int]]:
    """
    `/tiles/12/3245/1789.png` -> (12, 3245, 1789); None for anything else.

    z/x/y go on to become directory names under the cache root, so this is the
    only thing standing between a request line and the filesystem. Note the
    path is built from the parsed *integers*, never from the matched text — so
    even if the pattern were loosened one day, "../.." cannot survive the trip
    through int(). Belt and braces, on purpose: this is the one function in the
    module where a mistake is a file-read primitive rather than a glitch.
    """
    match = _TILE_RE.match(path)
    if match is None:
        return None
    zoom, x, y = (int(g) for g in match.groups())
    if zoom > MAX_ZOOM:
        return None
    span = 1 << zoom
    if x >= span or y >= span:
        return None
    return zoom, x, y


def _looks_like_png(data: bytes) -> bool:
    return (len(data) > len(_PNG_MAGIC) + len(_PNG_TAIL)
            and data.startswith(_PNG_MAGIC)
            and data.endswith(_PNG_TAIL))


def _discard(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


def _read_cached(path: str) -> Optional[bytes]:
    """
    The cached PNG, or None if it is missing or unusable.

    "Unusable" is checked structurally rather than by decoding: a pan asks for
    two hundred tiles, and running each through PIL to prove it is an image
    costs more than the HTTP request we are avoiding. The failure that actually
    happens is a half-written file — the process died mid-download, or a laptop
    lost power — and a truncated PNG has the signature but no IEND chunk, so
    the cheap check catches exactly the real case. `CachedMapView.request_image`
    reaches the same place by a different road: it lets PIL raise, then deletes
    and refetches. Same rule, same outcome.
    """
    try:
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError:
        return None
    if _looks_like_png(data):
        return data
    _discard(path)
    return None


def _store(path: str, data: bytes) -> None:
    """Write a tile into the cache atomically. Never raises."""
    # The temp name carries pid + thread id, unlike core/tiles.py's plain
    # `path + ".part"`. Here it matters: Leaflet opens six connections and this
    # is a ThreadingHTTPServer, so two threads really can be fetching the same
    # tile at once. Sharing one .part name means both truncate it and both
    # write into it, and whatever os.replace() then publishes is a blend of two
    # downloads — a corrupt PNG that every later run serves from disk, happily,
    # forever. A unique name makes the race impossible instead of unlikely.
    tmp = f"{path}.{os.getpid()}-{threading.get_ident():x}.part"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(tmp, "wb") as handle:
            handle.write(data)
        os.replace(tmp, path)
    except OSError:
        # The tile itself is fine and is served regardless — a cache write must
        # never fail a render. Debug, not warning: on a full disk this fires on
        # every tile of every pan, and a warning storm would bury the fetch
        # failures that actually need reading.
        log.debug("Không ghi được đệm ảnh bản đồ %s", path, exc_info=True)
        _discard(tmp)


#: Fetch failures are reported at most once per interval, with a count of the
#: ones swallowed in between. Pulling the plug mid-trip fails every tile in the
#: viewport — several hundred lines saying the same thing, which is how a log
#: stops being read.
_FAIL_LOG_INTERVAL = 30.0
_fail_lock = threading.Lock()
_fail_since_log = 0
_fail_last_log = 0.0


def _note_failure(zoom: int, x: int, y: int, reason: str) -> None:
    global _fail_since_log, _fail_last_log
    now = time.monotonic()
    with _fail_lock:
        _fail_since_log += 1
        if _fail_last_log and now - _fail_last_log < _FAIL_LOG_INTERVAL:
            return
        count, _fail_since_log, _fail_last_log = _fail_since_log, 0, now
    log.warning("Không tải được ảnh bản đồ %d/%d/%d: %s (%d ô lỗi lần này)",
                zoom, x, y, reason, count)


def _fetch(zoom: int, x: int, y: int) -> Optional[bytes]:
    """
    Download one tile through core's pooled session. None on any failure.

    This is the module's network seam — the tests replace this one function and
    the rest of the server runs untouched and offline.
    """
    url = TILE_URL.format(z=zoom, x=x, y=y)
    try:
        resp = tiles._get_session().get(url, timeout=FETCH_TIMEOUT)
    except Exception as exc:
        _note_failure(zoom, x, y, f"{type(exc).__name__}: {exc}")
        return None
    if resp.status_code != 200 or not resp.content:
        _note_failure(zoom, x, y, f"HTTP {resp.status_code}")
        return None
    return resp.content


def tile_bytes(zoom: int, x: int, y: int) -> Optional[bytes]:
    """Cached PNG for one tile, downloading and caching it once if needed."""
    path = tiles._cache_path(TILE_SERVER, zoom, x, y)
    cached = _read_cached(path)
    if cached is not None:
        return cached
    data = _fetch(zoom, x, y)
    if data is None:
        return None
    _store(path, data)
    return data


# ── static files ─────────────────────────────────────────────────────────────

def static_path(url_path: str, root: str) -> Optional[str]:
    """
    Map a URL path to a real file under `root`, or None.

    None covers both "escapes the root" and "is not a file"; the caller answers
    404 either way, so a probe cannot use the status code to tell the two
    apart. `realpath` rather than `normpath` because normpath is pure string
    arithmetic — it happily resolves `webui/link/../../etc` to `etc` on paper
    while the filesystem would have followed a symlink somewhere else entirely.
    """
    rel = url_path.lstrip("/") or "index.html"
    # A NUL truncates the path inside the C library underneath open(); a
    # backslash is a separator on Windows and would sidestep the "/" handling
    # above. Neither belongs in a URL for a file we ship.
    if "\x00" in rel or "\\" in rel:
        return None
    root_real = os.path.realpath(root)
    full = os.path.realpath(os.path.join(root_real, rel))
    if full != root_real and not full.startswith(root_real + os.sep):
        return None
    if os.path.isdir(full):
        full = os.path.join(full, "index.html")
    return full if os.path.isfile(full) else None


def content_type(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext in _TYPES:
        return _TYPES[ext]
    guessed = mimetypes.guess_type(path)[0]
    return guessed or "application/octet-stream"


# ── HTTP ─────────────────────────────────────────────────────────────────────

class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "BumpSpoof"
    sys_version = ""            # no point telling the world our Python version

    def log_message(self, fmt, *args):      # noqa: A003 - stdlib API
        """
        Silence. One pan of the map is several hundred requests, and logging
        them turns the app log into a tile access log with the actual events —
        a transport dropping, a route failing to snap — scrolled off the top.
        Start, stop and fetch failures are logged from module scope instead.
        """

    def _send(self, status: int, body: bytes, ctype: str,
              cache: str = "no-store") -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        # We serve exactly the types in _TYPES; sniffing can only get it wrong.
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            # Panning cancels in-flight tile requests by the dozen. The browser
            # hanging up on us is the normal case, not an error.
            pass

    def _text(self, status: int, message: str) -> None:
        self._send(status, message.encode("utf-8"), "text/plain; charset=utf-8")

    def do_GET(self):           # noqa: N802 - BaseHTTPRequestHandler API
        path = urllib.parse.urlsplit(self.path).path
        # Unquote before matching so a percent-encoded traversal (`%2e%2e`) is
        # judged as the "../" it becomes, not as the harmless literal it looks
        # like. Both validators below run on the decoded string for that reason.
        path = urllib.parse.unquote(path)

        if is_tile_route(path):
            tile = parse_tile(path)
            if tile is None:
                self._text(400, "toạ độ ô bản đồ không hợp lệ")
                return
            data = tile_bytes(*tile)
            if data is None:
                # Deliberately no-store. Cache the placeholder and a laptop that
                # was offline for one pan keeps showing blank squares for that
                # area until the WebView cache is cleared, long after the
                # network came back.
                self._send(200, _BLANK_PNG, "image/png")
                return
            self._send(200, data, "image/png", cache="public, max-age=86400")
            return

        full = static_path(path, getattr(self.server, "webui_root", WEBUI_DIR))
        if full is None:
            self._text(404, "không tìm thấy")
            return
        try:
            with open(full, "rb") as handle:
                body = handle.read()
        except OSError:
            log.debug("Không đọc được %s", full, exc_info=True)
            self._text(500, "không đọc được tệp")
            return
        self._send(200, body, content_type(full))


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    #: NOT the Unix meaning. On Windows SO_REUSEADDR lets a second socket bind
    #: a port another process is actively listening on, and which of the two
    #: gets a given connection is undefined — so leaving this on would let a
    #: second BumpSpoof instance quietly steal the first one's UI requests.
    #: With port 0 it is moot, but this class also accepts a fixed port.
    allow_reuse_address = False
    webui_root = WEBUI_DIR

    def handle_error(self, request, client_address):
        """
        Swallow the browser hanging up; report everything else to the log.

        One pan of the map makes Leaflet cancel dozens of in-flight tile
        requests, and WebView2 closes those sockets mid-read. The abort then
        raises inside `handle_one_request`'s readline — BEFORE any code of
        ours runs, so `_send`'s own catch never sees it — and socketserver's
        default handle_error prints a full traceback to stderr for each one.
        Several hundred identical tracebacks per pan reads as "the app is
        crashing" when nothing is wrong at all.
        """
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionAbortedError, ConnectionResetError,
                            BrokenPipeError, TimeoutError)):
            return
        log.warning("Lỗi xử lý request từ %s", client_address, exc_info=True)


class TileServer:
    """A running loopback server. `start()` it, keep it, `stop()` it."""

    def __init__(self, host: str = "127.0.0.1", port: int = 0,
                 root: str = WEBUI_DIR) -> None:
        self.host = host
        self.root = root
        self._requested_port = port
        self._httpd: Optional[_Server] = None
        self._thread: Optional[threading.Thread] = None

    @property
    def port(self) -> int:
        """The port the OS handed us, or 0 if not running."""
        return self._httpd.server_address[1] if self._httpd is not None else 0

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    @property
    def tile_url(self) -> str:
        """The template to hand Leaflet."""
        return self.base_url + TILE_PATH_TEMPLATE

    def start(self) -> str:
        """Serve in a daemon thread. Returns the base URL. Idempotent."""
        if self._httpd is not None:
            return self.base_url
        os.makedirs(tiles.CACHE_DIR, exist_ok=True)
        _warn_if_cache_key_drifted()
        httpd = _Server((self.host, self._requested_port), _Handler)
        httpd.webui_root = self.root
        self._httpd = httpd
        # Daemon: a wedged keep-alive connection must never be the reason the
        # process refuses to exit after the window closes.
        self._thread = threading.Thread(
            target=httpd.serve_forever, kwargs={"poll_interval": 0.2},
            name="bumpspoof-tiles", daemon=True)
        self._thread.start()
        log.info("Máy chủ giao diện + ảnh bản đồ: %s (thư mục %s)",
                 self.base_url, self.root)
        return self.base_url

    def stop(self, timeout: float = 2.0) -> None:
        """Stop serving and release the port. Safe to call twice."""
        httpd, thread = self._httpd, self._thread
        self._httpd, self._thread = None, None
        if httpd is None:
            return
        url = f"http://{self.host}:{httpd.server_address[1]}"
        # shutdown() blocks until serve_forever's loop has actually exited, so
        # calling it from a request handler would deadlock the server against
        # itself. It is only ever called from the UI thread.
        try:
            httpd.shutdown()
        except Exception:
            log.debug("shutdown() máy chủ ảnh bản đồ lỗi", exc_info=True)
        httpd.server_close()
        if thread is not None:
            thread.join(timeout)
        log.info("Đã dừng máy chủ giao diện + ảnh bản đồ (%s)", url)


# ── module-level singleton, for main.py ──────────────────────────────────────

_instance: Optional[TileServer] = None
_instance_lock = threading.Lock()


def start(host: str = "127.0.0.1", port: int = 0,
          root: str = WEBUI_DIR) -> TileServer:
    """Start (or return) the one server the app runs."""
    global _instance
    with _instance_lock:
        if _instance is None:
            _instance = TileServer(host=host, port=port, root=root)
        _instance.start()
        return _instance


def current() -> Optional[TileServer]:
    return _instance


def stop(timeout: float = 2.0) -> None:
    global _instance
    with _instance_lock:
        server, _instance = _instance, None
    if server is not None:
        server.stop(timeout)
