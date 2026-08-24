"""
tile_server.py — the HTTP surface in front of the map-tile cache.

Nothing here touches the network. `core.tiles._get_session` is stubbed out for
the whole module by an autouse fixture, so a test that accidentally reaches the
real fetch path fails loudly instead of quietly downloading from OSM — which
would make the suite slow, flaky offline, and rude to a volunteer-funded tile
server that rate-limits exactly this kind of traffic.

The cache root is redirected per test. `tile_server` reaches through the module
(`tiles.CACHE_DIR`) rather than binding the value at import, which is what makes
that possible; if someone "tidies" that into a from-import, these tests start
writing into the developer's real ~/.bumpspoof/tiles and the corrupt-file test
starts deleting their tiles.
"""

import http.client
import logging
import os
import pathlib
import threading
import time

import pytest

import core.tiles
import tile_server


def _png(payload: bytes = b"\x00" * 64) -> bytes:
    """A byte string shaped like a complete PNG: signature … IEND + CRC."""
    return b"\x89PNG\r\n\x1a\n" + payload + b"IEND\xaeB`\x82"


TILE_PNG = _png(b"tile-one")
OTHER_PNG = _png(b"tile-two")


# ── fixtures ──────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Any real HTTP attempt is a test bug, so make it one."""
    def _boom():
        raise AssertionError("test đã gọi ra mạng thật")
    monkeypatch.setattr(core.tiles, "_get_session", _boom)


@pytest.fixture(autouse=True)
def reset_failure_throttle(monkeypatch):
    """
    The fetch-failure log is rate limited to one line per 30s, using module
    state. Left alone, whichever test happens to run second sees its warning
    swallowed and fails for a reason that has nothing to do with it.
    """
    monkeypatch.setattr(tile_server, "_fail_since_log", 0)
    monkeypatch.setattr(tile_server, "_fail_last_log", 0.0)


@pytest.fixture
def cache_dir(tmp_path, monkeypatch):
    path = tmp_path / "tiles"
    monkeypatch.setattr(core.tiles, "CACHE_DIR", str(path))
    return path


@pytest.fixture
def webroot(tmp_path):
    root = tmp_path / "web"
    root.mkdir()
    (root / "index.html").write_text("<h1>Bản đồ</h1>", encoding="utf-8")
    (root / "app.js").write_text("export const ok = 1;\n", encoding="utf-8")
    (root / "sub").mkdir()
    (root / "sub" / "index.html").write_text("thư mục con", encoding="utf-8")
    # A sibling of the root, i.e. exactly what a traversal would be reaching for.
    (tmp_path / "secret.txt").write_text("không được phép đọc", encoding="utf-8")
    return root


class Fetches:
    """Stand-in for the one network call, recording what was asked for."""

    def __init__(self):
        self.calls = []
        self.body = TILE_PNG
        self.delay = 0.0
        self._lock = threading.Lock()

    def __call__(self, zoom, x, y):
        with self._lock:
            self.calls.append((zoom, x, y))
        if self.delay:
            time.sleep(self.delay)
        return self.body


@pytest.fixture
def fetches(monkeypatch):
    recorder = Fetches()
    monkeypatch.setattr(tile_server, "_fetch", recorder)
    return recorder


@pytest.fixture
def server(cache_dir, webroot, fetches):
    srv = tile_server.TileServer(root=str(webroot))
    srv.start()
    yield srv
    srv.stop()


def get(srv, target):
    """One GET, returning (status, headers, body). Raw, so the request line is
    exactly what the test wrote — urllib rewrites some of these paths."""
    conn = http.client.HTTPConnection(srv.host, srv.port, timeout=5)
    try:
        conn.request("GET", target)
        resp = conn.getresponse()
        return resp.status, dict(resp.getheaders()), resp.read()
    finally:
        conn.close()


def cached_file(zoom, x, y):
    """
    Where the tile should have landed — asked of core, not spelled out here.

    Hardcoding the path would let this file and tile_server.py drift apart into
    two different cache trees while every test still passed, which is the exact
    bug `test_cache_key_matches_the_tk_build` exists to catch.
    """
    return pathlib.Path(core.tiles._cache_path(tile_server.TILE_SERVER, zoom, x, y))


# ── the server itself ─────────────────────────────────────────────────────

def test_binds_a_real_loopback_port(server):
    """Port 0 means "ask the OS", and the answer has to come back usable."""
    assert server.port > 0
    assert server.base_url == f"http://127.0.0.1:{server.port}"
    assert server.tile_url.endswith("/tiles/{z}/{x}/{y}.png")
    status, _headers, body = get(server, "/index.html")
    assert status == 200
    assert "Bản đồ" in body.decode("utf-8")


def test_root_serves_index_html(server):
    status, headers, body = get(server, "/")
    assert status == 200
    assert headers["Content-Type"] == "text/html; charset=utf-8"
    assert "Bản đồ" in body.decode("utf-8")


def test_javascript_gets_a_mime_the_module_loader_accepts(server):
    """
    A machine where HKCR maps .js to text/plain serves the shell as plain text
    and <script type="module"> refuses it — a blank window and one console
    line. The type comes from our own table for exactly that reason, so assert
    on it rather than trusting mimetypes.
    """
    status, headers, _body = get(server, "/app.js")
    assert status == 200
    assert headers["Content-Type"].startswith("text/javascript")
    assert headers["X-Content-Type-Options"] == "nosniff"


def test_stop_releases_the_port(server):
    port = server.port
    server.stop()
    assert server.port == 0
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
    with pytest.raises(OSError):
        conn.request("GET", "/")
        conn.getresponse()
    conn.close()
    server.stop()          # idempotent: the window can close twice


def test_webui_dir_points_at_the_real_ui():
    """The default root has to be the shipped UI, not wherever tests put one."""
    assert os.path.isfile(os.path.join(tile_server.WEBUI_DIR, "index.html"))


def test_cache_key_matches_the_tk_build(tmp_path, monkeypatch):
    """
    Both front ends must file tiles in the same directory.

    `core.tiles._cache_path` keys the cache on the *host* of the tile URL, and
    `ui/map_panel.py` constructs `CachedMapView(master, corner_radius=0)` with
    no tile_server argument — so the Tk build uses tkintermapview's default,
    which is the `a.` subdomain. Point the web UI at the bare origin instead and
    it quietly re-downloads a cache it is already sitting on, into a second
    tree beside the first. Both builds look fine; the disk usage doubles.

    Pinned as a literal rather than resolved at runtime: the shipped app is a
    PyInstaller one-folder build with no .py sources for `inspect.getsource` to
    read, so deriving it would work in a checkout and silently fall back in the
    product. Here it is a failing test the day tkintermapview moves.
    """
    tk_default = tile_server._tk_default_tile_server()
    assert "{z}" in tk_default and "openstreetmap" in tk_default

    monkeypatch.setattr(core.tiles, "CACHE_DIR", str(tmp_path))
    assert (core.tiles._cache_path(tile_server.TILE_SERVER, 9, 412, 233)
            == core.tiles._cache_path(tk_default, 9, 412, 233))


def test_cache_key_drift_is_warned_about_not_swallowed(monkeypatch, log_capture):
    """
    The failure mode is silence: a split cache costs bandwidth and nothing else,
    so nothing ever surfaces it. pyproject allows tkintermapview >=1.29,<2, and
    the user's copy is not necessarily the one the test above ran against.
    """
    monkeypatch.setattr(tile_server, "_tk_default_tile_server",
                        lambda: "https://tiles.example.org/{z}/{x}/{y}.png")
    recorder = log_capture("tileserver")

    tile_server._warn_if_cache_key_drifted()

    warnings = recorder.messages(logging.WARNING)
    assert len(warnings) == 1
    assert "tiles.example.org" in warnings[0]


def test_no_warning_when_the_cache_key_agrees(monkeypatch, log_capture):
    monkeypatch.setattr(tile_server, "_tk_default_tile_server",
                        lambda: tile_server.TILE_URL)
    recorder = log_capture("tileserver")

    tile_server._warn_if_cache_key_drifted()

    assert recorder.messages(logging.WARNING) == []


# ── path validation: the part that touches the filesystem ─────────────────

@pytest.mark.parametrize("target", [
    "/tiles/12/../../../../windows/win.ini",
    "/tiles/12/3245/../../../secret.txt",
    "/tiles/12/3245/..%2f..%2fsecret.txt",
    "/tiles/%2e%2e/%2e%2e/secret.txt",
    "/tiles/12/3245/1789.png/../../../../secret.txt",
    "/tiles/12/3245/..\\..\\secret.txt",
    "/tiles/12/3245/1789%00.png",
])
def test_tile_path_traversal_is_refused(server, fetches, target):
    """
    z/x/y become directory names under the cache root, so an unvalidated y of
    "../.." is a file-read primitive pointed at the user's disk. Percent-encoded
    forms are included because the handler unquotes before it validates — check
    the string that will be used, not the one that arrived.
    """
    status, _headers, _body = get(server, target)
    assert status == 400
    assert fetches.calls == []


@pytest.mark.parametrize("target", [
    "/tiles",
    "/tiles/",
    "/tiles/20/0/0.png",          # OSM stops at z19
    "/tiles/-1/0/0.png",
    "/tiles/5/32/0.png",          # x == 2**5, one past the last column
    "/tiles/5/0/32.png",
    "/tiles/5/-1/0.png",
    "/tiles/5/0/-1.png",
    "/tiles/5/1/1.jpg",
    "/tiles/5/1.5/1.png",
    "/tiles/5/1/1.png/extra",
    "/tiles/5/1_0/1.png",         # int("1_0") == 10; the regex must reject it
    "/tiles/5/%201/1.png",        # int(" 1") == 1, likewise — sent encoded
    "/tiles/5/+1/1.png",          # int("+1") == 1
])
def test_out_of_range_or_malformed_tiles_are_refused(server, fetches, target):
    status, _headers, _body = get(server, target)
    assert status == 400
    assert fetches.calls == []


def test_unicode_digits_do_not_count_as_digits():
    """`\\d` without re.ASCII matches ٣ and ３, and int() parses both."""
    assert tile_server.parse_tile("/tiles/5/١٢/3.png") is None
    assert tile_server.parse_tile("/tiles/5/１２/3.png") is None
    assert tile_server.parse_tile("/tiles/5/12/3.png") == (5, 12, 3)


def test_parse_tile_accepts_the_corners_of_the_grid():
    assert tile_server.parse_tile("/tiles/0/0/0.png") == (0, 0, 0)
    assert tile_server.parse_tile("/tiles/19/524287/524287.png") == (19, 524287, 524287)
    assert tile_server.parse_tile("/tiles/19/524288/0.png") is None


@pytest.mark.parametrize("target", [
    "/../secret.txt",
    "/..%2fsecret.txt",
    "/%2e%2e/secret.txt",
    "/..\\secret.txt",
    "/sub/../../secret.txt",
])
def test_static_traversal_is_refused(server, webroot, target):
    """
    404, not 400, and not the file. Same answer as "no such file" on purpose —
    a different status for "outside the root" would confirm to a prober that
    the path exists.
    """
    status, _headers, body = get(server, target)
    assert status == 404
    assert b"kh\xc3\xb4ng \xc4\x91\xc6\xb0\xe1\xbb\xa3c ph\xc3\xa9p" not in body


def test_static_path_rejects_escapes_directly(webroot):
    root = str(webroot)
    assert tile_server.static_path("/index.html", root) is not None
    assert tile_server.static_path("/", root) is not None
    assert tile_server.static_path("/../secret.txt", root) is None
    assert tile_server.static_path("/nope.html", root) is None
    assert tile_server.static_path("/index\x00.html", root) is None


def test_directory_falls_back_to_its_index(server):
    status, _headers, body = get(server, "/sub/")
    assert status == 200
    assert "thư mục con" in body.decode("utf-8")


# ── caching behaviour ─────────────────────────────────────────────────────

def test_cached_tile_is_served_from_disk_without_fetching(server, cache_dir, fetches):
    path = cached_file(7, 101, 58)
    path.parent.mkdir(parents=True)
    path.write_bytes(OTHER_PNG)

    status, headers, body = get(server, "/tiles/7/101/58.png")

    assert status == 200
    assert body == OTHER_PNG
    assert headers["Content-Type"] == "image/png"
    assert "max-age" in headers["Cache-Control"]
    assert fetches.calls == [], "ô đã có trong đệm mà vẫn tải lại"


def test_miss_fetches_once_then_serves_the_cache(server, cache_dir, fetches):
    first = get(server, "/tiles/9/412/233.png")
    second = get(server, "/tiles/9/412/233.png")

    assert first[0] == second[0] == 200
    assert first[2] == second[2] == TILE_PNG
    assert fetches.calls == [(9, 412, 233)], "ô thứ hai phải lấy từ đệm"
    assert cached_file(9, 412, 233).read_bytes() == TILE_PNG
    # The atomic write must not leave its scratch file behind.
    assert not list(cache_dir.rglob("*.part"))


def test_corrupt_cached_tile_is_replaced_rather_than_served(server, cache_dir, fetches):
    """
    A tile half-written by a process that died has the PNG signature and no
    IEND chunk. Serving it paints a torn image; keeping it means every later
    run paints the same torn image, because a cache hit never looks again.
    """
    path = cached_file(6, 51, 30)
    path.parent.mkdir(parents=True)
    path.write_bytes(TILE_PNG[: len(TILE_PNG) // 2])

    status, _headers, body = get(server, "/tiles/6/51/30.png")

    assert status == 200
    assert body == TILE_PNG
    assert fetches.calls == [(6, 51, 30)]
    assert path.read_bytes() == TILE_PNG


def test_empty_cached_tile_is_replaced(server, cache_dir, fetches):
    path = cached_file(3, 6, 3)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"")

    status, _headers, body = get(server, "/tiles/3/6/3.png")

    assert status == 200
    assert body == TILE_PNG
    assert fetches.calls == [(3, 6, 3)]


def test_unfetchable_tile_serves_a_blank_png_that_is_never_cached(
        server, cache_dir, fetches):
    """
    404 here makes the browser draw its broken-image glyph in a neat grid, and
    caching the placeholder would keep those squares blank long after the
    network came back — hence no-store on this response only.
    """
    fetches.body = None

    status, headers, body = get(server, "/tiles/8/200/120.png")

    assert status == 200
    assert body == tile_server._BLANK_PNG
    assert headers["Cache-Control"] == "no-store"
    assert not cached_file(8, 200, 120).exists()


def test_blank_placeholder_is_a_structurally_complete_png():
    """Ties the synthetic fixtures above to a real PNG's shape."""
    assert tile_server._looks_like_png(tile_server._BLANK_PNG)
    assert not tile_server._looks_like_png(tile_server._BLANK_PNG[:-4])
    assert not tile_server._looks_like_png(b"")
    assert not tile_server._looks_like_png(b"<html>404</html>")


def test_concurrent_requests_for_one_tile_leave_an_intact_file(
        server, cache_dir, fetches):
    """
    Leaflet opens six connections and this is a ThreadingHTTPServer, so two
    threads really can be storing the same tile at once. Sharing one ".part"
    name lets both truncate and interleave into it, and os.replace then
    publishes the blend — a corrupt PNG that every later run happily serves.
    """
    fetches.delay = 0.05
    results = []
    lock = threading.Lock()

    def hit():
        status, _headers, body = get(server, "/tiles/10/820/470.png")
        with lock:
            results.append((status, body))

    threads = [threading.Thread(target=hit) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)

    assert len(results) == 8
    assert all(status == 200 and body == TILE_PNG for status, body in results)
    assert cached_file(10, 820, 470).read_bytes() == TILE_PNG
    assert not list(cache_dir.rglob("*.part"))


def test_cache_write_failure_still_serves_the_tile(server, cache_dir, fetches,
                                                   monkeypatch):
    """A read-only profile directory must cost speed, never the map."""
    def _no_write(*_args, **_kwargs):
        raise OSError(13, "read-only")
    monkeypatch.setattr(tile_server.os, "makedirs", _no_write)

    status, _headers, body = get(server, "/tiles/4/12/7.png")

    assert status == 200
    assert body == TILE_PNG


# ── logging ───────────────────────────────────────────────────────────────

def test_requests_are_not_logged(server, log_capture):
    """
    One pan is several hundred requests. Logging them turns the app log into a
    tile access log with the events worth reading scrolled off the top.
    """
    recorder = log_capture("tileserver")
    for y in range(5):
        assert get(server, f"/tiles/5/10/{y}.png")[0] == 200
    assert get(server, "/")[0] == 200
    assert get(server, "/tiles/99/0/0.png")[0] == 400
    assert recorder.records == [], recorder.messages()


def test_fetch_failure_is_logged(monkeypatch, cache_dir, log_capture):
    """Failures are the one per-tile event that does get a line."""
    class Boom:
        def get(self, *_args, **_kwargs):
            raise ConnectionError("mạng hỏng")

    monkeypatch.setattr(core.tiles, "_get_session", Boom)
    recorder = log_capture("tileserver")

    assert tile_server._fetch(5, 1, 1) is None

    messages = recorder.messages(logging.WARNING)
    assert len(messages) == 1
    assert "5/1/1" in messages[0]


def test_repeated_fetch_failures_are_throttled(monkeypatch, cache_dir, log_capture):
    """
    Being offline fails every tile in the viewport; that is one event, not four
    hundred. The line reports the first failure and how many piled up behind
    the previous line — so this burst gets exactly one, and the count it prints
    is settled by the next line, thirty seconds later, if the trip is still bad.
    """
    class Dead:
        status_code = 502
        content = b""

        def get(self, *_args, **_kwargs):
            return self

    monkeypatch.setattr(core.tiles, "_get_session", Dead)
    recorder = log_capture("tileserver")

    for x in range(40):
        assert tile_server._fetch(5, x, 1) is None

    warnings = recorder.messages(logging.WARNING)
    assert len(warnings) == 1
    assert "5/0/1" in warnings[0]
    assert tile_server._fail_since_log == 39


def test_http_error_status_is_reported_as_a_failure(monkeypatch, cache_dir):
    class NotFound:
        status_code = 404
        content = b"nope"

        def get(self, *_args, **_kwargs):
            return self

    monkeypatch.setattr(core.tiles, "_get_session", NotFound)
    assert tile_server._fetch(5, 1, 1) is None
    assert tile_server.tile_bytes(5, 1, 1) is None


# ── the module-level singleton main.py uses ───────────────────────────────

def test_module_start_is_idempotent(cache_dir, webroot):
    try:
        first = tile_server.start(root=str(webroot))
        second = tile_server.start(root=str(webroot))
        assert first is second is tile_server.current()
        assert first.port > 0
        assert get(first, "/")[0] == 200
    finally:
        tile_server.stop()
    assert tile_server.current() is None
