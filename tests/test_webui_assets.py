"""
The web UI's files, checked as data rather than trusted.

There is no bundler and no JS test runner in this project, so nothing else
would notice a screen module that forgot its `id`, a stylesheet referencing a
token nobody defines, an icon call naming a glyph that is not in the sprite, or
a font file that failed to download. Each of those renders as "the app looks
broken" with no error anywhere — the class of failure that is expensive
precisely because it is silent.

These are static checks: they parse and grep, they do not execute JavaScript.
That is enough to catch every failure listed above, and it runs on a machine
with no Node and no display.
"""

from __future__ import annotations

import pathlib
import re

import pytest

pytestmark = pytest.mark.unit

ROOT = pathlib.Path(__file__).resolve().parent.parent
WEBUI = ROOT / "webui"
SCREENS = WEBUI / "screens"


def _read(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8")


def _strip_comments(js: str) -> str:
    """Remove /* */ and // comments so greps do not match prose."""
    js = re.sub(r"/\*.*?\*/", "", js, flags=re.S)
    return re.sub(r"^\s*//.*$", "", js, flags=re.M)


# ── the files exist at all ───────────────────────────────────────────────────

REQUIRED = [
    "index.html",
    "app.css",
    "app.js",
    "icons.js",
    "fonts.css",
    "screens/_contract.js",
]


@pytest.mark.parametrize("name", REQUIRED)
def test_required_file_exists(name):
    assert (WEBUI / name).is_file(), f"webui/{name} thiếu"


def test_fonts_are_on_disk():
    """
    The design names Inter and JetBrains Mono. They must be bundled, because
    the app runs with no network — a missing woff2 silently falls back to a
    system font and the whole layout shifts.
    """
    fonts = sorted((WEBUI / "fonts").glob("*.woff2"))
    assert fonts, "webui/fonts trống — chạy lại bước tải font"
    families = {f.name.split("-")[0] for f in fonts}
    assert "Inter" in families
    assert "JetBrainsMono" in families
    # Vietnamese is the app's language; without that subset every accented
    # character falls back to a different font mid-word.
    assert any("vietnamese" in f.name for f in fonts), \
        "thiếu subset tiếng Việt"


def test_font_face_rules_point_at_files_that_exist():
    css = _read(WEBUI / "fonts.css")
    refs = re.findall(r"url\('\./fonts/([^']+)'\)", css)
    assert refs, "fonts.css không khai báo @font-face nào"
    missing = [r for r in refs if not (WEBUI / "fonts" / r).is_file()]
    assert not missing, f"@font-face trỏ tới file không có: {missing}"


# ── no network at runtime ────────────────────────────────────────────────────

@pytest.mark.parametrize("name", ["index.html", "app.css", "app.js", "icons.js",
                                  "fonts.css"])
def test_no_remote_urls(name):
    """
    The app must work with no internet. A CDN link that works on the dev
    machine is a blank stylesheet on a user's — and this project explicitly
    vendored Leaflet and the fonts to avoid exactly that.
    """
    text = _read(WEBUI / name)
    remote = re.findall(r"https?://[^\s\"'()]+", text)
    allowed = ("http://www.w3.org/",)          # SVG/XML namespaces, not fetched
    offenders = [u for u in remote if not u.startswith(allowed)]
    assert not offenders, f"{name} tham chiếu URL ngoài: {offenders}"


def test_no_tailwind_anywhere():
    """The design was exported as Tailwind classes; those are a reference for
    numbers, never a dependency."""
    for path in WEBUI.rglob("*"):
        if path.suffix not in (".html", ".css", ".js") or "vendor" in path.parts:
            continue
        text = _read(path).lower()
        assert "cdn.tailwindcss.com" not in text, f"{path.name} nạp Tailwind CDN"


# ── CSS tokens ───────────────────────────────────────────────────────────────

def test_every_css_variable_used_is_defined():
    """
    A `var(--typo)` renders as nothing — no error, no warning, just an
    unstyled element that looks like a layout bug.
    """
    css = _read(WEBUI / "app.css")
    defined = set(re.findall(r"^\s*(--[a-z0-9-]+)\s*:", css, re.M))
    used = set(re.findall(r"var\((--[a-z0-9-]+)", css))
    # --fill is set from JS on the slider; it is used with a fallback.
    used.discard("--fill")
    missing = sorted(used - defined)
    assert not missing, f"token dùng nhưng chưa định nghĩa: {missing}"


def test_pen_design_tokens_are_all_present():
    """
    These names and values come from the .pen document's own variable table.
    If the design changes one, this fails and points at the drift instead of
    letting the two quietly diverge.
    """
    expected = {
        "--bg-root": "#0a0c0f", "--bg-panel": "#111419", "--bg-elev": "#171b22",
        "--bg-elev-2": "#1e242d", "--border": "#272e39", "--border-soft": "#1c222b",
        "--text": "#e9edf3", "--text-dim": "#97a1b0", "--text-faint": "#67707e",
        "--accent": "#5b8cff", "--accent-soft": "#1b2540", "--live": "#35d07f",
        "--live-soft": "#11291e", "--route": "#ffb454", "--danger": "#ff5c5c",
        "--warn": "#ffc53d", "--cyan": "#4fc3f7", "--map-water": "#0b1017",
        "--map-land": "#182029",
    }
    css = _read(WEBUI / "app.css")
    for token, value in expected.items():
        pattern = rf"{re.escape(token)}\s*:\s*{re.escape(value)}\s*;"
        assert re.search(pattern, css, re.I), \
            f"{token} phải bằng {value} (theo bảng biến trong .pen)"


def test_the_fifteen_components_exist():
    """The design defines exactly fifteen reusable components; each must have
    a class here or a screen will reach for one that does not exist."""
    css = _read(WEBUI / "app.css")
    for cls in (".btn", ".icon-btn", ".rail-item", ".segment", ".chip",
                ".switch", ".slider", ".input", ".select", ".section-label",
                ".check-row", ".place-row", ".waypoint-row", ".tour-card",
                ".metric"):
        assert re.search(rf"^{re.escape(cls)}[\s,{{]", css, re.M), \
            f"thiếu component {cls}"


def test_shell_geometry_matches_the_artboard():
    """78 + 368 + 1154 = 1600, and 46 + 876 + 78 = 1000. The design artboard is
    exactly 1600x1000; these four numbers are the frame."""
    css = _read(WEBUI / "app.css")
    for token, value in (("--h-titlebar", "46px"), ("--w-rail", "78px"),
                         ("--w-panel", "368px"), ("--h-actionbar", "78px")):
        assert re.search(rf"{token}\s*:\s*{value}\s*;", css), \
            f"{token} phải là {value}"


# ── icons ────────────────────────────────────────────────────────────────────

def _sprite_body() -> str:
    """
    The ICONS object literal, sliced out of the module.

    Anchored on the declaration and the first line that closes it at column
    zero, rather than on a comment that happened to follow it — the first
    version of this helper keyed off a docstring and broke the moment icons
    were added above it.
    """
    js = _read(WEBUI / "icons.js")
    start = js.index("const ICONS = {")
    end = js.index("\n};", start)
    return js[start:end]


def _sprite_names() -> set[str]:
    return set(re.findall(r"^\s+'?([a-zA-Z][a-zA-Z0-9-]*)'?\s*:",
                          _sprite_body(), re.M))


def test_sprite_is_not_empty():
    assert len(_sprite_names()) >= 20


def test_every_icon_call_names_a_real_glyph():
    """
    `icon('typo')` logs to a console nobody reads and renders nothing. Every
    literal name passed to icon() must exist in the sprite.
    """
    names = _sprite_names()
    offenders = []
    for path in list(WEBUI.glob("*.js")) + list(SCREENS.glob("*.js")):
        js = _strip_comments(_read(path))
        for m in re.finditer(r"\bicon\(\s*'([^']+)'", js):
            if m.group(1) not in names:
                offenders.append(f"{path.name}: icon('{m.group(1)}')")
    assert not offenders, f"gọi icon không có trong sprite: {offenders}"


def test_every_use_href_in_html_names_a_real_glyph():
    names = _sprite_names()
    html = _read(WEBUI / "index.html")
    refs = re.findall(r'<use\s+href="#i-([^"]+)"', html)
    assert refs, "index.html không dùng icon nào — sprite chắc chưa nối"
    missing = sorted({r for r in refs if r not in names})
    assert not missing, f"index.html tham chiếu icon không có: {missing}"


def test_sprite_paths_are_wellformed_svg():
    """A stray quote in a path attribute breaks the whole sprite, not one icon,
    because they are concatenated into a single innerHTML."""
    body = _sprite_body()
    for name, markup in re.findall(r"^\s+'?([a-zA-Z][\w-]*)'?\s*:\s*\n?\s*'([^']*)'",
                                   body, re.M):
        assert markup.count("<") == markup.count(">"), f"{name}: thẻ lệch"
        # Every attribute value is double-quoted, so an odd count means one is
        # unterminated — which breaks the whole concatenated sprite, not just
        # this glyph.
        assert markup.count('"') % 2 == 0, f"{name}: dấu nháy lệch"


# ── screen modules ───────────────────────────────────────────────────────────

def _declared_screen_ids() -> list[str]:
    """
    Screen ids the shell will import — SCREENS + EXTRA_SCREENS in app.js.

    Derived from the shell rather than from a directory listing: an earlier
    version globbed webui/screens/*.js, which made every test below vacuously
    green while zero screens existed — exactly the silent failure this suite
    exists to prevent.
    """
    js = _read(WEBUI / "app.js")
    block = js[js.index("const SCREENS = ["):js.index("const ALL_SCREENS")]
    ids = re.findall(r"\bid:\s*'([a-z-]+)'", block)
    assert ids, "không đọc được SCREENS/EXTRA_SCREENS trong app.js"
    return ids


def _screen_files() -> list[pathlib.Path]:
    return [SCREENS / f"{sid}.js" for sid in _declared_screen_ids()]


def test_every_declared_screen_has_a_module():
    """
    app.js runs `import('./screens/<id>.js')` for each declared screen; a
    missing file renders as an error card in the panel, not as a test failure
    anywhere else. This is the existence check the directory-glob version of
    this suite silently skipped.
    """
    missing = [sid for sid in _declared_screen_ids()
               if not (SCREENS / f"{sid}.js").is_file()]
    assert not missing, f"webui/screens/ thiếu màn: {missing}"


def test_screen_modules_declare_the_contract():
    """
    Each screen must default-export an object with an `id` and a `mount`.
    The shell warns on a mismatched id at runtime; here it fails the build.
    """
    for path in _screen_files():
        js = _strip_comments(_read(path))
        assert "export default" in js, f"{path.name}: không có export default"
        m = re.search(r"\bid\s*:\s*'([a-z-]+)'", js)
        assert m, f"{path.name}: không khai báo id"
        assert m.group(1) == path.stem, \
            f"{path.name}: id='{m.group(1)}' không khớp tên file"
        assert re.search(r"\bmount\s*[(:]", js), f"{path.name}: thiếu mount()"


def test_screen_modules_only_call_api_methods_that_exist():
    """
    A call to a method the bridge does not have surfaces in JS as an opaque
    rejected promise — indistinguishable from "the backend is down". Catch it
    statically instead.
    """
    import ui_bridge

    available = {n for n in dir(ui_bridge.Api) if not n.startswith("_")}
    offenders = []
    for path in _screen_files() + [WEBUI / "app.js"]:
        js = _strip_comments(_read(path))
        for m in re.finditer(r"(?:ctx\.call|callData|call)\(\s*'([a-z_][a-z0-9_]*)'",
                             js):
            if m.group(1) not in available:
                offenders.append(f"{path.name}: {m.group(1)}()")
    assert not offenders, (
        "gọi Api không tồn tại: " + ", ".join(sorted(set(offenders))))


def test_screen_modules_use_ctx_on_not_raw_bus():
    """
    `ctx.on` releases the subscription at unmount; a raw `bus.on` does not, so
    the screen keeps redrawing a panel the user has navigated away from.
    """
    offenders = []
    for path in _screen_files():
        js = _strip_comments(_read(path))
        if re.search(r"\bbus\.on\(", js):
            offenders.append(path.name)
    assert not offenders, f"dùng bus.on trực tiếp thay vì ctx.on: {offenders}"


def test_screen_modules_only_use_classes_that_exist():
    """A class that app.css never defines renders unstyled — which looks like a
    layout bug rather than a typo."""
    css = _read(WEBUI / "app.css")
    defined = set(re.findall(r"\.([a-z][a-z0-9_-]*)", css))
    # Leaflet supplies its own, and these are set by JS on elements we own.
    defined |= {"leaflet", "hidden", "is-fullscreen"}
    offenders = []
    for path in _screen_files():
        js = _strip_comments(_read(path))
        for m in re.finditer(r'class="([^"]+)"', js):
            for cls in m.group(1).split():
                if cls.startswith("${") or cls.startswith("leaflet"):
                    continue
                if cls not in defined:
                    offenders.append(f"{path.name}: .{cls}")
    assert not offenders, (
        "class không có trong app.css: " + ", ".join(sorted(set(offenders))[:12]))


# ── the shell itself ─────────────────────────────────────────────────────────

def test_index_html_has_the_shell_regions():
    html = _read(WEBUI / "index.html")
    for marker in ('class="app"', 'class="titlebar"', 'id="rail"',
                   'class="panel"', 'id="panel-body"', 'id="map"',
                   'class="actionbar"'):
        assert marker in html, f"index.html thiếu {marker}"


def test_index_html_loads_app_js_as_a_module():
    html = _read(WEBUI / "index.html")
    assert re.search(r'<script\s+type="module"\s+src="\./app\.js"', html), \
        "app.js phải được nạp dưới dạng ES module"


def test_engine_states_in_the_ui_match_the_python_enum():
    """
    The action bar enables buttons by engine state name. If Python grows a
    state the UI does not know, every button silently falls back to the idle
    layout — Stop disabled while a trip is running.
    """
    from core.models import EngineState

    js = _read(WEBUI / "app.js")
    block = js[js.index("const RUN_UI = {"):js.index("function applyEngineState")]
    known = set(re.findall(r"^\s+([a-z]+):\s*\{", block, re.M))
    expected = {s.value for s in EngineState}
    assert expected <= known, f"UI thiếu trạng thái: {sorted(expected - known)}"
    assert known <= expected, f"UI có trạng thái lạ: {sorted(known - expected)}"


# ── the boot sequence ────────────────────────────────────────────────────────

def test_boot_waits_for_the_pywebview_bridge():
    """
    Regression for a bug that made the entire app inert without erroring.

    pywebview injects `window.pywebview.api` *after* the document loads and
    announces it with a `pywebviewready` event. A boot() that runs on
    DOMContentLoaded therefore finds no backend, falls through to the mock, and
    the app renders perfectly while doing nothing at all.

    It hid well: the mock's `get_version()` returns the same '2.0.0' the real
    bridge does, so the titlebar looked right and the bridge looked proven.
    What actually exposed it was the map never mounting — `get_boot_state` has
    no mock, returned null, and the mount was skipped.
    """
    js = _strip_comments(_read(WEBUI / "app.js"))
    assert "pywebviewready" in js, (
        "app.js phải chờ sự kiện pywebviewready trước khi gọi Api")
    assert re.search(r"await\s+waitForBackend\s*\(", js), (
        "boot() phải await waitForBackend() trước lời gọi Api đầu tiên")

    # The wait must come BEFORE the first backend call, or it is decoration.
    boot = js[js.index("async function boot()"):]
    wait_at = boot.index("waitForBackend")
    first_call = min(
        (boot.index(m) for m in ("callData('get_boot_state'", "call('get_version'")
         if m in boot),
        default=len(boot))
    assert wait_at < first_call, (
        "waitForBackend() phải đứng TRƯỚC lời gọi Api đầu tiên trong boot()")


def test_boot_gives_up_waiting_rather_than_hanging():
    """
    Opened in a plain browser for design review, `pywebviewready` never fires.
    Waiting forever would mean a blank window instead of the mock shell that
    review needs.
    """
    js = _strip_comments(_read(WEBUI / "app.js"))
    fn = js[js.index("function waitForBackend"):]
    fn = fn[:fn.index("\n}")]
    assert "setTimeout" in fn, "waitForBackend() phải có thời hạn"
    assert re.search(r"timeoutMs\s*=\s*\d+", fn), \
        "thời hạn phải là tham số có mặc định rõ ràng"


def test_map_is_mounted_from_the_url_python_supplies():
    """
    The tile server binds port 0, so its port differs every run. The page must
    take the URL from `get_boot_state`, never hardcode one.
    """
    js = _strip_comments(_read(WEBUI / "app.js"))
    assert "mountMap(boot.tile_url)" in js, \
        "app.js phải nạp bản đồ bằng tile_url do Python cung cấp"
    assert not re.search(r"127\.0\.0\.1:\d+", js), \
        "app.js không được ghi cứng cổng tile server"


def test_tile_url_reaches_the_page_through_boot_state():
    """The Python side of the same contract."""
    import ui_bridge

    src = pathlib.Path(ROOT / "ui_bridge.py").read_text(encoding="utf-8")
    boot = src[src.index("def get_boot_state"):]
    boot = boot[:boot.index("\n    @api_method")]
    assert '"tile_url"' in boot, \
        "get_boot_state phải trả tile_url cho trang"
    assert hasattr(ui_bridge.Api(ui_bridge.UiBus()), "tile_url")
