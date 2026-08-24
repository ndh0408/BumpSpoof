"""BumpSpoof — entry point.

    py -3.13 main.py            # launch the app
    py -3.13 main.py --doctor   # print a system self-check and exit
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

#: Named mutex held for the lifetime of the GUI process. Two jobs: the Inno
#: Setup installer declares the same name as AppMutex (packaging/installer.iss)
#: to detect "BumpSpoof is running" before an upgrade, and main() uses it to
#: enforce a single instance — a second launch focuses the existing window and
#: exits. Keep the two strings identical.
APP_MUTEX_NAME = "BumpSpoof.SingleInstance.Mutex"

#: Kept at module scope on purpose: the handle must outlive _claim_app_mutex(),
#: otherwise Windows closes it and the installer sees no running instance.
_app_mutex_handle = None


def _claim_app_mutex() -> bool:
    """Create the installer-visible mutex.

    Returns True when another BumpSpoof already holds it. That is now a real
    single-instance lock, not just an installer signal: two windows would both
    write ~/.bumpspoof (settings, tours) and both pump positions into the same
    phone — two engines fighting over one device. Best effort: any failure to
    create the mutex lets startup proceed rather than blocking it.
    """
    global _app_mutex_handle
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        # CreateMutexW(NULL, FALSE, name): no ownership taken — the handle's
        # mere existence is the signal, for the installer and for us.
        _app_mutex_handle = kernel32.CreateMutexW(None, False, APP_MUTEX_NAME)
        _ERROR_ALREADY_EXISTS = 183
        return bool(_app_mutex_handle) and \
            kernel32.GetLastError() == _ERROR_ALREADY_EXISTS
    except Exception:
        _app_mutex_handle = None
        return False


def _focus_running_instance(version: str) -> None:
    """Bring the already-running window to the front; message box as fallback.

    FindWindowW needs the exact title, which carries the version — an instance
    left over from an older build (or the --tk window, which titles itself
    differently) will not be found, and then the message box explains instead.
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes
        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW(
            None, f"BumpSpoof {version} — Giả lập vị trí GPS")
        if hwnd:
            _SW_RESTORE = 9
            user32.ShowWindow(hwnd, _SW_RESTORE)
            user32.SetForegroundWindow(hwnd)
        else:
            _MB_ICONINFORMATION = 0x40
            user32.MessageBoxW(
                None, "BumpSpoof đang chạy rồi — chỉ mở được một cửa sổ.",
                "BumpSpoof", _MB_ICONINFORMATION)
    except Exception:
        pass


def main(argv=None) -> int:
    """Launch the desktop app (or run the doctor). Returns an exit code."""
    argv = sys.argv[1:] if argv is None else argv

    # Windows consoles default to a legacy code page that mangles Vietnamese
    # and emoji; force UTF-8 so --doctor output is readable.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except Exception:
            pass

    if "--doctor" in argv or "doctor" in argv:
        from core.diagnostics import main as doctor_main
        return doctor_main()
    if "--version" in argv or "-V" in argv:
        from core import __version__
        print(f"BumpSpoof {__version__}")
        return 0

    from core import __version__
    from core.logging_setup import setup_logging
    log = setup_logging()
    if _claim_app_mutex():
        log.info("BumpSpoof đã chạy — kéo cửa sổ cũ lên trước rồi thoát.")
        _focus_running_instance(__version__)
        return 0
    log.info("BumpSpoof %s khởi động (Python %s)", __version__,
             ".".join(map(str, sys.version_info[:3])))
    # Trim the tile cache once, at startup. Doing it per tile would cost more
    # than the download it saves; doing it nowhere — which is what happened
    # until now, since prune_cache() had no caller at all — lets the cache grow
    # for the life of the install.
    try:
        from core.tiles import prune_cache
        removed = prune_cache()
        if removed:
            log.info("Đã dọn %d ảnh bản đồ cũ khỏi cache", removed)
    except Exception:
        log.debug("Không dọn được cache ảnh bản đồ", exc_info=True)

    # Two front ends coexist during the migration. The web UI is the one the
    # new design targets; `--tk` still opens the CustomTkinter build, which is
    # kept working until the web one covers every screen.
    use_tk = "--tk" in argv or os.environ.get("BUMPSPOOF_UI") == "tk"
    try:
        if use_tk:
            from ui.app import BumpSpoofApp
            BumpSpoofApp().mainloop()
        else:
            return _run_web_ui(log, argv)
    except Exception:
        log.exception("Lỗi không bắt được ở vòng đời app")
        raise
    finally:
        log.info("BumpSpoof thoát")
    return 0


def _run_web_ui(log, argv) -> int:
    """
    Open the pywebview window.

    Everything WebView-related is imported *inside* this function. `--doctor`
    has to work on a machine with no GUI and no WebView2 runtime, and a
    top-level `import webview` would make a headless self-check fail at the
    import line — before it could report what was actually wrong.
    """
    try:
        import webview
    except ImportError:
        log.error("Thiếu pywebview")
        print("Thiếu pywebview. Cài bằng:\n"
              "    py -3.13 -m pip install pywebview\n"
              "Hoặc chạy giao diện cũ:  py -3.13 main.py --tk", file=sys.stderr)
        return 2

    # Cổng CDP cho kiểm thử tự động (điều khiển UI từ bên ngoài). Chỉ mở khi
    # đặt biến môi trường một cách chủ động — bản phát hành không bao giờ tự
    # mở cổng debug. Phải đi qua webview.settings vì pywebview tự đặt
    # AdditionalBrowserArguments, làm WebView2 bỏ qua biến môi trường
    # WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS của Microsoft.
    cdp_port = os.environ.get("BUMPSPOOF_CDP_PORT", "")
    if cdp_port.isdigit():
        webview.settings["REMOTE_DEBUGGING_PORT"] = int(cdp_port)
        log.warning("Cổng CDP đang mở tại 127.0.0.1:%s (chỉ dùng khi kiểm thử)",
                    cdp_port)

    import tile_server
    from ui_bridge import Api, UiBus

    index = os.path.join(tile_server.WEBUI_DIR, "index.html")
    if not os.path.exists(index):
        log.error("Không thấy %s", index)
        print(f"Thiếu giao diện web ({index}).", file=sys.stderr)
        return 2

    # The page is served over http://127.0.0.1 rather than opened as file://.
    # WebView2 gives every file:// document its own opaque origin, which breaks
    # ES-module imports between our own files — the UI is built out of them, so
    # a file:// window is a blank window. The same server hands Leaflet its
    # tiles out of the app's existing disk cache, which is why the map does not
    # re-download 80 MB the Tk build already has.
    server = tile_server.start()
    log.info("Tile server: %s", server.base_url)

    bus = UiBus()
    api = Api(bus)
    api.tile_url = server.tile_url          # the page asks for this at boot

    # 1600x1000 is the design artboard; the minimum is the point below which
    # the 78 + 368 columns stop leaving a usable map.
    window = webview.create_window(
        f"BumpSpoof {__import__('core').__version__} — Giả lập vị trí GPS",
        url=server.base_url,
        js_api=api,
        width=1600, height=1000,
        min_size=(1280, 800),
        frameless=True,
        easy_drag=False,       # only the CSS titlebar is a drag region
        background_color="#0A0C0F",
        text_select=False,
    )
    api.attach(window)
    bus.attach(window)

    def _on_closing() -> bool:
        # Returning True lets the close proceed. The teardown is bounded
        # inside shutdown(), so a wedged phone cannot make the window
        # unclosable — it just exits without having cleared the fake location,
        # and says so in the log.
        api.shutdown()
        return True

    window.events.closing += _on_closing

    debug = "--debug" in argv
    log.info("Mở cửa sổ WebView2 (debug=%s)", debug)
    try:
        webview.start(debug=debug)
    finally:
        # The server holds a listening socket and a thread pool; leaving it
        # running keeps the process alive after the window is gone.
        server.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
