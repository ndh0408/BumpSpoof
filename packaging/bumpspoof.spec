# PyInstaller spec for BumpSpoof — build a one-folder Windows app.
#
#   py -3.13 -m PyInstaller packaging/bumpspoof.spec --noconfirm
#
# Two front ends ship in one exe during the migration:
#   - pywebview + WebView2 (default): the web UI, plain files under webui/
#   - customtkinter/tkintermapview (legacy, behind `--tk`)
# tkintermapview and PIL are ALSO load-bearing for the web build — tile_server.py
# imports core.tiles, which imports both at module scope — so dropping them here
# would break the default UI, not just the legacy one.
# pymobiledevice3 and the collected GUI packages ship data files and rely on
# dynamic imports, so we collect them wholesale rather than chase hidden imports
# one by one.

from PyInstaller.utils.hooks import collect_all

datas, binaries, hiddenimports = [], [], []
for pkg in ("customtkinter", "tkintermapview", "pymobiledevice3", "pytun_pmd3",
            "PIL", "webview"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

# The web UI is data, not code: index.html, app.css, app.js, screens/, vendor/
# (Leaflet) and fonts/ must all reach dist/BumpSpoof/_internal/webui.
# tile_server.WEBUI_DIR resolves next to its own module, which in a frozen
# build is exactly that _internal directory, so source and destination agree.
datas += [("../webui", "webui")]

# The companion APK rides core/resources/android (see core/resources.py);
# frozen builds must ship it too or auto-install silently degrades.
datas += [("../core/resources/android", "core/resources/android")]

# pymobiledevice3 pulls these dynamically depending on the transport in use.
hiddenimports += [
    "pymobiledevice3.remote.userspace_tunnel",
    "pymobiledevice3.remote.tunnel_service",
    "pymobiledevice3.services.dvt.instruments.location_simulation",
    "pymobiledevice3.services.simulate_location",
]

# pywebview picks its Windows backend by module name at runtime, so static
# analysis never sees these imports. winforms is the window layer, edgechromium
# the WebView2 glue, and pythonnet/clr_loader sit underneath both (their
# runtime DLLs come in through pyinstaller-hooks-contrib once the modules are
# named here).
hiddenimports += [
    "webview.platforms.winforms",
    "webview.platforms.edgechromium",
    "clr",
    "clr_loader",
    "pythonnet",
]

a = Analysis(
    ["../main.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["pytest", "ruff", "_pytest"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="BumpSpoof",
    debug=False,
    strip=False,
    upx=False,
    console=False,          # GUI app — no console window
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="BumpSpoof",
)
