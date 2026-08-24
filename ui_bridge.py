"""
ui_bridge.py — the one seam between the web UI and the Python core.

Two directions, two mechanisms, and they are deliberately different:

  **UI → Python** is `Api`. pywebview exposes every public method of this
  object as `window.pywebview.api.<name>(...)` returning a JS Promise. Each
  method is a thin adapter: validate what came in from JavaScript, call the
  existing `core/` function, return JSON. No business logic lives here — if a
  method starts computing something, that computation belongs in `core/`.

  **Python → UI** is `UiBus`. The engine runs on its own thread and cannot
  touch the WebView any more safely than it could touch Tk, so pushes go on a
  queue and one pump thread drains it into `window.evaluate_js(...)`. This is
  the same shape as `ui/dispatcher.py` and exists for the same reason; the
  only change is that the far side is a JS event bus instead of a Tk callback.

Nothing in `core/` is imported at module scope beyond the cheap parts. In
particular `webview` is NOT imported here at all — `main.py --doctor` has to
run on a machine with no GUI, and an import at the top of this module would
put a WebView2 dependency in the middle of a headless self-check.
"""

from __future__ import annotations

import json
import queue
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from core import __version__
from core.errors import BumpSpoofError, user_message_for
from core.logging_setup import get_logger

log = get_logger("bridge")

Coord = Tuple[float, float]

#: How long the pump waits for new work before re-checking whether it should
#: still be running. Short enough that shutdown is prompt, long enough that an
#: idle app is not spinning.
_PUMP_POLL = 0.2

#: Position fixes arrive up to 8/second. The WebView redraws far slower than
#: that, and every `evaluate_js` crosses a process boundary — so fixes are
#: coalesced the way `UiDispatcher.post_latest` coalesces them, keeping only
#: the newest pending value per key.
_COALESCED = frozenset({"fix", "progress"})


class UiBus:
    """
    Pushes events from any Python thread into the page's `window.bus`.

    The queue is the whole point: `evaluate_js` must be called from the thread
    that owns the window, and the engine thread is not it.
    """

    def __init__(self) -> None:
        self._queue: "queue.Queue[Optional[Tuple[str, Any]]]" = queue.Queue()
        self._latest: Dict[str, Any] = {}
        self._lock = threading.Lock()
        self._window = None
        self._thread: Optional[threading.Thread] = None
        self._running = False

    # ── lifecycle ────────────────────────────────────────────────────────────

    def attach(self, window) -> None:
        """Bind to a pywebview window and start pumping."""
        self._window = window
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(
            target=self._pump, name="bumpspoof-uibus", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 2.0) -> None:
        if not self._running:
            return
        self._running = False
        self._queue.put(None)                  # wake the pump immediately
        thread, self._thread = self._thread, None
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)
        self._window = None

    @property
    def running(self) -> bool:
        return self._running

    # ── emitting (safe from any thread) ──────────────────────────────────────

    def emit(self, event: str, payload: Any = None) -> None:
        if not self._running:
            return
        if event in _COALESCED:
            # Replace rather than enqueue: a backlog of stale positions is
            # work the UI would render and immediately discard.
            with self._lock:
                fresh = event not in self._latest
                self._latest[event] = payload
            if fresh:
                self._queue.put((event, _COALESCE_MARK))
            return
        self._queue.put((event, payload))

    # Convenience wrappers, so call sites read as intent rather than strings.

    def fix(self, payload: dict) -> None:
        self.emit("fix", payload)

    def progress(self, payload: dict) -> None:
        self.emit("progress", payload)

    def state(self, name: str, detail: str = "") -> None:
        self.emit("state", {"state": name, "detail": detail})

    def toast(self, text: str, kind: str = "info") -> None:
        self.emit("toast", {"text": text, "kind": kind})

    def device(self, payload: Optional[dict]) -> None:
        self.emit("device", payload)

    # ── the pump (owns the window) ───────────────────────────────────────────

    def _pump(self) -> None:
        while self._running:
            try:
                item = self._queue.get(timeout=_PUMP_POLL)
            except queue.Empty:
                continue
            if item is None:
                break
            event, payload = item
            if payload is _COALESCE_MARK:
                with self._lock:
                    payload = self._latest.pop(event, None)
            self._deliver(event, payload)

    def _deliver(self, event: str, payload: Any) -> None:
        window = self._window
        if window is None:
            return
        # json.dumps twice: once to build the payload, once to make the whole
        # thing a JS string literal we can safely concatenate. Interpolating
        # raw text into evaluate_js is how a place name containing a quote —
        # and Vietnamese place data is full of punctuation — becomes a syntax
        # error inside the page.
        script = (
            "window.bus && window.bus.emit("
            f"{json.dumps(event)}, JSON.parse({json.dumps(json.dumps(payload))}))"
        )
        try:
            window.evaluate_js(script)
        except Exception:
            # The window is usually just gone (user closed it mid-run). Worth
            # a debug line, never worth killing the engine thread that emitted.
            log.debug("Không đẩy được sự kiện %r tới giao diện", event,
                      exc_info=True)


class _CoalesceMark:
    """Sentinel: 'the real payload is in _latest'."""

    def __repr__(self) -> str:          # pragma: no cover - debugging aid
        return "<coalesce>"


_COALESCE_MARK = _CoalesceMark()


# ── error plumbing ───────────────────────────────────────────────────────────


def _fail(exc: BaseException) -> dict:
    """
    Turn any exception into something the page can render.

    The UI never sees a traceback: it gets the Vietnamese sentence the error
    carries (or a generic one), while the detail goes to the log. This is the
    same split `core/errors.py` defines for the Tk UI, kept identical so both
    front ends stay consistent while they coexist.
    """
    if isinstance(exc, BumpSpoofError):
        log.warning("Api lỗi: %s", exc.detail or exc)
    else:
        log.exception("Api lỗi không lường trước")
    return {
        "ok": False,
        "error": user_message_for(exc),
        "kind": type(exc).__name__,
    }


def api_method(fn: Callable) -> Callable:
    """
    Wrap an Api method so it can never propagate an exception into pywebview.

    An exception crossing that boundary surfaces in JS as an opaque rejection
    with no message, which is indistinguishable from "the bridge is broken".
    Every method therefore returns either its value or `{ok: False, error}`.
    """

    def wrapper(self, *args, **kwargs):
        try:
            return fn(self, *args, **kwargs)
        except BaseException as exc:      # noqa: BLE001 - boundary, by design
            return _fail(exc)

    wrapper.__name__ = fn.__name__
    wrapper.__doc__ = fn.__doc__
    wrapper.__wrapped__ = fn
    return wrapper


def ok(payload: Any = None, **extra) -> dict:
    """Uniform success envelope, so the JS side has one shape to check."""
    out = {"ok": True}
    if payload is not None:
        out["data"] = payload
    out.update(extra)
    return out


# ── coordinate validation ────────────────────────────────────────────────────


def _coords_from(raw: Any) -> List[Coord]:
    """
    Coerce whatever JavaScript sent into a clean waypoint list.

    Everything crossing this boundary is untrusted in the ordinary sense —
    not malicious, but shaped by whatever the page happened to hold, including
    `null`s from a half-built list and strings from an input box. The engine
    would raise deep inside a worker thread on any of it, so it is rejected
    here where the error can still name the offending entry.
    """
    from core.models import Coordinate

    if not isinstance(raw, (list, tuple)):
        raise BumpSpoofError(
            f"waypoints không phải danh sách: {type(raw).__name__}",
            user_message="Danh sách điểm không hợp lệ.")
    out: List[Coord] = []
    for i, item in enumerate(raw):
        try:
            if isinstance(item, dict):
                coord = Coordinate(item["lat"], item["lon"])
            else:
                coord = Coordinate(item[0], item[1])
        except Exception as exc:
            raise BumpSpoofError(
                f"điểm #{i + 1} không hợp lệ: {item!r} ({exc})",
                user_message=f"Điểm thứ {i + 1} trên tuyến không hợp lệ.",
            ) from exc
        out.append(coord.as_tuple())
    return out


# ── the API surface JavaScript sees ──────────────────────────────────────────


class Api:
    """
    Every method here becomes `window.pywebview.api.<name>()` in the page.

    The rule this class lives by: **adapt, never compute.** A method may
    validate its arguments, call into `core/`, and reshape the result into
    JSON — nothing else. The moment one starts deciding *what* should happen,
    that decision belongs in `core/` where the 446 existing tests can reach it.

    Long work (snapping a 320-waypoint route takes minutes, an iOS tunnel takes
    seconds) runs on a worker thread and reports back through `UiBus`, because
    a blocking call here freezes the WebView exactly as it would freeze Tk.
    """

    def __init__(self, bus: UiBus) -> None:
        self.bus = bus
        self._window = None
        self._maximized = False

        # Live objects. Guarded by _lock because the UI thread reads them
        # while worker threads write them — the same handover ui/app.py needs.
        self._lock = threading.RLock()
        self._engine = None
        self._transport = None
        self._stopping = False
        self._closing = False
        self._start_thread: Optional[threading.Thread] = None
        self._start_cancel = threading.Event()
        self._run_context: Optional[dict] = None
        self._last_fix: Optional[dict] = None
        self._checkpoint_at = 0.0
        self._checkpoint_lock = threading.Lock()

        # Current editing state the screens share.
        self._waypoints: List[Coord] = []
        self._snap = None                 # last SnapResult
        # Persisted settings, not the bare defaults: the app should reopen the
        # way the user left it, and `load_settings` falls back per key so a
        # file written by an older build is still usable.
        self._settings: Dict[str, Any] = load_settings()

        # Snapping is the one long job the user can start twice by accident
        # (the button stays live while it runs), so it gets its own handle and
        # cancel flag rather than relying on the button's disabled state.
        self._snap_thread: Optional[threading.Thread] = None
        self._snap_cancel = False

        self._ios = None                  # built lazily: importing
        self._android = None              # pymobiledevice3 costs ~1s

        #: Where the page should point Leaflet. main.py fills this in once the
        #: tile server has picked a port; the page reads it from get_boot_state
        #: rather than guessing, because the port is different every run.
        self.tile_url = ""


    # ── wiring ───────────────────────────────────────────────────────────────

    def attach(self, window) -> None:
        self._window = window

    # ── app ──────────────────────────────────────────────────────────────────

    @api_method
    def get_version(self) -> str:
        return __version__

    @api_method
    def get_boot_state(self) -> dict:
        """Everything the page needs on first paint, in one round trip."""
        from core import places, storage, tours

        with self._lock:
            engine_state = self._engine.state.value if self._engine else "idle"
        checkpoint = storage.load_run_checkpoint()
        resume = None
        if checkpoint:
            progress = checkpoint.get("progress") or {}
            resume = {
                "mode": checkpoint.get("mode", "route"),
                "journey": bool(checkpoint.get("journey")),
                "updated_at": checkpoint.get("updated_at", 0),
                "pct": progress.get("pct", 0),
                "traveled_m": progress.get("traveled_m", 0),
                "last_fix": checkpoint.get("last_fix"),
            }
        selected = self._settings.get("device")
        device_state = None
        if isinstance(selected, dict):
            device_state = {
                "name": selected.get("name", "thiết bị"),
                "meta": _device_meta(selected),
                "state": "busy" if selected.get("link") == "wifi" else "ready",
            }
        return ok({
            "version": __version__,
            "engine": engine_state,
            "tile_url": self.tile_url,
            "settings": self._settings,
            "waypoints": self._waypoints,
            "resume": resume,
            "device": device_state,
            "counts": {
                "places": len(places.VN_PLACES),
                "tours": len(tours.BUILTIN_TOURS),
                "regions": {r: len(places.places_in(r)) for r in places.REGIONS},
            },
        })

    @api_method
    def open_logs(self) -> dict:
        from core import logging_setup

        opened = logging_setup.open_log_dir()
        return ok({"opened": opened, "dir": logging_setup.log_dir()})

    # ── window ───────────────────────────────────────────────────────────────

    @api_method
    def window_minimize(self) -> dict:
        if self._window:
            self._window.minimize()
        return ok()

    @api_method
    def window_toggle_max(self) -> dict:
        # maximize/restore, NOT toggle_fullscreen: fullscreen hides the taskbar
        # and swallows the window chrome, which is not what a titlebar □ means
        # on Windows. pywebview exposes no "is maximized" flag, so the toggle
        # state lives here; Win+Up/Down can desync it, in which case the next
        # click corrects course rather than fullscreening.
        if self._window:
            if self._maximized:
                self._window.restore()
            else:
                self._window.maximize()
            self._maximized = not self._maximized
        return ok()

    @api_method
    def window_close(self) -> dict:
        self.shutdown()
        if self._window:
            self._window.destroy()
        return ok()

    # ── settings ─────────────────────────────────────────────────────────────

    @api_method
    def get_settings(self) -> dict:
        return ok(dict(self._settings))

    @api_method
    def set_settings(self, patch: dict) -> dict:
        """
        Merge a partial settings update and persist it.

        Unknown keys are rejected rather than stored: a typo'd key that saves
        silently is a setting the user believes they changed and did not.
        """
        if not isinstance(patch, dict):
            raise BumpSpoofError("patch không phải object",
                                 user_message="Cài đặt không hợp lệ.")
        unknown = sorted(set(patch) - set(DEFAULT_SETTINGS))
        if unknown:
            raise BumpSpoofError(
                f"khoá cài đặt lạ: {unknown}",
                user_message=f"Không có cài đặt tên {unknown[0]!r}.")
        with self._lock:
            self._settings.update(patch)
            snapshot = dict(self._settings)
            engine = self._engine
        _save_settings(snapshot)

        # Speed, noise and dwell are live controls: the design shows them
        # changing a running trip, not queued until the next one.
        if engine is not None:
            if "speed_kmh" in patch:
                engine.speed_ms = max(0.1, float(patch["speed_kmh"])) / 3.6
            if "noise_m" in patch:
                engine.noise.sigma_m = float(patch["noise_m"])
            if "rest_s" in patch:
                engine.rest_seconds = float(patch["rest_s"])
            if "free_speed_kmh" in patch:
                engine.walk_speed = max(0.1, float(patch["free_speed_kmh"])) / 3.6
            if "loop" in patch:
                engine.loop = bool(patch["loop"])
            if "pingpong" in patch:
                engine.pingpong = bool(patch["pingpong"])
            if ("stay_minutes" in patch or "stay_tick_s" in patch
                    or "stay_enabled" in patch):
                _apply_stay_profile(engine, self._settings)
        # Android fallback policy applies to the live link too.
        transport = None
        with self._lock:
            transport = self._transport
        if (transport is not None and "android_fallback_policy" in patch
                and hasattr(transport, "fallback_policy")):
            try:
                transport.fallback_policy = str(patch["android_fallback_policy"])
            except Exception:
                pass
        return ok(snapshot)

    @api_method
    def reset_settings(self) -> dict:
        with self._lock:
            self._settings = dict(DEFAULT_SETTINGS)
            snapshot = dict(self._settings)
        _save_settings(snapshot)
        return ok(snapshot)

    # ── data & caches ────────────────────────────────────────────────────────

    @api_method
    def cache_stats(self) -> dict:
        import os

        from core import route_cache, storage, tiles

        def _count(path: str) -> int:
            try:
                return sum(len(f) for _r, _d, f in os.walk(path))
            except OSError:
                return 0

        return ok({
            "tiles": {"files": _count(tiles.CACHE_DIR),
                      "mb": round(tiles.cache_size_mb(), 1)},
            "routes": {"files": _count(route_cache.CACHE_DIR),
                       "mb": round(route_cache.size_mb(), 1)
                       if hasattr(route_cache, "size_mb") else None},
            "dir": storage.APP_DIR,
        })

    @api_method
    def clear_cache(self, which: str) -> dict:
        """Purge one cache. `which` is 'tiles' or 'routes'."""
        import shutil

        from core import route_cache, tiles

        target = {"tiles": tiles.CACHE_DIR, "routes": route_cache.CACHE_DIR}.get(which)
        if target is None:
            raise BumpSpoofError(f"cache lạ: {which!r}",
                                 user_message="Không có bộ đệm đó.")
        shutil.rmtree(target, ignore_errors=True)
        log.info("Đã xoá đệm %s (%s)", which, target)
        return ok({"cleared": which})

    @api_method
    def clear_all_data(self) -> dict:
        """Delete only BumpSpoof-owned data after the UI's two-step confirm."""
        import os
        import shutil

        from core import route_cache, storage, tiles

        with self._lock:
            if self._engine is not None and self._engine.running:
                raise BumpSpoofError(
                    "đang chạy",
                    user_message="Dừng chuyến đi trước khi xoá dữ liệu.")
        removed = 0
        for path in (storage.TOURS_FILE, storage.FAVS_FILE,
                     storage.DEVICES_FILE, storage.RUN_FILE, _settings_path()):
            try:
                os.unlink(path)
                removed += 1
            except FileNotFoundError:
                pass
        for path in (route_cache.CACHE_DIR, tiles.CACHE_DIR):
            if os.path.isdir(path):
                shutil.rmtree(path, ignore_errors=True)
                removed += 1
        with self._lock:
            self._settings = dict(DEFAULT_SETTINGS)
            self._waypoints = []
            self._snap = None
            self._run_context = None
            self._last_fix = None
            self._ios = self._android = None
            snapshot = dict(self._settings)
        log.info("Đã xoá toàn bộ dữ liệu BumpSpoof (%d mục)", removed)
        return ok({"removed": removed, "settings": snapshot})

    @api_method
    def open_data_dir(self) -> dict:
        import os
        import subprocess
        import sys

        from core import storage

        os.makedirs(storage.APP_DIR, exist_ok=True)
        try:
            if sys.platform.startswith("win"):
                os.startfile(storage.APP_DIR)          # noqa: S606 - OS shell open
            elif sys.platform == "darwin":
                subprocess.Popen(["open", storage.APP_DIR])
            else:
                subprocess.Popen(["xdg-open", storage.APP_DIR])
        except Exception as exc:
            log.warning("Không mở được thư mục dữ liệu", exc_info=True)
            return ok({"opened": False, "dir": storage.APP_DIR,
                       "why": type(exc).__name__})
        return ok({"opened": True, "dir": storage.APP_DIR})

    # ── library: places, tours, favourites ───────────────────────────────────

    @api_method
    def list_places(self, region: str = "", query: str = "",
                    limit: int = 200) -> dict:
        from core import places

        names = places.places_in(region) if region else list(places.VN_PLACES)
        needle = (query or "").strip().casefold()
        if needle:
            names = [n for n in names if needle in n.casefold()]
        out = []
        for name in names[: max(1, int(limit))]:
            info = places.VN_PLACE_INFO.get(name)
            if not info:
                continue
            lat, lon, kind, province, area, note = info
            out.append({"name": name, "lat": lat, "lon": lon, "kind": kind,
                        "province": province, "region": area, "note": note})
        return ok({"places": out, "total": len(names)})

    @api_method
    def region_counts(self) -> dict:
        from core import places

        return ok({"all": len(places.VN_PLACES),
                   **{r: len(places.places_in(r)) for r in places.REGIONS}})

    @api_method
    def search_place(self, query: str) -> dict:
        """Free-text lookup. Local dataset first, Nominatim only if it misses."""
        from core import places

        needle = (query or "").strip()
        if not needle:
            return ok({"results": []})
        fold = needle.casefold()
        local = [
            {"name": n, "lat": i[0], "lon": i[1], "meta": f"{i[3]} · {i[5]}",
             "source": "local"}
            for n, i in places.VN_PLACE_INFO.items() if fold in n.casefold()
        ][:8]
        if local:
            return ok({"results": local})
        remote = [{"name": name, "lat": lat, "lon": lon, "meta": "Nominatim",
                   "source": "nominatim"}
                  for lat, lon, name in places.geocode(needle)]
        return ok({"results": remote})

    @api_method
    def list_tours(self) -> dict:
        from core import storage, tours

        builtin = [{"name": n, "points": len(tours.get_tour(n) or []),
                    "builtin": True} for n in tours.tour_names()]
        saved = []
        for name in storage.list_tours():
            entry = storage.load_tour(name)
            if entry:
                saved.append({"name": name, "points": len(entry["waypoints"]),
                              "builtin": False})
        return ok({"builtin": builtin, "saved": saved})

    @api_method
    def list_favourites(self) -> dict:
        from core import storage

        return ok({"favourites": [{"name": n, "lat": c[0], "lon": c[1]}
                                  for n, c in storage.list_favorites().items()]})

    @api_method
    def save_favourite(self, name: str, lat: float, lon: float) -> dict:
        from core import storage
        from core.models import Coordinate

        coord = Coordinate(lat, lon)
        clean = (name or "").strip() or f"{coord.lat:.4f}, {coord.lon:.4f}"
        storage.save_favorite(clean, coord.as_tuple())
        return ok({"name": clean})

    @api_method
    def delete_favourite(self, name: str) -> dict:
        from core import storage

        storage.delete_favorite(name)
        return ok({"name": name})

    # ── route editing ────────────────────────────────────────────────────────

    @api_method
    def get_route(self) -> dict:
        with self._lock:
            pts = list(self._waypoints)
            snap = self._snap
        return ok(_route_payload(pts, snap))

    @api_method
    def set_waypoints(self, waypoints: Any) -> dict:
        pts = _coords_from(waypoints)
        with self._lock:
            self._waypoints = pts
            self._snap = None          # geometry is stale the moment points move
        return ok(_route_payload(pts, None))

    @api_method
    def add_waypoint(self, lat: float, lon: float, index: int = -1) -> dict:
        from core.models import Coordinate

        coord = Coordinate(lat, lon).as_tuple()
        with self._lock:
            if index is None or index < 0 or index >= len(self._waypoints):
                self._waypoints.append(coord)
            else:
                self._waypoints.insert(int(index), coord)
            pts, self._snap = list(self._waypoints), None
        return ok(_route_payload(pts, None))

    @api_method
    def remove_waypoint(self, index: int) -> dict:
        with self._lock:
            if not 0 <= int(index) < len(self._waypoints):
                raise BumpSpoofError(
                    f"index {index} ngoài phạm vi {len(self._waypoints)}",
                    user_message="Điểm đó không còn trên tuyến.")
            self._waypoints.pop(int(index))
            pts, self._snap = list(self._waypoints), None
        return ok(_route_payload(pts, None))

    @api_method
    def move_waypoint(self, frm: int, to: int) -> dict:
        """Drag-reorder. The design draws a grip handle on every waypoint row."""
        with self._lock:
            n = len(self._waypoints)
            if not (0 <= int(frm) < n and 0 <= int(to) < n):
                raise BumpSpoofError(f"move {frm}->{to} ngoài phạm vi {n}",
                                     user_message="Không đổi được thứ tự điểm.")
            item = self._waypoints.pop(int(frm))
            self._waypoints.insert(int(to), item)
            pts, self._snap = list(self._waypoints), None
        return ok(_route_payload(pts, None))

    @api_method
    def move_waypoint_coord(self, index: int, lat: float, lon: float) -> dict:
        """
        Kéo một điểm trên bản đồ tới toạ độ mới (giữ nguyên số điểm).

        Geometry snap bị vô hiệu ngay tại đây; màn Tuyến tự bám đường lại
        (debounce theo chữ ký tuyến) sau khi drag kết thúc.
        """
        from core.models import Coordinate

        coord = Coordinate(lat, lon).as_tuple()
        with self._lock:
            i = int(index)
            if not 0 <= i < len(self._waypoints):
                raise BumpSpoofError(
                    f"index {index} ngoài phạm vi {len(self._waypoints)}",
                    user_message="Điểm đó không còn trên tuyến.")
            self._waypoints[i] = coord
            pts, self._snap = list(self._waypoints), None
        return ok(_route_payload(pts, None))

    @api_method
    def clear_route(self) -> dict:
        with self._lock:
            self._waypoints = []
            self._snap = None
        return ok(_route_payload([], None))

    @api_method
    def parse_coords(self, text: str) -> dict:
        """
        Read pasted text into waypoints.

        Deliberately forgiving about surrounding words — people paste rows
        copied out of a spreadsheet or a chat message, and the coordinates are
        the only part worth keeping.
        """
        import re

        pat = re.compile(r"(-?\d+(?:[.,]\d+)?)[\s,;]+(-?\d+(?:[.,]\d+)?)")
        found: List[Coord] = []
        for line in (text or "").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            m = pat.search(line)
            if not m:
                continue
            try:
                lat = float(m.group(1).replace(",", "."))
                lon = float(m.group(2).replace(",", "."))
            except ValueError:
                continue
            if -90 <= lat <= 90 and -180 <= lon <= 180:
                found.append((lat, lon))
        return ok({"points": found, "count": len(found)})

    # ── tours ────────────────────────────────────────────────────────────────

    @api_method
    def load_tour(self, name: str) -> dict:
        from core import storage, tours

        builtin = tours.get_tour(name)
        if builtin is not None:
            pts, settings = [tuple(p) for p in builtin], {}
        else:
            entry = storage.load_tour(name)
            if not entry:
                raise BumpSpoofError(f"tour {name!r} không có",
                                     user_message=f"Không tìm thấy tour “{name}”.")
            pts, settings = entry["waypoints"], entry.get("settings", {})
        with self._lock:
            self._waypoints = list(pts)
            self._snap = None
            for key in ("speed_kmh", "noise_m", "rest_s", "loop", "pingpong",
                        "snap", "snap_profile", "terrain"):
                if key in settings:
                    self._settings[key] = settings[key]
            snapshot = dict(self._settings)
        return ok({**_route_payload(pts, None), "settings": snapshot,
                   "name": name, "builtin": builtin is not None})

    @api_method
    def save_tour(self, name: str) -> dict:
        from core import storage

        clean = (name or "").strip()
        if not clean:
            raise BumpSpoofError("tên tour rỗng",
                                 user_message="Nhập tên tour trước khi lưu.")
        with self._lock:
            pts, settings = list(self._waypoints), dict(self._settings)
        if len(pts) < 2:
            raise BumpSpoofError(f"chỉ có {len(pts)} điểm",
                                 user_message="Cần ít nhất 2 điểm để lưu tour.")
        storage.save_tour(clean, pts, settings)
        return ok({"name": clean, "points": len(pts)})

    @api_method
    def delete_tour(self, name: str) -> dict:
        from core import storage, tours

        if tours.get_tour(name) is not None:
            raise BumpSpoofError("tuyến dựng sẵn",
                                 user_message="Không xoá được tuyến dựng sẵn.")
        storage.delete_tour(name)
        return ok({"name": name})

    # ── import / export ──────────────────────────────────────────────────────

    @api_method
    def import_route(self) -> dict:
        """Open a file dialog and read GPX/KML/CSV into the current route."""
        from core import routefile

        path = self._pick_open_file(
            "Nhập tuyến",
            ("Tuyến GPX/KML/CSV (*.gpx;*.kml;*.csv)", "Tất cả (*.*)"))
        if not path:
            return ok({"cancelled": True})
        pts = routefile.load_route_checked(path)
        if not pts:
            raise BumpSpoofError(
                f"{path}: không có toạ độ",
                user_message="File mở được nhưng không có toạ độ hợp lệ nào.")
        with self._lock:
            self._waypoints.extend(pts)
            merged, self._snap = list(self._waypoints), None
        import os
        return ok({**_route_payload(merged, None),
                   "imported": len(pts), "file": os.path.basename(path)})

    @api_method
    def export_route(self, fmt: str = "gpx") -> dict:
        from core import routefile

        with self._lock:
            pts = list(self._waypoints)
        if not pts:
            raise BumpSpoofError("tuyến rỗng",
                                 user_message="Chưa có tuyến để xuất.")
        ext = (fmt or "gpx").lower().lstrip(".")
        if ext not in ("gpx", "kml", "csv"):
            raise BumpSpoofError(f"định dạng lạ: {fmt!r}",
                                 user_message="Chỉ xuất được GPX, KML hoặc CSV.")
        path = self._pick_save_file("Xuất tuyến", f"bumpspoof.{ext}")
        if not path:
            return ok({"cancelled": True})
        routefile.save_route(path, pts, "BumpSpoof")
        return ok({"file": path, "points": len(pts)})

    def _pick_open_file(self, title: str, filters) -> Optional[str]:
        if self._window is None:
            return None
        import webview                      # local: keeps --doctor headless

        result = self._window.create_file_dialog(
            webview.OPEN_DIALOG, allow_multiple=False, file_types=tuple(filters))
        return result[0] if result else None

    def _pick_save_file(self, title: str, suggested: str) -> Optional[str]:
        if self._window is None:
            return None
        import webview

        result = self._window.create_file_dialog(
            webview.SAVE_DIALOG, save_filename=suggested)
        if not result:
            return None
        return result if isinstance(result, str) else result[0]

    # ── snapping (long-running, so it reports through the bus) ───────────────

    @api_method
    def snap_route(self, profile: str = "") -> dict:
        """
        Start road-snapping on a worker thread. Progress arrives as events.

        A 320-waypoint tour is 319 sequential HTTP requests — minutes of work.
        Doing it inside the Api call would block the WebView for that whole
        time with a frozen window, which is exactly the failure the Tk build
        had before its own worker existed.
        """
        with self._lock:
            pts = list(self._waypoints)
            prof = profile or self._settings.get("snap_profile", "driving")
            if self._snap_thread and self._snap_thread.is_alive():
                raise BumpSpoofError("đang snap rồi",
                                     user_message="Đang tìm đường, chờ một chút.")
            self._snap_cancel = False
        if len(pts) < 2:
            raise BumpSpoofError("cần >= 2 điểm",
                                 user_message="Cần ít nhất 2 điểm để bám đường.")
        thread = threading.Thread(target=self._snap_worker, args=(pts, prof),
                                  name="bumpspoof-snap", daemon=True)
        with self._lock:
            self._snap_thread = thread
        thread.start()
        return ok({"started": True, "legs": len(pts) - 1})

    @api_method
    def cancel_snap(self) -> dict:
        with self._lock:
            self._snap_cancel = True
        return ok()

    def _snap_worker(self, pts: List[Coord], profile: str) -> None:
        from core.route import snap_road

        def progress(done: int, total: int) -> None:
            self.bus.emit("snap", {"done": done, "total": total,
                                   "pct": int(done / max(1, total) * 100)})

        def cancelled() -> bool:
            with self._lock:
                return self._snap_cancel or self._closing

        try:
            result = snap_road(pts, profile, on_progress=progress,
                               should_cancel=cancelled,
                               osrm_host=str(self._settings.get("osrm_host") or ""),
                               fallback=bool(self._settings.get("osrm_fallback", True)),
                               timeout=float(self._settings.get("leg_timeout_s", 12.0)))
        except Exception as exc:
            log.exception("Snap thất bại")
            self.bus.emit("snap", {"done": 0, "total": 0, "failed": True})
            self.bus.toast(user_message_for(exc), "danger")
            return
        if result.cancelled:
            self.bus.emit("snap", {"cancelled": True})
            return
        with self._lock:
            self._snap = result
        self.bus.emit("snapped", _route_payload(pts, result))
        if result.sea_legs:
            self.bus.toast(
                f"{result.sea_legs} chặng vượt biển: OSRM không có đường, "
                "đã vẽ tuyến tàu.", "warn")
        if not result.ok:
            self.bus.toast(result.summary(), "warn")

    # ── devices ──────────────────────────────────────────────────────────────

    def _ios_transport(self):
        if self._ios is None:
            from core.transport.ios import IOSTransport
            self._ios = IOSTransport()
        return self._ios

    def _android_transport(self):
        if self._android is None:
            from core.transport.android_adb import AndroidTransport
            self._android = AndroidTransport()
        return self._android

    @api_method
    def list_devices(self, platform: str = "ios", link: str = "usb") -> dict:
        """
        Enumerate what is reachable. Runs on the caller's thread on purpose:
        adb and usbmux answer in well under a second, and the page wants the
        list before it paints. WiFi discovery is the slow one and has its own
        method.
        """
        if platform == "android":
            rows = self._android_transport().list_devices_detailed()
            return ok({"devices": [{"id": r["serial"], "name": r["label"],
                                    "platform": "android", "link": "usb"}
                                   for r in rows]})
        if link == "wifi":
            return ok({"devices": [], "hint": "Dùng scan_wifi() cho WiFi."})
        info = self._ios_transport().probe_device()
        if not info or not info.get("version"):
            return ok({"devices": [],
                       "hint": (info or {}).get("error", "Không thấy iPhone qua USB.")})
        return ok({"devices": [{
            "id": info.get("udid", ""), "name": info.get("name", "iPhone"),
            "platform": "ios", "link": "usb", "os": info.get("version", ""),
        }]})

    @api_method
    def scan_wifi(self, deep: bool = False) -> dict:
        """Start mDNS (and optionally a /24 sweep) on a worker thread."""
        threading.Thread(target=self._scan_wifi_worker, args=(bool(deep),),
                         name="bumpspoof-wifiscan", daemon=True).start()
        return ok({"started": True, "deep": bool(deep)})

    def _scan_wifi_worker(self, deep: bool) -> None:
        from core.transport import ios_wifi
        from core import storage

        if not ios_wifi.tls_psk_supported():
            self.bus.toast(ios_wifi.python_hint().splitlines()[0], "danger")
            self.bus.emit("wifi", {"devices": [], "done": True})
            return
        last_wifi = storage.last_wifi()
        last_phone = storage.last_device()
        remembered = []
        if last_wifi and last_phone:
            remembered = [{
                "id": last_phone[0],
                "name": last_wifi.get("name") or last_phone[1].get("name") or "iPhone",
                "os": last_phone[1].get("version", ""),
                "ip": last_wifi["ip"], "port": int(last_wifi["port"]),
                "ports": list(last_wifi.get("ports") or [last_wifi["port"]]),
                "method": "nhớ", "platform": "ios", "link": "wifi",
                "remembered": True, "reachable": None,
            }]
        self.bus.emit("wifi", {"scanning": True, "deep": deep,
                                "devices": remembered})
        try:
            result = ios_wifi.discover_sync(timeout=6.0, deep_scan=deep)
            if (not result.devices and not deep and last_phone
                    and self._settings.get("deep_scan", True)):
                self.bus.toast(
                    "Không thấy iPhone đã nhớ qua mDNS — tự quét sâu mạng LAN.",
                    "warn")
                result = ios_wifi.discover_sync(timeout=6.0, deep_scan=True)
        except Exception as exc:
            log.exception("Quét WiFi lỗi")
            self.bus.toast(user_message_for(exc), "danger")
            self.bus.emit("wifi", {"devices": [], "done": True})
            return
        udid = last_phone[0] if last_phone else ""
        version = last_phone[1].get("version", "") if last_phone else ""
        self.bus.emit("wifi", {
            "devices": [{"id": d.udid or udid or d.ip, "name": d.name or "iPhone",
                         "os": version,
                         "ip": d.ip, "port": d.port, "ports": list(d.ports or []),
                         "method": d.method, "platform": "ios", "link": "wifi",
                         "remembered": False, "reachable": True}
                        for d in result.devices],
            "note": result.explain(), "done": True,
        })

    @api_method
    def enable_wifi_pairing(self) -> dict:
        """Flip the phone's EnableWifiConnections flag — only works over USB."""
        threading.Thread(target=self._enable_wifi_worker,
                         name="bumpspoof-wifipair", daemon=True).start()
        return ok({"started": True})

    def _enable_wifi_worker(self) -> None:
        res = self._ios_transport().enable_wifi_pairing()
        if res.get("ok"):
            name = res.get("name", "iPhone")
            self.bus.toast(f"Đã bật WiFi cho {name}. Rút cáp được rồi.", "live")
        else:
            self.bus.toast(res.get("error", "iPhone không xác nhận bật WiFi."),
                           "danger")
        self.bus.emit("wifi-pairing", res)

    @api_method
    def select_device(self, device: dict) -> dict:
        """Remember which device later start_* calls should target."""
        if not isinstance(device, dict):
            raise BumpSpoofError("device không phải object",
                                 user_message="Thiết bị không hợp lệ.")
        with self._lock:
            self._settings["device"] = device
            snapshot = dict(self._settings)
        _save_settings(snapshot)
        self.bus.device({
            "name": device.get("name", "thiết bị"),
            "meta": _device_meta(device), "state": "ready",
        })
        return ok(device)

    @api_method
    def test_device_connection(self) -> dict:
        """Open the selected transport now, without starting a route."""
        with self._lock:
            starting = self._start_thread is not None and self._start_thread.is_alive()
            if starting or (self._engine is not None and self._engine.running):
                raise BumpSpoofError("engine đang bận",
                                     user_message="Dừng chuyến hiện tại trước khi kiểm tra.")
            settings = dict(self._settings)
        if not settings.get("device"):
            raise BumpSpoofError("chưa chọn thiết bị",
                                 user_message="Chọn thiết bị trước khi kiểm tra.")
        threading.Thread(target=self._test_device_worker, args=(settings,),
                         name="bumpspoof-device-test", daemon=True).start()
        return ok({"started": True})

    def _test_device_worker(self, settings: dict) -> None:
        transport = self._build_transport(settings)
        device = settings.get("device") or {}
        attempts = 3 if device.get("link") == "wifi" else 1
        error = ""
        # Android: tự thiết lập TRƯỚC khi thử nối — cài Companion, cấp quyền
        # vị trí + mock qua adb, mở app. Người dùng chỉ bấm một nút.
        if device.get("platform") == "android":
            self.bus.toast("Đang tự thiết lập máy Android (Companion + quyền)…",
                           "info")
            try:
                ready = transport.ensure_ready()
            except Exception:
                log.exception("ensure_ready lỗi")
                ready = {"ok": False, "notes": []}
            for note in ready.get("notes") or []:
                self.bus.toast(note, "warn")
        for attempt in range(1, attempts + 1):
            try:
                if transport.connect():
                    status = transport.status() or "Kết nối dùng được."
                    self.bus.emit("device-test", {"ok": True, "status": status})
                    self.bus.device({
                        "name": device.get("name", "thiết bị"),
                        "meta": _device_meta(device), "state": "ready",
                    })
                    self.bus.toast(f"Kết nối dùng được: {status}", "live")
                    self._close_transport(transport, False)
                    return
                error = transport.status() or "Kết nối thất bại."
            except Exception as exc:
                error = user_message_for(exc)
            self._close_transport(transport, False)
            if attempt < attempts:
                time.sleep(float(attempt))
        self.bus.emit("device-test", {"ok": False, "error": error})
        self.bus.device({
            "name": device.get("name", "thiết bị"),
            "meta": error, "state": "error",
        })
        self.bus.toast(error, "danger")

    @api_method
    def android_modes(self) -> dict:
        """
        Which of the three Android delivery paths this device can use.

        The design shows all three with a live verdict each, so the probe has
        to report per-mode rather than just "connected".
        """
        transport = self._android_transport()
        with self._lock:
            device = self._settings.get("device") or {}
        serial = device.get("id") if device.get("platform") == "android" else None
        transport.device_serial = serial
        modes = []
        try:
            companion = transport._companion_installed()
        except Exception:
            companion = False
        modes.append({"id": "companion", "name": "Companion APK",
                      "available": bool(companion),
                      "note": "Đã cài" if companion else "Không thấy gói — bỏ qua"})
        try:
            emu = transport._try_emu()
        except Exception:
            emu = False
        modes.append({"id": "emu", "name": "Console giả lập (adb emu geo fix)",
                      "available": bool(emu),
                      "note": "Dùng được" if emu
                              else "Không có console — không phải giả lập QEMU"})
        modes.append({"id": "cmd", "name": "cmd location (Android 10+)",
                      "available": True,
                      "note": "Chạy được trên máy thật; vị trí mang cờ mock"})
        return ok({"modes": modes, "serial": serial,
                   "fallback_policy": self._settings.get(
                       "android_fallback_policy", "warn")})

    # ── structured transport status + stay telemetry ────────────────────────

    @api_method
    def transport_status(self) -> dict:
        """
        One honest snapshot for the device screen and the HUD.

        Merges engine telemetry (hold timer, fix counters, reconnect state)
        with the active link's structured backend status, so UI, Doctor and
        logs all read the same shape instead of private fields or parsing
        status strings.
        """
        with self._lock:
            engine = self._engine
            transport = self._transport
        backend = None
        if transport is not None and hasattr(transport, "backend_status"):
            try:
                backend = transport.backend_status()
            except Exception:
                log.debug("backend_status lỗi", exc_info=True)
        if engine is not None:
            try:
                tel = engine.telemetry()
            except Exception:
                tel = {}
        else:
            tel = {"state": "idle"}
        return ok({"backend": backend, "telemetry": tel})

    # ── companion install flow ──────────────────────────────────────────────

    @api_method
    def companion_install(self) -> dict:
        """Cài/cài lại Companion APK đi kèm trên máy Android đang chọn."""
        with self._lock:
            device = self._settings.get("device") or {}
        if device.get("platform") != "android":
            raise BumpSpoofError(
                "thiết bị không phải Android",
                user_message="Chọn máy Android trước khi cài Companion.")
        transport = self._android_transport()
        transport.device_serial = device.get("id") or None
        installed = bool(transport._auto_install_companion())   # noqa: SLF001
        version = transport.read_companion_version()
        note = transport.auto_install_note
        self.bus.toast(note, "live" if installed else "danger")
        return ok({"installed": installed, "version": version, "note": note})

    @api_method
    def companion_check(self) -> dict:
        """Companion đã cài chưa, phiên bản nào, kỳ vọng giao thức nào."""
        from core.transport.android_adb import (
            AndroidTransport,
            COMPANION_PROTOCOL,
        )

        with self._lock:
            device = self._settings.get("device") or {}
        transport = self._android_transport()
        transport.device_serial = (
            device.get("id") if device.get("platform") == "android" else None)
        installed = transport._companion_installed()
        version = transport.read_companion_version() if installed else ""
        detail = {
            "installed": bool(installed),
            "version": version,
            "expected_protocol": COMPANION_PROTOCOL,
            "pkg": AndroidTransport.COMPANION_PKG,
        }
        if not installed:
            detail["note"] = "Chưa cài Companion — bấm 'Cài Companion' để tự cài."
        elif not version:
            detail["note"] = "Đã cài nhưng không đọc được phiên bản."
        else:
            detail["note"] = f"Đã cài Companion {version}."
        return ok(detail)

    @api_method
    def open_developer_options(self) -> dict:
        """Mở Developer Options trên máy Android qua intent chuẩn."""
        with self._lock:
            device = self._settings.get("device") or {}
        if device.get("platform") != "android":
            raise BumpSpoofError(
                "thiết bị không phải Android",
                user_message="Chọn máy Android trước.")
        transport = self._android_transport()
        transport.device_serial = device.get("id") or None
        opened = bool(transport.open_developer_options())
        if not opened:
            self.bus.toast("ROM không mở được Developer Options tự động — "
                           "mở tay: Cài đặt › Giới thiệu điện thoại › "
                           "bấm 7 lần vào Số bản dựng.", "warn")
        return ok({"opened": opened})

    @api_method
    def open_maps_check(self) -> dict:
        """
        Open a maps app on the phone at the position we are simulating.

        This is the end-to-end check that matters: transport telemetry proves
        BumpSpoof pushed a fix, but only a location consumer on the device
        proves the phone believes it. Android has a standard `geo:` intent for
        this; iOS has no equivalent a desktop can trigger, so that path returns
        instructions rather than pretending to have done something.
        """
        with self._lock:
            fix = dict(self._last_fix) if self._last_fix else None
            device = self._settings.get("device") or {}
        if not fix:
            raise BumpSpoofError(
                "chưa có fix nào",
                user_message="Chạy mô phỏng trước rồi mới kiểm tra được.")

        lat, lon = float(fix["lat"]), float(fix["lon"])
        manual = (f"Mở app bản đồ trên máy và tìm {lat:.5f}, {lon:.5f} "
                  "để xác nhận vị trí.")
        if device.get("platform") != "android":
            # iPhone: không có đường nào đáng tin để desktop bật app trên máy.
            self.bus.toast(
                "Mở Apple Maps trên iPhone để xác nhận vị trí — "
                f"toạ độ đang mô phỏng: {lat:.5f}, {lon:.5f}", "info")
            return ok({"opened": False, "manual": True,
                       "lat": lat, "lon": lon, "hint": manual})

        transport = self._android_transport()
        transport.device_serial = device.get("id") or None
        opened = bool(transport.open_maps(lat, lon))
        if opened:
            self.bus.toast("Đã mở bản đồ trên máy — kiểm tra xem chấm xanh có "
                           "đúng chỗ không.", "info")
        else:
            self.bus.toast("Máy không có app bản đồ nhận intent. " + manual,
                           "warn")
        return ok({"opened": opened, "manual": not opened,
                   "lat": lat, "lon": lon, "hint": manual})

    # ── per-device doctor ───────────────────────────────────────────────────

    @api_method
    def run_device_diagnostics(self, platform: str = "android") -> dict:
        """Doctor chuyên sâu cho một nền tảng; kết quả về qua sự kiện."""
        if platform not in ("android", "ios"):
            raise BumpSpoofError(f"nền tảng lạ {platform!r}",
                                 user_message="Chỉ có Android hoặc iOS.")
        threading.Thread(target=self._device_diagnostics_worker,
                         args=(platform,),
                         name=f"bumpspoof-doctor-{platform}",
                         daemon=True).start()
        return ok({"started": True})

    def _device_diagnostics_worker(self, platform: str) -> None:
        from core import diagnostics

        try:
            if platform == "android":
                serial = (self._settings.get("device") or {}).get("id")
                checks = diagnostics.android_diagnostics(serial=serial)
            else:
                checks = diagnostics.ios_diagnostics()
        except Exception as exc:
            log.exception("Device doctor lỗi")
            self.bus.emit("device-diagnostics",
                          {"platform": platform, "failed": True,
                           "error": user_message_for(exc)})
            return
        rows = [{"name": c.name, "status": c.status, "detail": c.detail}
                for c in checks]
        tally = {s: sum(1 for c in checks if c.status == s)
                 for s in (diagnostics.PASS, diagnostics.WARN,
                           diagnostics.UNKNOWN, diagnostics.FAIL)}
        self.bus.emit("device-diagnostics", {
            "platform": platform, "checks": rows, "tally": tally,
            "summary": diagnostics.device_summary(checks),
        })

    # ── engine ───────────────────────────────────────────────────────────────

    @api_method
    def start_route(self) -> dict:
        from core import storage

        with self._lock:
            starting = self._start_thread is not None and self._start_thread.is_alive()
            if starting or (self._engine is not None and self._engine.running):
                raise BumpSpoofError("đang chạy rồi",
                                     user_message="Chuyến đi đang chạy.")
            pts = list(self._waypoints)
            snap = self._snap
            settings = dict(self._settings)
        if len(pts) < 2:
            raise BumpSpoofError(f"chỉ có {len(pts)} điểm",
                                 user_message="Cần ít nhất 2 điểm để chạy tuyến.")
        storage.clear_run_checkpoint()
        self._seed_checkpoint("route", pts, settings, False)
        self._launch_start("route", pts, snap, settings, None, False,
                           "bumpspoof-start")
        return ok({"started": True, "mode": "route"})

    @api_method
    def start_free(self, lat: Optional[float] = None,
                   lon: Optional[float] = None) -> dict:
        from core import storage
        from core.models import Coordinate
        from core.places import VN_CENTER

        with self._lock:
            starting = self._start_thread is not None and self._start_thread.is_alive()
            if starting or (self._engine is not None and self._engine.running):
                raise BumpSpoofError("đang chạy rồi",
                                     user_message="Chuyến đi đang chạy.")
            settings = dict(self._settings)
            settings["stay_enabled"] = False      # plain free hold: no timer
            fallback = self._waypoints[-1] if self._waypoints else VN_CENTER
        target = (Coordinate(lat, lon).as_tuple()
                  if lat is not None and lon is not None else tuple(fallback))
        storage.clear_run_checkpoint()
        self._seed_checkpoint("free", [target], settings, False)
        self._launch_start("free", [target], None, settings, None, False,
                           "bumpspoof-start")
        return ok({"started": True, "mode": "free"})

    @api_method
    def start_stay(self, lat: Optional[float] = None,
                   lon: Optional[float] = None) -> dict:
        """
        "Giữ vị trí lâu": STATIC + StayProfile, không phải chế độ engine thứ hai.

        Giữ nguyên toạ độ với nhiễu nhẹ và nhịp refresh chậm; hết giờ preset
        chỉ báo toast rồi TIẾP TỤC giữ tới khi bấm Dừng.
        """
        from core import storage
        from core.models import Coordinate
        from core.places import VN_CENTER

        with self._lock:
            starting = self._start_thread is not None and self._start_thread.is_alive()
            if starting or (self._engine is not None and self._engine.running):
                raise BumpSpoofError("đang chạy rồi",
                                     user_message="Chuyến đi đang chạy.")
            settings = dict(self._settings)
            settings["stay_enabled"] = True
            fallback = self._waypoints[-1] if self._waypoints else VN_CENTER
        target = (Coordinate(lat, lon).as_tuple()
                  if lat is not None and lon is not None else tuple(fallback))
        storage.clear_run_checkpoint()
        self._seed_checkpoint("stay", [target], settings, False)
        self._launch_start("stay", [target], None, settings, None, False,
                           "bumpspoof-stay")
        minutes = float(settings.get("stay_minutes") or 0)
        duration_txt = "không giới hạn" if minutes <= 0 else f"{minutes:g} phút"
        self.bus.toast(f"Bắt đầu giữ vị trí ({duration_txt}).", "info")
        return ok({"started": True, "mode": "stay",
                   "duration_min": minutes})

    @api_method
    def start_auto_journey(self, lat: Optional[float] = None,
                           lon: Optional[float] = None) -> dict:
        """Generate an all-province road journey from the last/current fix."""
        from core import storage, tours
        from core.models import Coordinate
        from core.places import VN_CENTER

        with self._lock:
            starting = self._start_thread is not None and self._start_thread.is_alive()
            if starting or (self._engine is not None and self._engine.running):
                raise BumpSpoofError("đang chạy rồi",
                                     user_message="Dừng chuyến hiện tại trước.")
            settings = dict(self._settings)
            fallback = self._waypoints[-1] if self._waypoints else VN_CENTER
            last_fix = dict(self._last_fix) if self._last_fix else None
        saved = storage.load_run_checkpoint()
        saved_fix = saved.get("last_fix") if saved else None
        if lat is not None and lon is not None:
            start = Coordinate(lat, lon).as_tuple()
        elif last_fix:
            start = Coordinate(last_fix["lat"], last_fix["lon"]).as_tuple()
        elif isinstance(saved_fix, dict):
            start = Coordinate(saved_fix["lat"], saved_fix["lon"]).as_tuple()
        else:
            start = tuple(fallback)
        pts = tours.build_roaming_journey(start)
        storage.clear_run_checkpoint()
        self._seed_checkpoint("journey", pts, settings, True)
        with self._lock:
            self._waypoints = list(pts)
            self._snap = None
        route = _route_payload(pts, None)
        self.bus.emit("route", route)
        self._launch_start("journey", pts, None, settings, None, True,
                           "bumpspoof-journey")
        return ok({**route, "started": True, "mode": "journey"})

    @api_method
    def resume_run(self) -> dict:
        from core import storage, tours

        checkpoint = storage.load_run_checkpoint()
        if not checkpoint:
            raise BumpSpoofError("không có checkpoint",
                                 user_message="Không có chuyến dở để tiếp tục.")
        with self._lock:
            starting = self._start_thread is not None and self._start_thread.is_alive()
            if starting or (self._engine is not None and self._engine.running):
                raise BumpSpoofError("đang chạy rồi",
                                     user_message="Chuyến đi đang chạy.")
            journey = bool(checkpoint.get("journey"))
            legacy_journey = journey and checkpoint.get("journey_generator") != "coverage-v2"
            if legacy_journey:
                fix = checkpoint.get("last_fix") or {}
                start = (float(fix.get("lat", 16.0)), float(fix.get("lon", 107.5)))
                pts = tours.build_roaming_journey(start)
            else:
                pts = list(checkpoint.get("waypoints") or [])
            settings = dict(self._settings)
            saved_settings = checkpoint.get("settings")
            if isinstance(saved_settings, dict):
                settings.update({k: v for k, v in saved_settings.items()
                                 if k in DEFAULT_SETTINGS})
            self._settings.update(settings)
            self._waypoints = pts
            self._snap = None
        _save_settings(settings)
        route = _route_payload(pts, None) if len(pts) >= 2 else None
        if route:
            self.bus.emit("route", route)
        mode = str(checkpoint.get("mode") or "route")
        self._launch_start(mode, pts, None, settings,
                           None if legacy_journey else checkpoint.get("engine"),
                           journey,
                           "bumpspoof-resume")
        return ok({"started": True, "mode": mode, "route": route})

    def _launch_start(self, mode: str, pts: List[Coord], snap, settings: dict,
                      resume: Optional[dict], journey: bool, name: str) -> None:
        self._start_cancel.clear()
        thread = threading.Thread(
            target=self._start_worker,
            args=(mode, pts, snap, settings, resume, journey),
            name=name, daemon=True)
        with self._lock:
            self._start_thread = thread
        thread.start()

    def _seed_checkpoint(self, mode: str, pts: List[Coord], settings: dict,
                         journey: bool) -> None:
        """Make a just-started trip resumable even while route snapping runs."""
        from core import storage

        if not pts:
            return
        current = [float(pts[0][0]), float(pts[0][1])]
        try:
            storage.save_run_checkpoint({
                "mode": mode,
                "journey": bool(journey),
                "journey_generator": "coverage-v2" if journey else None,
                "waypoints": list(pts),
                "settings": dict(settings),
                "updated_at": time.time(),
                "last_fix": {"lat": current[0], "lon": current[1]},
                "progress": {"pct": 0, "traveled_m": 0.0, "state": "starting"},
                "engine": {
                    "mode": "route" if mode in ("route", "journey") else "static",
                    "current": current,
                    "traveled_m": 0.0,
                    "direction": 1,
                    "rest_left_s": 0.0,
                    "rest_reason": "",
                },
            })
        except Exception:
            log.warning("Không tạo được checkpoint ban đầu", exc_info=True)

    def _start_worker(self, mode: str, pts: List[Coord], snap,
                      settings: dict, resume: Optional[dict] = None,
                      journey: bool = False) -> None:
        from core.engine import SpoofEngine

        transport = None
        connected = False
        try:
            self.bus.state("starting", "Đang chuẩn bị…")
            if self._start_cancel.is_set():
                raise InterruptedError

            # Tuyến chưa bám đường mà cài đặt bảo bám → bám NGAY TẠI ĐÂY.
            # Không có bước này, "nạp tour rồi bấm Chạy" phát toạ độ theo
            # đường chim bay xuyên núi xuyên biển — đường đi trông giả ngay
            # từ phút đầu. Người dùng không có nghĩa vụ nhớ bấm nút snap.
            route_mode = mode in ("route", "journey")
            if (route_mode and snap is None and len(pts) >= 2
                    and settings.get("snap", True)):
                snap = self._snap_for_start(pts, settings)
            if self._start_cancel.is_set():
                raise InterruptedError

            profile = None
            if route_mode and settings.get("terrain", True):
                from core.elevation import build_profile

                def eprog(done: int, total: int) -> None:
                    self.bus.emit("elevation",
                                  {"done": done, "total": total})

                points = snap.points if snap is not None else pts
                profile = build_profile(points, on_progress=eprog)
                self.bus.emit("elevation", {"done": 1, "total": 1,
                                            "summary": profile.summary()})
            if self._start_cancel.is_set():
                raise InterruptedError

            self.bus.state("starting", "Đang kết nối thiết bị…")
            transport = self._build_transport(settings)
            # Chính sách fallback Android đi theo settings, áp cho cả link mới.
            if hasattr(transport, "fallback_policy"):
                transport.fallback_policy = str(
                    settings.get("android_fallback_policy", "warn"))
            if not self._connect_transport(transport, settings):
                raise BumpSpoofError(
                    transport.status() or "connect() trả False",
                    user_message=transport.status() or "Kết nối thiết bị thất bại.")
            connected = True
            if self._start_cancel.is_set():
                raise InterruptedError

            engine = SpoofEngine(transport, self._on_fix, self._on_engine_state)
            engine.noise.sigma_m = float(settings.get("noise_m", 4.0))
            engine.speed_ms = max(0.1, float(settings.get("speed_kmh", 40.0))) / 3.6
            engine.loop = bool(settings.get("loop", False))
            engine.pingpong = bool(settings.get("pingpong", False))
            engine.rest_seconds = float(settings.get("rest_s", 0.0))
            engine.walk_speed = max(
                0.1, float(settings.get("free_speed_kmh", 5.0))) / 3.6
            reconnect_min = float(settings.get("auto_reconnect_min", 0.0) or 0.0)
            engine.reconnect_budget_s = (
                None if settings.get("reconnect_forever", True) or reconnect_min <= 0
                else reconnect_min * 60.0
            )
            if not route_mode:
                _apply_stay_profile(engine, settings)

            if route_mode:
                geometry = snap.points if snap is not None else pts
                stops = snap.waypoint_dists if snap is not None else None
                engine.set_route(geometry, rest_stops=stops, elevation=profile)
                if journey:
                    engine.loop = True
                    engine.pingpong = True
                    engine.configure_schedule(
                        break_every_s=float(settings.get("journey_break_every_min", 120)) * 60,
                        break_duration_s=float(settings.get("journey_break_min", 15)) * 60,
                        sleep_every_s=float(settings.get("journey_sleep_every_h", 8)) * 3600,
                        sleep_duration_s=float(settings.get("journey_sleep_h", 8)) * 3600,
                    )
            else:
                engine.set_static(pts[0])
            if resume:
                engine.restore_progress(resume)

            with self._lock:
                self._engine = engine
                self._transport = transport
                self._run_context = {
                    "mode": mode,
                    "journey": bool(journey),
                    "journey_generator": "coverage-v2" if journey else None,
                    "waypoints": list(pts),
                    "settings": dict(settings),
                }
                self._checkpoint_at = 0.0
            engine.start()
        except InterruptedError:
            self.bus.state("idle", "Đã hủy khởi động chuyến đi.")
            if connected and transport is not None:
                self._close_transport(transport, True)
        except BaseException as exc:                  # noqa: BLE001 - reported
            log.exception("Khởi động thất bại")
            self.bus.state("error", user_message_for(exc))
            self.bus.toast(user_message_for(exc), "danger")
            # A transport that connected before a later step failed owns a live
            # thread and an open tunnel; the Tk build leaked exactly this.
            if connected and transport is not None:
                threading.Thread(target=self._close_transport, args=(transport,),
                                 daemon=True).start()
        finally:
            with self._lock:
                if self._start_thread is threading.current_thread():
                    self._start_thread = None

    def _connect_transport(self, transport, settings: dict) -> bool:
        device = settings.get("device") or {}
        platform = device.get("platform", "ios")
        wifi = platform == "ios" and device.get("link") == "wifi"
        attempts = 3 if wifi else 1
        for attempt in range(1, attempts + 1):
            if self._start_cancel.is_set() or self._closing:
                return False
            try:
                connected = bool(transport.connect())
            except Exception:
                log.warning("Lần kết nối thiết bị %d thất bại", attempt,
                            exc_info=True)
                connected = False
            if connected:
                return True
            if attempt >= attempts:
                break
            self.bus.state(
                "starting",
                f"WiFi chưa bắt tay được (lần {attempt}/{attempts}). "
                "Mở khóa iPhone — app sẽ thử lại…")
            self._close_transport(transport, False)
            if self._start_cancel.wait(2.0 * attempt):
                return False
        # Android: một lượt TỰ THIẾT LẬP (cài Companion, cấp quyền vị trí +
        # mock qua adb, mở app) rồi thử nối lại — người dùng không phải làm gì.
        if platform == "android" and not self._closing \
                and not self._start_cancel.is_set():
            self.bus.state("starting",
                           "Đang tự thiết lập máy Android (Companion + quyền)…")
            try:
                ready = transport.ensure_ready()
            except Exception:
                log.exception("ensure_ready lỗi khi bắt đầu chuyến")
                ready = {"ok": False, "notes": []}
            for note in ready.get("notes") or []:
                self.bus.toast(note, "warn")
            try:
                connected = bool(transport.connect())
            except Exception:
                connected = False
            if connected:
                return True
        return False

    def _snap_for_start(self, pts: List[Coord], settings: dict):
        """
        Road-snap synchronously inside the start worker; None on any failure.

        Progress goes out through the same 'snap' events the manual button
        uses, so the route screen's progress bar just works. A failure warns
        and falls back to straight lines rather than blocking the trip —
        being offline should degrade the path, not kill the run.
        """
        from core.route import snap_road

        # Nếu một lượt snap thủ công đang chạy: chờ nó xong rồi dùng kết quả,
        # thay vì chạy hai lượt OSRM song song trên cùng một tuyến.
        while True:
            with self._lock:
                if self._closing:
                    return None
                done, thread = self._snap, self._snap_thread
            if done is not None:
                return done
            if thread is None or not thread.is_alive():
                break
            self.bus.state("starting", "Đang chờ bám đường xong…")
            time.sleep(0.2)

        self.bus.state("starting", "Đang bám đường thật (OSRM)…")

        def progress(done_n: int, total: int) -> None:
            self.bus.emit("snap", {"done": done_n, "total": total,
                                   "pct": int(done_n / max(1, total) * 100)})

        def cancelled() -> bool:
            with self._lock:
                return self._closing or self._start_cancel.is_set()

        try:
            result = snap_road(pts, settings.get("snap_profile", "driving"),
                               on_progress=progress, should_cancel=cancelled,
                               osrm_host=str(settings.get("osrm_host") or ""),
                               fallback=bool(settings.get("osrm_fallback", True)),
                               timeout=float(settings.get("leg_timeout_s", 12.0)))
        except Exception:
            log.exception("Bám đường trước khi chạy thất bại")
            self.bus.emit("snap", {"done": 0, "total": 0, "failed": True})
            self.bus.toast("Không bám đường được — chạy tạm theo đường thẳng.",
                           "warn")
            return None
        if result.cancelled:
            return None
        with self._lock:
            self._snap = result
        # Trang cập nhật polyline + số liệu y như sau một cú snap thủ công.
        self.bus.emit("snapped", _route_payload(pts, result))
        if result.sea_legs:
            self.bus.toast(
                f"{result.sea_legs} chặng vượt biển: OSRM không có đường, "
                "đã vẽ tuyến tàu.", "warn")
        return result

    def _build_transport(self, settings: dict):
        device = settings.get("device") or {}
        platform = device.get("platform", "ios")
        if platform == "android":
            transport = self._android_transport()
            transport.device_serial = device.get("id") or None
            return transport
        transport = self._ios_transport()
        if device.get("link") == "wifi":
            from core import storage

            udid = device.get("id") or ""
            if not udid or "." in udid:            # an IP, not a UDID
                last = storage.last_device()
                if last is None:
                    raise BumpSpoofError(
                        "chưa biết UDID",
                        user_message=(
                            "WiFi cần UDID của iPhone, mà mDNS không cung cấp.\n\n"
                            "Cắm USB một lần để app ghi nhớ máy, rồi dùng WiFi."))
                udid = last[0]
            transport.mode = "wifi"
            transport.wifi_udid = udid
            transport.wifi_ip = device.get("ip", "")
            transport.wifi_port = int(device.get("port") or 0)
            transport.wifi_ports = list(device.get("ports") or [])
        else:
            transport.mode = "usb"
        return transport

    @api_method
    def pause_run(self) -> dict:
        with self._lock:
            engine = self._engine
        if engine is None:
            raise BumpSpoofError("không có engine",
                                 user_message="Chưa có chuyến nào đang chạy.")
        engine.pause(not engine.paused)
        # _set_state của engine đổi trạng thái IM LẶNG (không gọi _on_state),
        # nên không tự phát sự kiện nào ở đây — mà pause/resume thì action bar
        # và HUD của trang cần biết ngay, không đợi được tới fix kế tiếp.
        self.bus.state(engine.state.value,
                       "Đang tạm dừng." if engine.paused else "Đi tiếp.")
        return ok({"paused": engine.paused})

    @api_method
    def stop_run(self) -> dict:
        started = self._request_stop(clear_location=True, clear_checkpoint=True)
        return ok({"stopping": started})

    @api_method
    def hold_and_exit(self) -> dict:
        """Checkpoint the trip, leave the last simulated fix, then close."""
        started = self._request_stop(clear_location=False,
                                     clear_checkpoint=False,
                                     close_window=True)
        if not started:
            raise BumpSpoofError("không có chuyến đang chạy",
                                 user_message="Chưa có chuyến để giữ và thoát.")
        return ok({"closing": True, "location_held": True})

    @api_method
    def teleport(self, lat: float, lon: float) -> dict:
        from core.models import Coordinate

        coord = Coordinate(lat, lon).as_tuple()
        with self._lock:
            engine = self._engine
        if engine is None:
            raise BumpSpoofError("không có engine",
                                 user_message="Bấm ▶ chạy trước khi nhảy tới.")
        engine.teleport(coord)
        return ok({"lat": coord[0], "lon": coord[1]})

    @api_method
    def joystick(self, heading: float, magnitude: float) -> dict:
        with self._lock:
            engine = self._engine
        if engine is None:
            return ok({"ignored": True})
        engine.set_joystick(float(heading), float(magnitude))
        return ok()

    # ── engine callbacks (run on the ENGINE thread) ──────────────────────────

    def _on_fix(self, fix: dict, meta: dict) -> None:
        with self._lock:
            self._last_fix = dict(fix)
        self.bus.fix({
            "lat": fix["lat"], "lon": fix["lon"], "speed": fix["speed"],
            "altitude": fix["altitude"], "bearing": fix["bearing"],
            "accuracy": fix.get("accuracy", 0.0),
        })
        self.bus.progress({
            "pct": meta.get("pct", 0), "mode": meta.get("mode", ""),
            "eta_s": meta.get("eta_s", 0.0),
            "traveled_m": meta.get("traveled_m", 0.0),
            "length_m": meta.get("length_m", 0.0),
            "resting": meta.get("resting", False),
            "rest_reason": meta.get("rest_reason", ""),
            "rest_left_s": meta.get("rest_left_s", 0.0),
            "state": meta.get("state", ""),
            # Stay + fix telemetry (engine._meta).
            "successful_fix_total": meta.get("successful_fix_total", 0),
            "failed_fix_total": meta.get("failed_fix_total", 0),
            "unconfirmed_fix_total": meta.get("unconfirmed_fix_total", 0),
            "consecutive_successful": meta.get("consecutive_successful", 0),
            "fix_counting": meta.get("fix_counting", "best_effort"),
            "stay_enabled": meta.get("stay_enabled", False),
            "stay_elapsed_s": meta.get("stay_elapsed_s", 0.0),
            "reconnecting": meta.get("reconnecting", False),
            "reconnect_attempts": meta.get("reconnect_attempts", 0),
        })
        self._save_checkpoint(meta=meta)

    def _on_engine_state(self, text: str, kind: str) -> None:
        self.bus.toast(text, {"done": "live", "error": "danger",
                              "warn": "warn", "ok": "live"}.get(kind, "info"))
        with self._lock:
            engine = self._engine
        if engine is not None:
            self.bus.state(engine.state.value, text)
        if kind == "done":
            self._request_stop(clear_location=True, clear_checkpoint=True)
        elif kind == "error":
            self._request_stop(clear_location=True, clear_checkpoint=False)

    # ── stopping / shutdown ──────────────────────────────────────────────────

    def _save_checkpoint(self, meta: Optional[dict] = None,
                         force: bool = False) -> None:
        from core import storage

        now = time.monotonic()
        if not force and now - self._checkpoint_at < 15.0:
            return
        if not self._checkpoint_lock.acquire(blocking=False):
            return
        try:
            with self._lock:
                context = dict(self._run_context) if self._run_context else None
                engine = self._engine
                last_fix = dict(self._last_fix) if self._last_fix else None
            if context is None or engine is None:
                return
            progress = dict(meta or {})
            checkpoint = {
                **context,
                "updated_at": time.time(),
                "last_fix": last_fix,
                "progress": progress,
                "engine": engine.snapshot(),
            }
            storage.save_run_checkpoint(checkpoint)
            self._checkpoint_at = now
        except Exception:
            log.warning("Không lưu được checkpoint chuyến đi", exc_info=True)
        finally:
            self._checkpoint_lock.release()

    def _request_stop(self, clear_location: bool = True,
                      clear_checkpoint: bool = True,
                      close_window: bool = False) -> bool:
        """Start exactly one stop, whoever asked. Mirrors the Tk build's fix."""
        from core import storage

        self._start_cancel.set()
        with self._lock:
            starting = (self._start_thread is not None
                        and self._start_thread.is_alive())
            no_live_run = self._engine is None and self._transport is None
        if starting and no_live_run:
            if clear_checkpoint:
                storage.clear_run_checkpoint()
            self.bus.state("stopping", "Đang hủy bước chuẩn bị chuyến đi…")
            return True
        if not clear_checkpoint:
            self._save_checkpoint(force=True)
        with self._lock:
            if self._stopping:
                return False
            if self._engine is None and self._transport is None:
                return False
            self._stopping = True
            engine, transport = self._engine, self._transport
            self._engine = self._transport = None
            if clear_checkpoint:
                self._run_context = None
        threading.Thread(target=self._stop_worker,
                         args=(engine, transport, clear_location,
                               clear_checkpoint, close_window),
                         name="bumpspoof-stop", daemon=True).start()
        return True

    def _stop_worker(self, engine, transport, clear_location: bool,
                     clear_checkpoint: bool, close_window: bool) -> None:
        from core import storage

        try:
            if engine is not None:
                engine.stop()
        except Exception:
            log.exception("Lỗi khi dừng engine")
        try:
            if transport is not None:
                try:
                    transport.disconnect(clear_location=clear_location)
                except TypeError:
                    transport.disconnect()
        except Exception:
            log.exception("Lỗi khi ngắt transport")
        finally:
            if clear_checkpoint:
                storage.clear_run_checkpoint()
            with self._lock:
                self._stopping = False
        detail = ("Đã dừng. Vị trí thật đã được khôi phục."
                  if clear_location else
                  "Đã giữ tọa độ cuối và lưu chuyến để tiếp tục.")
        self.bus.state("idle", detail)
        if close_window and self._window:
            try:
                self._window.destroy()
            except Exception:
                log.exception("Không đóng được cửa sổ sau khi giữ vị trí")

    @staticmethod
    def _close_transport(transport, clear_location: bool = True) -> None:
        try:
            try:
                transport.disconnect(clear_location=clear_location)
            except TypeError:
                transport.disconnect()
        except Exception:
            log.exception("Lỗi khi đóng transport")

    def shutdown(self, grace: float = 6.0) -> None:
        """
        Tear down in order, bounded. Called from window_close and from main.

        The engine is cut first and without waiting — `stop(timeout=0)` bumps
        its generation, so the worker is inert from that instant whether or not
        its thread has unwound. Only the device teardown is worth waiting for,
        because that is what restores the phone's real GPS.
        """
        # Closing the window restores real GPS, but the route progress remains
        # resumable next launch. The explicit Stop button is what discards it.
        self._save_checkpoint(force=True)
        self._start_cancel.set()
        self._snap_cancel = True
        with self._lock:
            if self._closing:
                return
            self._closing = True
            engine, transport = self._engine, self._transport
            self._engine = self._transport = None
            stopping = self._stopping
        log.info("Đang tắt BumpSpoof…")
        if engine is not None:
            try:
                engine.stop(timeout=0.0)
            except Exception:
                log.exception("Lỗi khi dừng engine lúc thoát")

        released = threading.Event()
        if transport is not None:
            threading.Thread(
                target=lambda: (self._close_transport(transport, True), released.set()),
                daemon=True).start()
        elif stopping:
            threading.Thread(
                target=lambda: (self._await_stop(grace), released.set()),
                daemon=True).start()
        else:
            released.set()
        if not released.wait(grace):
            log.warning("Ngắt kết nối quá %.0fs — thoát luôn", grace)
        self.bus.stop()

    def _await_stop(self, grace: float) -> None:
        deadline = time.monotonic() + grace
        while time.monotonic() < deadline:
            with self._lock:
                if not self._stopping:
                    return
            time.sleep(0.05)

    @api_method
    def export_debug_bundle(self) -> dict:
        """Xuất gói debug đã lọc (ZIP) vào ~/.bumpspoof/exports/."""
        threading.Thread(target=self._debug_bundle_worker,
                         name="bumpspoof-debugbundle",
                         daemon=True).start()
        return ok({"started": True})

    def _debug_bundle_worker(self) -> None:
        from core import debug_bundle, diagnostics

        try:
            checks = diagnostics.run_diagnostics(check_network=False)
            with self._lock:
                status = {
                    "backend": (
                        self._transport.backend_status()
                        if self._transport is not None
                        and hasattr(self._transport, "backend_status") else None),
                    "telemetry": (
                        self._engine.telemetry()
                        if self._engine is not None else {"state": "idle"}),
                }
                settings = dict(self._settings)
            path = debug_bundle.collect(status, settings, checks)
            self.bus.emit("debug-bundle", {"ok": True, "path": path})
            self.bus.toast(f"Đã xuất gói debug: {path}", "live")
        except Exception as exc:
            log.exception("Xuất gói debug thất bại")
            self.bus.emit("debug-bundle", {"ok": False,
                                           "error": user_message_for(exc)})
            self.bus.toast(user_message_for(exc), "danger")

    # ── wizard state (schema v2: per-platform, migrated from the v1 flag) ───

    @api_method
    def get_wizard_state(self) -> dict:
        """
        Wizard progress. Migrates the legacy boolean on first read: an old
        build's `wizard_done=true` meant "user finished setup once" without
        saying which platform — honour it by marking both complete so an
        upgrade never forces the takeover screen on them again.
        """
        from core import storage

        state = storage.load_wizard_state()
        if self._settings.get("wizard_done") and not any(
                p["completed"] for p in state["platforms"].values()):
            for name in state["platforms"]:
                state["platforms"][name]["completed"] = True
            storage.save_wizard_state(state)
        return ok(state)

    @api_method
    def complete_wizard(self, platform: str = "android") -> dict:
        """Ghi nhận hoàn thành hướng dẫn cho đúng nền tảng vừa thiết lập."""
        from core import storage

        try:
            state = storage.mark_wizard_platform(platform, completed=True)
        except ValueError as exc:
            raise BumpSpoofError(str(exc),
                                 user_message="Nền tảng không hợp lệ.") from exc
        if not self._settings.get("wizard_done"):
            with self._lock:
                self._settings["wizard_done"] = True
                snapshot = dict(self._settings)
            _save_settings(snapshot)
        return ok(state)

    @api_method
    def reset_wizard(self, platform: Optional[str] = None) -> dict:
        """
        Chạy lại hướng dẫn. Không chỉ định nền tảng -> reset cả hai và mở lại
        màn wizard ở lần boot kế tiếp.
        """
        from core import storage

        if platform is None:
            state = {
                "schema_version": storage.WIZARD_SCHEMA_VERSION,
                "platforms": {p: {"completed": False}
                              for p in storage.WIZARD_PLATFORMS},
            }
            storage.save_wizard_state(state)
        else:
            try:
                state = storage.mark_wizard_platform(platform, completed=False)
            except ValueError as exc:
                raise BumpSpoofError(
                    str(exc), user_message="Nền tảng không hợp lệ.") from exc
        with self._lock:
            still_done = any(p["completed"] for p in state["platforms"].values())
            self._settings["wizard_done"] = still_done
            snapshot = dict(self._settings)
        _save_settings(snapshot)
        return ok(state)

    # ── diagnostics ──────────────────────────────────────────────────────────

    @api_method
    def run_diagnostics(self, check_network: bool = True) -> dict:
        """Run the doctor on a worker thread; results arrive as an event."""
        threading.Thread(target=self._diagnostics_worker,
                         args=(bool(check_network),),
                         name="bumpspoof-doctor", daemon=True).start()
        return ok({"started": True})

    def _diagnostics_worker(self, check_network: bool) -> None:
        import platform as _platform
        import sys

        from core import diagnostics

        started = time.monotonic()
        try:
            checks = diagnostics.run_diagnostics(check_network=check_network)
        except Exception as exc:
            log.exception("Chẩn đoán lỗi")
            self.bus.emit("diagnostics", {"failed": True,
                                          "error": user_message_for(exc)})
            return
        rows = [{"name": c.name, "status": c.status, "detail": c.detail}
                for c in checks]
        tally = {s: sum(1 for c in checks if c.status == s)
                 for s in (diagnostics.PASS, diagnostics.WARN, diagnostics.FAIL)}
        self.bus.emit("diagnostics", {
            "checks": rows,
            "tally": {"pass": tally[diagnostics.PASS],
                      "warn": tally[diagnostics.WARN],
                      "fail": tally[diagnostics.FAIL]},
            "summary": diagnostics.summary(checks),
            "report": diagnostics.format_report(checks),
            "took_s": round(time.monotonic() - started, 2),
            "about": {
                "version": __version__,
                "python": ".".join(map(str, sys.version_info[:3])),
                "os": f"{_platform.system()} {_platform.release()} "
                      f"{_platform.machine()}",
            },
        })

    @api_method
    def copy_text(self, text: str) -> dict:
        """Put text on the clipboard — the design's 'Sao chép báo cáo' button."""
        if self._window is None:
            return ok({"copied": False})
        # The page can do this itself where the clipboard API is permitted;
        # going through Python avoids the WebView's permission prompt.
        script = f"navigator.clipboard.writeText({json.dumps(str(text))})"
        try:
            self._window.evaluate_js(script)
        except Exception:
            log.debug("Không copy được vào clipboard", exc_info=True)
            return ok({"copied": False})
        return ok({"copied": True})


# ── settings persistence ─────────────────────────────────────────────────────


def _apply_stay_profile(engine, settings: dict) -> None:
    """
    Push the stay settings onto an engine's StayProfile (live or at start).

    "stay_minutes" <= 0 means hold without a timer; tick stays within sane
    bounds so a typo'd setting cannot hammer the device link.
    """
    minutes = float(settings.get("stay_minutes") or 0)
    enabled = bool(settings.get("stay_enabled", minutes > 0))
    engine.stay.enabled = enabled
    engine.stay.duration_seconds = (minutes * 60.0) if minutes > 0 else None
    try:
        tick = float(settings.get("stay_tick_s", 1.5))
    except (TypeError, ValueError):
        tick = 1.5
    engine.stay.tick_seconds = max(0.5, min(10.0, tick))


#: The full set of settings, with the defaults the design draws. Anything not
#: listed here is rejected by `set_settings`, so this doubles as the schema.
DEFAULT_SETTINGS: Dict[str, Any] = {
    # simulation
    "speed_kmh": 40.0,          # design: "Xe máy" preset
    "speed_mode": "Xe máy",
    "free_speed_kmh": 5.0,
    "noise_m": 4.0,             # design: "Nhiễu GPS 4.0 m"
    "rest_s": 0.0,              # design slider: 0–180 s
    "terrain": True,
    "loop": False,
    "pingpong": False,
    # routing
    "snap": True,
    "snap_profile": "driving",
    "osrm_host": "",            # blank = the built-in default in core/route.py
    "osrm_fallback": True,
    "leg_timeout_s": 12.0,
    "leg_retries": 2,
    # map
    "tile_source": "osm",
    # connection
    # 0 = keep trying until the user explicitly stops; required for overnight.
    "auto_reconnect_min": 0,
    "reconnect_forever": True,
    "prefer_wifi": True,
    "deep_scan": True,
    "remember_device": True,
    # Android: who may fall back to the limited cmd-location backend.
    # auto = silently pick the best available; warn = same but say it loudly;
    # strict = never auto-land on cmd location (user chooses another way).
    "android_fallback_policy": "warn",
    # Stay ("Giữ vị trí lâu"): minutes to hold the spot, 0 = no limit;
    # refresh cadence in seconds while holding; enabled is set by start_stay
    # and kept so a resumed session restores its hold.
    "stay_minutes": 5,
    "stay_tick_s": 1.5,
    "stay_enabled": False,
    # Môi trường GPS: city | rural | indoor | off | custom. Chọn preset đặt
    # noise_m tương ứng (UI tự gửi cả hai khoá); "custom" giữ nguyên số tay.
    "gps_env": "city",
    # automatic country-journey rhythm
    "journey_break_every_min": 120,
    "journey_break_min": 15,
    "journey_sleep_every_h": 8,
    "journey_sleep_h": 8,
    # appearance — the design draws a theme picker but ships only a dark
    # artboard, so "dark" is the only value that renders correctly today.
    "theme": "dark",
    "language": "vi",
    # last selected device, as a dict the page hands back verbatim
    "device": None,
    # first-run wizard progress
    "wizard_done": False,
    "wizard_step": 1,
}

_SETTINGS_FILE = "settings.json"


def _settings_path() -> str:
    import os

    from core import storage

    return os.path.join(storage.APP_DIR, _SETTINGS_FILE)


def load_settings() -> Dict[str, Any]:
    """
    Read settings from disk, filling anything missing from the defaults.

    Reuses `core.storage`'s atomic-write and quarantine machinery rather than
    opening the file directly, so a corrupt settings file behaves the same way
    a corrupt tours file does: set aside, defaults used, nothing lost silently.
    """
    from core import storage

    raw = storage._load(_settings_path())          # noqa: SLF001 - same package
    merged = dict(DEFAULT_SETTINGS)
    for key, value in raw.items():
        if key in DEFAULT_SETTINGS:
            merged[key] = value
    # Older builds remembered the WiFi endpoint but left the selected device
    # stuck on USB. Prefer the trusted WiFi identity on later launches so one
    # initial USB pairing really is enough.
    if merged.get("prefer_wifi", True):
        wifi = storage.last_wifi()
        phone = storage.last_device()
        selected = merged.get("device")
        if wifi and phone and (not isinstance(selected, dict)
                               or selected.get("platform", "ios") == "ios"):
            base = dict(selected) if isinstance(selected, dict) else {}
            base.update({
                "id": phone[0],
                "name": wifi.get("name") or phone[1].get("name") or "iPhone",
                "os": phone[1].get("version", ""),
                "platform": "ios", "link": "wifi",
                "ip": wifi["ip"], "port": int(wifi["port"]),
                "ports": list(wifi.get("ports") or [wifi["port"]]),
                "method": "nhớ",
            })
            merged["device"] = base
    return merged


def _save_settings(values: Dict[str, Any]) -> None:
    from core import storage

    try:
        storage._save(_settings_path(), values)    # noqa: SLF001 - same package
    except Exception:
        log.warning("Không lưu được cài đặt", exc_info=True)


# ── payload helpers ──────────────────────────────────────────────────────────


def _route_payload(points: List[Coord], snap) -> dict:
    """
    One shape for "the current route", used by every method that changes it.

    `draw` is the simplified geometry: a snapped cross-country route is half a
    million vertices and the map must never be handed those directly. The
    simplification is `core.geo`'s, already computed during the snap.
    """
    from core.geo import haversine, simplify_for_drawing

    if snap is not None:
        geometry = snap.points
        draw = snap.draw_points or simplify_for_drawing(geometry)
        length = sum(haversine(geometry[i - 1], geometry[i])
                     for i in range(1, len(geometry)))
        return {
            "waypoints": points,
            "draw": draw,
            "length_m": round(length, 1),
            "snapped": True,
            "engine": snap.engine,
            "legs": snap.total_legs,
            "failed_legs": snap.failed_legs,
            "sea_legs": snap.sea_legs,
            "summary": snap.summary(),
        }
    length = sum(haversine(points[i - 1], points[i])
                 for i in range(1, len(points)))
    return {
        "waypoints": points,
        "draw": points,
        "length_m": round(length, 1),
        "snapped": False,
        "engine": "",
        "legs": max(0, len(points) - 1),
        "failed_legs": 0,
        "sea_legs": 0,
        "summary": "",
    }


def _device_meta(device: dict) -> str:
    bits = []
    if device.get("os"):
        bits.append(f"{'iOS' if device.get('platform') == 'ios' else 'Android'} "
                    f"{device['os']}")
    link = device.get("link")
    if link:
        bits.append("WiFi" if link == "wifi" else "USB")
    if device.get("ip"):
        bits.append(device["ip"])
    return " · ".join(bits) or "đã chọn"
