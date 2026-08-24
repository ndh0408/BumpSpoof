"""
dispatcher.py — the one legal bridge from a worker thread back to Tk.

Tcl is not thread-safe, and neither is Tkinter's `after()`. It happens to work
most of the time under CPython's GIL, which is exactly what makes it dangerous:
the failure is a rare interpreter-level crash with no Python traceback, so it
looks like a hardware problem rather than a threading bug.

The safe shape is the classic one — workers put callables on a queue, and a
single repeating poll on the Tk main thread drains it:

    dispatcher = UiDispatcher(root)
    dispatcher.start()
    ...
    dispatcher.post(lambda: label.configure(text="xong"))   # from any thread

`post_latest` exists for the position stream. The engine emits up to eight
fixes a second and the canvas cannot redraw that fast; coalescing on a key
keeps only the newest pending update for that key, so the UI stays current
without queueing work it will never catch up on.
"""

from __future__ import annotations

import queue
import threading
import tkinter
from typing import Any, Callable, Dict, Optional

from core.logging_setup import get_logger

log = get_logger("ui.dispatcher")


class UiDispatcher:
    """Marshals callables from worker threads onto the Tk main thread."""

    def __init__(self, widget, interval_ms: int = 40):
        self._widget = widget
        self._interval = interval_ms
        self._queue: "queue.Queue[Callable[[], None]]" = queue.Queue()
        # Coalesced slots: at most one pending call per key, newest wins.
        self._latest: Dict[str, Callable[[], None]] = {}
        self._lock = threading.Lock()
        self._running = False
        self._after_id: Optional[str] = None
        self._on_error: Optional[Callable[[BaseException], None]] = None

    # ── lifecycle ────────────────────────────────────────────────────────────

    def start(self, on_error: Optional[Callable[[BaseException], None]] = None) -> None:
        if self._running:
            return
        self._on_error = on_error
        self._running = True
        self._schedule()

    def stop(self) -> None:
        """Stop polling and drop anything still queued."""
        self._running = False
        after_id, self._after_id = self._after_id, None
        if after_id is not None:
            try:
                self._widget.after_cancel(after_id)
            except Exception:
                pass
        with self._lock:
            self._latest.clear()
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break

    @property
    def running(self) -> bool:
        return self._running

    # ── posting (safe from any thread) ───────────────────────────────────────

    def post(self, fn: Callable[[], None]) -> None:
        """Run `fn` on the Tk thread, soon. Silently dropped once stopped."""
        if self._running:
            self._queue.put(fn)

    def post_latest(self, key: str, fn: Callable[[], None]) -> None:
        """
        Run `fn` on the Tk thread, replacing any pending call under `key`.

        For a stream of position updates this bounds the work: the UI always
        renders the newest fix and never builds a backlog it must burn through
        after the trip has moved on.
        """
        if not self._running:
            return
        with self._lock:
            self._latest[key] = fn

    # ── draining (Tk thread only) ────────────────────────────────────────────

    def _schedule(self) -> None:
        if not self._running:
            return
        try:
            self._after_id = self._widget.after(self._interval, self._drain)
        except tkinter.TclError as exc:
            # Almost always the ordinary one: the window is being torn down, so
            # Tk has already destroyed the command `after` would have queued
            # onto. That happens on every clean exit and is not worth a warning
            # in a user's log — hence debug, not warning.
            self._running = False
            log.debug("Dừng bơm cập nhật UI (cửa sổ đã đóng): %s", exc)
        except Exception:
            # Anything that is *not* a TclError is a real defect, and it is worth
            # shouting about: setting _running = False here kills the update pump
            # for the entire application. Every later post()/post_latest() is then
            # silently dropped — the map stops moving, the status line freezes,
            # buttons appear dead — with no exception surfacing anywhere, because
            # this runs on the Tk idle callback and not under any caller's try.
            # Before this log line existed, that state was indistinguishable from
            # "the engine hung", and got debugged in the wrong module.
            self._running = False
            log.warning("Bơm cập nhật UI dừng do lỗi không lường trước", exc_info=True)

    def _drain(self) -> None:
        self._after_id = None
        if not self._running:
            return

        # Bound the batch so a burst cannot freeze the event loop: whatever is
        # left simply waits for the next tick, 40 ms away.
        for _ in range(64):
            try:
                fn = self._queue.get_nowait()
            except queue.Empty:
                break
            self._invoke(fn)

        with self._lock:
            pending = list(self._latest.values())
            self._latest.clear()
        for fn in pending:
            self._invoke(fn)

        self._schedule()

    def _invoke(self, fn: Callable[[], None]) -> None:
        try:
            fn()
        except Exception as exc:
            # One bad callback must not kill the pump — that would freeze every
            # future update in the app.
            if self._on_error is not None:
                try:
                    self._on_error(exc)
                except Exception:
                    pass


def snapshot(getters: Dict[str, Callable[[], Any]]) -> Dict[str, Any]:
    """
    Read a set of Tk variables **on the Tk thread** into a plain dict.

    Worker threads must not call `.get()` on a Tk variable: it re-enters the
    Tcl interpreter from the wrong thread. Taking one snapshot before the work
    starts also makes the run deterministic — a route no longer changes speed
    halfway through planning because somebody nudged a slider.
    """
    out: Dict[str, Any] = {}
    for name, getter in getters.items():
        try:
            out[name] = getter()
        except Exception:
            # None keeps the snapshot's shape — every key the worker expects is
            # present — so one broken getter cannot abort the whole trip. But
            # None is *also* what the worker reads as "not set", and it then
            # substitutes a default: a failed speed getter silently runs the
            # whole route at the fallback speed instead of the one on the
            # slider, and the user's only evidence is that the trip felt wrong.
            # Name the key here so the log says which setting was lost, rather
            # than leaving the reader to diff the snapshot against the widgets.
            log.warning("Không đọc được thiết lập %r từ giao diện; dùng mặc định",
                        name, exc_info=True)
            out[name] = None
    return out
