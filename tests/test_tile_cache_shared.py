"""
The web UI must reuse the Tk build's tile cache, not start a second one.

This exists because it already went wrong once. `core.tiles._cache_path` files
a tile under the *host* of the URL it was fetched from, and the two front ends
were reaching for different hosts:

    Tk  (tkintermapview default)  https://a.tile.openstreetmap.org/...
    web (tile_server.py, v1)      https://tile.openstreetmap.org

so the web UI looked in `~/.bumpspoof/tiles/tile.openstreetmap.org/`, found it
empty, and re-downloaded 7,370 tiles (80 MB) that were already on disk one
directory over. Nothing failed. The map just took a long time and used
bandwidth, on every run, forever.

That is the shape of bug these tests are for: not a crash, but two components
quietly disagreeing about where something lives.
"""

from __future__ import annotations

import glob
import os
import re
import urllib.error
import urllib.request

import pytest

import core.tiles as tiles
import tile_server as ts

pytestmark = pytest.mark.integration


# ── the two front ends must agree on the cache key ───────────────────────────

def test_tile_server_uses_the_same_upstream_as_the_tk_build():
    """
    The string decides the directory. If these drift, the caches split.

    Compared as the resolved cache PATH rather than as strings, because that is
    what actually matters — two spellings that hash to the same directory are
    fine, two that do not are the bug.

    `TILE_URL` is deliberately a literal in tile_server.py rather than read out
    of tkintermapview: the installed version only writes its default inside
    `TkinterMapView.__init__`, reachable via `inspect.getsource`, and the
    shipped PyInstaller build has no .py files to read. Deriving it would work
    in a checkout and fall back silently in the product. So the two are pinned
    by this test instead.
    """
    tk_default = _tkintermapview_default()
    if tk_default is None:
        pytest.skip("không đọc được mặc định của tkintermapview trên bản này")

    web_path = tiles._cache_path(ts.TILE_SERVER, 10, 200, 111)
    tk_path = tiles._cache_path(tk_default, 10, 200, 111)
    assert web_path == tk_path, (
        "web UI và bản Tk đang dùng hai thư mục đệm khác nhau:\n"
        f"  web: {web_path}  (tile_server.TILE_URL = {ts.TILE_URL})\n"
        f"  tk : {tk_path}  (tkintermapview = {tk_default})")
    assert os.path.commonpath([web_path, tiles.CACHE_DIR]) == tiles.CACHE_DIR


def test_the_cache_directory_the_web_ui_reads_is_the_one_that_has_tiles():
    """
    The end the user feels: whatever the strings say, the directory the web UI
    reads must be the one holding the tiles the Tk build downloaded.

    This is the assertion that would have caught the original bug on its own,
    without knowing anything about hostnames.
    """
    web_dir = os.path.dirname(os.path.dirname(os.path.dirname(
        tiles._cache_path(ts.TILE_SERVER, 10, 200, 111))))
    populated = [d for d in _cache_host_dirs() if _png_count(d) > 0]
    if not populated:
        pytest.skip("đệm ảnh trống — chạy app một lần để có dữ liệu")
    assert web_dir in populated, (
        f"web UI đọc {web_dir}, nhưng ảnh nằm ở {populated}")


def _tkintermapview_default():
    """tkintermapview's default tile URL, however this version exposes it."""
    import inspect

    try:
        import tkintermapview
    except ImportError:
        return None
    attr = getattr(tkintermapview.TkinterMapView, "tile_server", None)
    if isinstance(attr, str) and "{z}" in attr:
        return attr
    try:
        param = inspect.signature(
            tkintermapview.TkinterMapView.__init__).parameters.get("tile_server")
        if param is not None and isinstance(param.default, str):
            return param.default
        found = re.search(r"tile_server\s*=\s*[\"']([^\"']+)[\"']",
                          inspect.getsource(tkintermapview.TkinterMapView.__init__))
        return found.group(1) if found else None
    except (OSError, TypeError, ValueError):
        return None


def _cache_host_dirs():
    if not os.path.isdir(tiles.CACHE_DIR):
        return []
    return [os.path.join(tiles.CACHE_DIR, d)
            for d in os.listdir(tiles.CACHE_DIR)
            if os.path.isdir(os.path.join(tiles.CACHE_DIR, d))]


def _png_count(directory: str) -> int:
    return sum(len([f for f in files if f.endswith(".png")])
               for _r, _d, files in os.walk(directory))


def test_tile_server_url_is_a_full_template_not_a_bare_origin():
    """
    `_cache_path` takes the host out of whatever it is given. A bare origin
    still yields a directory, which is exactly why the original bug was silent
    — it produced a plausible-looking path that simply held nothing.
    """
    assert ts.TILE_URL.count("{z}") == 1
    assert ts.TILE_URL.count("{x}") == 1
    assert ts.TILE_URL.count("{y}") == 1


# ── a cached tile is served without touching the network ─────────────────────

def _cached_tiles(limit: int = 3):
    """Tiles the real cache already holds, as (z, x, y, path)."""
    out = []
    pattern = os.path.join(tiles.CACHE_DIR, "**", "*.png")
    for path in glob.iglob(pattern, recursive=True):
        parts = os.path.relpath(path, tiles.CACHE_DIR).replace("\\", "/").split("/")
        if len(parts) == 4 and parts[3].endswith(".png"):
            try:
                out.append((int(parts[1]), int(parts[2]), int(parts[3][:-4]), path))
            except ValueError:
                continue
        if len(out) >= limit:
            break
    return out


@pytest.fixture
def server():
    srv = ts.start()
    yield srv
    srv.stop()


def _get(srv, path: str):
    with urllib.request.urlopen(f"http://127.0.0.1:{srv.port}{path}",
                                timeout=8) as r:
        return r.status, r.read(), r.headers


def test_a_cached_tile_is_served_from_disk_with_no_fetch(server, monkeypatch):
    """
    The decisive test: block the network entirely, then ask for a tile the
    cache holds. A miss cannot hide as a success, because any fetch raises.
    """
    cached = _cached_tiles()
    if not cached:
        pytest.skip("đệm ảnh trống — chạy app một lần để có dữ liệu")

    def no_network(*a, **k):
        raise AssertionError("đã gọi mạng cho một ô đã có trong đệm")

    monkeypatch.setattr(tiles, "_get_session", no_network)

    for z, x, y, path in cached:
        status, body, _headers = _get(server, f"/tiles/{z}/{x}/{y}.png")
        assert status == 200
        with open(path, "rb") as f:
            assert body == f.read(), f"z{z}/{x}/{y} không khớp file trong đệm"


def test_served_tiles_are_png(server):
    cached = _cached_tiles(1)
    if not cached:
        pytest.skip("đệm ảnh trống")
    z, x, y, _path = cached[0]
    _status, body, headers = _get(server, f"/tiles/{z}/{x}/{y}.png")
    assert headers.get("Content-Type") == "image/png"
    assert body[:8] == b"\x89PNG\r\n\x1a\n", "không phải PNG hợp lệ"


# ── the page itself is served, so ES modules work ────────────────────────────

@pytest.mark.parametrize("path,ctype", [
    ("/", "text/html"),
    ("/app.css", "text/css"),
    ("/app.js", "text/javascript"),
    ("/screens/_contract.js", "text/javascript"),
])
def test_webui_assets_are_served_with_the_right_type(server, path, ctype):
    """
    WebView2 refuses to execute a module served as text/plain, and a
    stylesheet with the wrong type is dropped silently — the page renders
    unstyled with nothing in the console to explain why.
    """
    status, body, headers = _get(server, path)
    assert status == 200
    assert body, f"{path} rỗng"
    assert headers.get("Content-Type", "").startswith(ctype)


def test_font_files_are_served(server):
    """Without these the whole layout shifts to a fallback font."""
    fonts = sorted(glob.glob(os.path.join(ts.WEBUI_DIR, "fonts", "*.woff2")))
    if not fonts:
        pytest.skip("chưa tải font")
    name = os.path.basename(fonts[0])
    status, body, _headers = _get(server, f"/fonts/{name}")
    assert status == 200
    assert body[:4] == b"wOF2", "không phải woff2 hợp lệ"


# ── the server refuses what it should ────────────────────────────────────────

@pytest.mark.parametrize("path", [
    "/tiles/5/../../../../windows/win.ini",
    "/tiles/5/0/../../../etc/passwd.png",
    "/tiles/99/0/0.png",          # zoom beyond what OSM serves
    "/tiles/-1/0/0.png",
    "/tiles/5/-1/0.png",
    "/tiles/5/0/-1.png",
    "/tiles/5/999999/0.png",      # x beyond 2^z
    "/tiles/abc/0/0.png",
    "/tiles/5/0/0.jpg",
])
def test_bad_tile_requests_are_refused(server, path):
    """
    z/x/y become a filesystem path, so an unvalidated one is a traversal. The
    check has to be on the parsed integers, not on the string — `%2e%2e` and
    `..%2f` both survive a naive substring test.
    """
    try:
        status, _body, _headers = _get(server, path)
    except urllib.error.HTTPError as exc:
        status = exc.code
    assert 400 <= status < 500, f"{path} phải bị từ chối, nhận {status}"


@pytest.mark.parametrize("path", [
    "/../ui_bridge.py",
    "/../../secret.txt",
    "/..%2f..%2fmain.py",
])
def test_static_paths_cannot_escape_webui(server, path):
    """The static handler serves a directory; it must not serve its parent."""
    try:
        status, body, _headers = _get(server, path)
    except urllib.error.HTTPError as exc:
        status, body = exc.code, b""
    assert status >= 400 or b"import" not in body[:400], \
        f"{path} thoát ra khỏi webui/"


def test_server_binds_loopback_on_a_free_port(server):
    """
    Port 0 so two copies never collide, 127.0.0.1 so nothing on the network
    can reach the tile proxy or read the UI.
    """
    assert server.port > 0
    assert server.host == "127.0.0.1"


def test_stop_is_idempotent():
    srv = ts.start()
    srv.stop()
    srv.stop()          # must not raise
