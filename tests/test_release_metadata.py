"""Guard the version/identity facts that are duplicated outside Python.

`core.__version__` is the single source of truth. pyproject.toml reads it
dynamically (`[tool.setuptools.dynamic] version = {attr = "core.__version__"}`),
but the Inno Setup script cannot import Python, so `#define AppVersion` there is a
hand-maintained copy. These tests exist so that drift fails CI instead of shipping
an installer whose Add/Remove Programs entry disagrees with the app's About box.
"""

import os
import re

import pytest

import core

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTALLER_ISS = os.path.join(REPO_ROOT, "packaging", "installer.iss")
BUMPSPOOF_SPEC = os.path.join(REPO_ROOT, "packaging", "bumpspoof.spec")
MAIN_PY = os.path.join(REPO_ROOT, "main.py")


def _read(path):
    if not os.path.exists(path):
        pytest.skip(f"{os.path.relpath(path, REPO_ROOT)} not present in this checkout")
    # Inno scripts are UTF-8 (this one has Vietnamese strings in [Icons]/[Tasks]).
    with open(path, encoding="utf-8") as fh:
        return fh.read()


@pytest.fixture(scope="module")
def iss_text():
    return _read(INSTALLER_ISS)


@pytest.fixture(scope="module")
def spec_text():
    return _read(BUMPSPOOF_SPEC)


def _define(text, name):
    m = re.search(r'^\s*#define\s+' + name + r'\s+"([^"]*)"', text, re.MULTILINE)
    assert m, f'installer.iss has no #define {name} "..."'
    return m.group(1)


def test_core_version_is_a_release_version():
    """The source of truth itself must look like a version, not a placeholder."""
    assert re.fullmatch(r"\d+\.\d+(\.\d+)?([.\-+][0-9A-Za-z.\-+]+)?", core.__version__), (
        f"core.__version__ = {core.__version__!r} is not a usable release version"
    )


def test_installer_version_matches_core_version(iss_text):
    """packaging/installer.iss #define AppVersion must equal core.__version__."""
    iss_version = _define(iss_text, "AppVersion")
    assert iss_version == core.__version__, (
        f"version drift: packaging/installer.iss says {iss_version!r} but "
        f"core/__init__.py says {core.__version__!r}. core/__init__.py is the single "
        f"source of truth — update the #define AppVersion line to match."
    )


def test_installer_version_line_points_at_the_source_of_truth(iss_text):
    """The #define must carry the note telling the next editor where truth lives."""
    head = iss_text.split("#define AppVersion", 1)[0]
    assert "core/__init__.py" in head, (
        "packaging/installer.iss must document, above #define AppVersion, that the "
        "value mirrors core/__init__.py"
    )


def test_installer_appid_is_a_real_guid(iss_text):
    """AppId ties upgrades to the installed copy; it has to be a valid GUID.

    The original value was {{C0FFEE00-B00B-4B00-9E55-BUMPSP00F001} — U, M, P and S
    are not hex digits, so Windows had no stable identity to upgrade.
    """
    m = re.search(r"^\s*AppId\s*=\s*\{\{(.+?)\}\s*$", iss_text, re.MULTILINE)
    assert m, "installer.iss has no AppId={{...} line"
    guid = m.group(1)
    assert re.fullmatch(
        r"[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}", guid
    ), f"AppId {guid!r} is not a valid GUID (hex digits and dashes only)"


def test_installer_does_not_demand_admin(iss_text):
    """README §2 promises no Administrator; Inno defaults to admin unless told."""
    assert re.search(r"^\s*PrivilegesRequired\s*=\s*lowest\s*$", iss_text, re.MULTILINE), (
        "installer.iss must set PrivilegesRequired=lowest — Inno's default is 'admin', "
        "which contradicts the README's 'không cần quyền Administrator'"
    )


def test_spec_bundles_the_web_ui(spec_text):
    """The default UI is plain files under webui/; a spec without that datas
    entry builds an exe that dies at startup with 'Không thấy .../webui/index.html'.
    An earlier revision of the spec had exactly this hole."""
    assert re.search(
        r'datas\s*\+=\s*\[\(\s*"\.\./webui"\s*,\s*"webui"\s*\)\]', spec_text
    ), 'bumpspoof.spec must ship the web UI: datas += [("../webui", "webui")]'
    # The tree the entry points at must actually contain the entry point —
    # bundling an empty directory would pass the regex and still ship no UI.
    assert os.path.isfile(os.path.join(REPO_ROOT, "webui", "index.html")), (
        "webui/index.html missing — the datas entry would bundle nothing"
    )


def test_spec_ships_the_webview_backend(spec_text):
    """pywebview loads its Windows backend by module name at runtime; without
    these hiddenimports the frozen app opens no window at all."""
    for mod in ("webview.platforms.winforms", "webview.platforms.edgechromium"):
        assert mod in spec_text, (
            f"bumpspoof.spec must list {mod} in hiddenimports — pywebview "
            f"resolves it dynamically, so PyInstaller cannot discover it"
        )


def test_spec_collects_wintun_data_needed_by_remote_pairing(spec_text):
    """pytun_pmd3 imports wintun.dll even when userspace tunneling is selected."""
    assert '"pytun_pmd3"' in spec_text, (
        "bumpspoof.spec must collect pytun_pmd3 so wintun/bin/*/wintun.dll ships"
    )


def test_native_window_is_frameless_when_the_web_ui_draws_its_own_titlebar():
    """Keeping both frames produces duplicate Windows and in-app title bars."""
    main_src = _read(MAIN_PY)
    assert re.search(r"create_window\([\s\S]*?frameless\s*=\s*True", main_src)
    assert re.search(r"create_window\([\s\S]*?easy_drag\s*=\s*False", main_src)


def test_installer_checks_webview2_runtime(iss_text):
    """The web UI cannot open a window without the WebView2 Evergreen runtime.
    The installer must at least detect its absence — silently installing an app
    that starts and shows nothing is the worst first-run experience there is."""
    assert re.search(
        r"EdgeUpdate\\Clients", iss_text
    ), "installer.iss must query the EdgeUpdate\\Clients registry key for WebView2"
    assert "F3017226-FE2A-4295-8BDF-00C3A9A7E4C5" in iss_text, (
        "installer.iss must check the WebView2 Evergreen runtime GUID"
    )
    assert "DownloadTemporaryFile" in iss_text, (
        "installer.iss should offer to download the WebView2 bootstrapper"
    )


def test_installer_app_mutex_matches_the_one_the_app_creates(iss_text):
    """AppMutex is only useful if the running app actually creates that mutex."""
    iss_mutex = _define(iss_text, "AppMutexName")
    assert re.search(r"^\s*AppMutex\s*=\s*\{#AppMutexName\}\s*$", iss_text, re.MULTILINE), (
        "installer.iss must set AppMutex={#AppMutexName}"
    )
    main_src = _read(MAIN_PY)
    m = re.search(r'^APP_MUTEX_NAME\s*=\s*"([^"]+)"', main_src, re.MULTILINE)
    assert m, "main.py must define APP_MUTEX_NAME"
    assert m.group(1) == iss_mutex, (
        f"mutex name drift: main.py says {m.group(1)!r}, installer.iss says {iss_mutex!r}. "
        f"If they differ the installer can never detect a running BumpSpoof."
    )
