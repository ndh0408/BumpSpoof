"""
engine.py — the movement engine.

Runs on its own thread and drives one transport. It advances a position over
real elapsed time (so speed is honoured exactly and can change live), applies
the noise layer, and pushes each fix to the device. Three modes:

  ROUTE   — follow a Polyline at a target speed (loop / ping-pong optional)
  STATIC  — hold one spot (keeps refreshing so the fix stays "live")
  MANUAL  — walk from the current spot under joystick/keyboard control

The device is refreshed every tick even when standing still, because some apps
treat a stale mock fix as "GPS lost".

Lifecycle is a single `EngineState` rather than a handful of booleans, and each
worker carries a *generation* stamped at start. `stop()` bumps the generation,
so a worker that is wedged inside a slow transport call can never push another
fix once it wakes up — even if the join timed out and a new run has begun. That
is the property the old code lacked: a `stop()` whose join expired left the old
thread alive and free to keep sending, and the next `start()` then ran a second
worker against the same device.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Callable, List, Optional

from .geo import Coord, destination
from .models import EngineState, can_transition
from .noise import GpsNoise
from .route import Polyline

DEFAULT_ALTITUDE = 10.0  # only used when no terrain profile is available


@dataclass
class StayProfile:
    """
    "Giữ vị trí lâu" — how STATIC mode behaves when the user wants a long hold.

    Stay is NOT a second engine mode: it is STATIC plus this profile, so there
    is still exactly one simulation worker and one cadence source. The timer
    is informational by default — expiring shows a toast and playback keeps
    holding the spot until the user presses Stop (`continue_after_timer`).
    """

    enabled: bool = False
    #: Total hold time in seconds; None/<=0 means no limit (hold until Stop).
    duration_seconds: Optional[float] = None
    #: Seconds between fixes while holding. Slower than the moving tick on
    #: purpose: nothing is moving, and some apps treat a stale fix as GPS loss,
    #: so we refresh gently instead of hammering the link. Never touches the
    #: ROUTE cadence, which keeps its own speed-based schedule.
    tick_seconds: float = 1.5
    #: Completion already announced? One toast per anchor, never per tick.
    _announced: bool = False

    def arm(self) -> None:
        """Start (or restart) a hold: clear the announcement, keep settings."""
        self._announced = False

# A dropped link is normal on a long trip: the screen locks, WiFi roams, the
# phone walks out of range. Give it minutes, not seconds, before declaring the
# trip over — the engine keeps its place on the route the whole time.
RECONNECT_BASE_DELAY = 2.0
RECONNECT_MAX_DELAY = 60.0
# A budget in seconds, not a number of attempts: what matters is "how long are
# we willing to wait for the phone to come back", and that is what someone
# leaving a trip running overnight cares about. Half an hour rides out a router
# reboot or a long WiFi sulk without pretending a dead setup will heal.
RECONNECT_BUDGET = 1800.0
RECONNECT_BACKOFF = 1.8

TICK = 0.5        # default seconds between fixes (slow speeds)
MIN_TICK = 0.12   # fastest we're willing to push the transport
MAX_STEP_M = 12.0  # keep each fix within ~12 m of the last one

#: How long `stop()` waits for the worker before giving up on a clean exit.
#: Expiring is not a correctness problem any more — the generation guard makes
#: the abandoned worker inert — but it is worth logging.
STOP_JOIN_TIMEOUT = 5.0

_PAUSE_POLL = 0.1  # how often a paused worker re-checks for resume/stop


def tick_for(speed_ms: float) -> float:
    """
    Pick a send interval so consecutive fixes stay close together.

    A fix that lands 80 m from the previous one reads as a *teleport* to the
    phone's location stack — Core Location snaps the pin instead of animating
    a drive. Sending more often at high speed keeps the jump small enough that
    iOS/Android interpolate it as real movement.
    """
    if speed_ms <= 0:
        return TICK
    return max(MIN_TICK, min(TICK, MAX_STEP_M / speed_ms))


class Mode:
    ROUTE = "route"
    STATIC = "static"
    MANUAL = "manual"


class SpoofEngine:
    def __init__(self, transport, on_update: Callable, on_state: Callable):
        self.transport = transport
        self._on_update = on_update      # (fix: dict, meta: dict) -> None
        self._on_state = on_state        # (text: str, kind: str) -> None

        self.noise = GpsNoise(4.0)
        self.speed_ms = 10.0
        self.multiplier = 1.0
        self.loop = False
        self.pingpong = False
        self.walk_speed = 1.3            # m/s, joystick full deflection
        # Per-run reconnect budget. None means keep trying until the user stops.
        self.reconnect_budget_s: Optional[float] = RECONNECT_BUDGET

        self._mode = Mode.STATIC
        self._poly: Optional[Polyline] = None
        self._traveled = 0.0
        self._direction = 1
        self._done = False

        self._current: Coord = (16.0, 107.5)
        self._heading = 0.0
        self._joystick = (0.0, 0.0)      # (heading_deg, magnitude 0..1)

        # Terrain height along the route, and the pauses taken at waypoints.
        self.elevation = None
        self.rest_seconds = 0.0
        self._rest_at: List[float] = []
        self._rest_done: set = set()
        # Seconds of rest still owed. Held as a *remaining* duration rather
        # than an absolute deadline so that pausing the trip also pauses the
        # coffee break instead of letting it tick away in the background.
        self._rest_left = 0.0
        self._rest_reason = ""
        # Long-haul schedule. Disabled unless configure_schedule() enables it.
        self._break_every_s = 0.0
        self._break_duration_s = 0.0
        self._sleep_every_s = 0.0
        self._sleep_duration_s = 0.0
        self._drive_since_break = 0.0
        self._drive_since_sleep = 0.0

        self._state = EngineState.IDLE
        self._generation = 0
        self._lock = threading.RLock()
        self._wake = threading.Event()   # lets stop() cut a sleep short
        self._thread: Optional[threading.Thread] = None
        # Monotonic time of the last fix the device actually accepted. The
        # reconnect budget is measured from here, not from the start of each
        # reconnect — see _reconnect().
        self._last_progress = 0.0

        # ── stay + fix telemetry (all monotonic; single writer = the worker) ──
        self.stay = StayProfile()
        # Counters. `successful` counts confirmed fixes when the transport can
        # ack (companion protocol v2), otherwise it counts *sent* fixes and is
        # labelled best_effort — never presented as device-confirmed.
        self.successful_fix_total = 0
        self.failed_fix_total = 0
        self.unconfirmed_fix_total = 0
        self.consecutive_successful = 0
        # Monotonic anchors.
        self._fix_streak_anchor = 0.0     # start of the current success streak
        self._stay_anchor = 0.0           # when the current target was chosen
        self.last_success_monotonic = 0.0
        # Reconnect visibility for the HUD ("Đang kết nối lại… lần thử N").
        self.reconnecting = False
        self.reconnect_attempts = 0
        #: Absolute monotonic deadline while reconnecting; None = unlimited.
        self._reconnect_deadline: Optional[float] = None
        # Machine-readable reason for the most recent drop (ErrorCode.value).
        self.last_error_code: str = ""

    # ── state machine ────────────────────────────────────────────────────────

    @property
    def state(self) -> EngineState:
        with self._lock:
            return self._state

    def _set_state(self, dst: EngineState) -> bool:
        """
        Move to `dst` if the machine allows it. Caller must hold the lock.

        Returns False for a rejected transition instead of raising: the losing
        side of a stop/finish race should quietly stand down, not explode.
        """
        if not can_transition(self._state, dst):
            return False
        self._state = dst
        return True

    @property
    def running(self) -> bool:
        """True while a run is in progress (including paused/reconnecting)."""
        return self.state.is_active

    @property
    def paused(self) -> bool:
        return self.state is EngineState.PAUSED

    # ── configuration ────────────────────────────────────────────────────────

    @property
    def current(self) -> Coord:
        with self._lock:
            return self._current

    def set_route(self, points: List[Coord], rest_stops: Optional[List[float]] = None,
                  elevation=None) -> None:
        if not points:
            raise ValueError("set_route cần ít nhất 1 điểm.")
        with self._lock:
            self._poly = Polyline([tuple(p) for p in points])
            self._traveled = 0.0
            self._direction = 1
            self._done = False
            self._mode = Mode.ROUTE
            self._current = tuple(points[0])
            self.elevation = elevation
            # Skip the start and the finish: pausing before you set off, or
            # after you've arrived, isn't a rest stop.
            length = self._poly.length
            self._rest_at = sorted(
                d for d in (rest_stops or []) if 0 < d < length
            )
            self._rest_done = set()
            self._rest_left = 0.0
            self._rest_reason = ""
            self._drive_since_break = 0.0
            self._drive_since_sleep = 0.0
            self.noise.reset()

    def set_static(self, coord: Coord) -> None:
        with self._lock:
            self._current = tuple(coord)
            self._mode = Mode.STATIC
            self._joystick = (0.0, 0.0)
            self.noise.reset()
            # A new target restarts the hold timer — stay_elapsed measures how
            # long the USER has kept THIS spot, not how long the engine ran.
            self._stay_anchor = time.monotonic()
            if self.stay.enabled:
                self.stay.arm()

    def configure_schedule(self, break_every_s: float = 0.0,
                           break_duration_s: float = 0.0,
                           sleep_every_s: float = 0.0,
                           sleep_duration_s: float = 0.0) -> None:
        """Configure automatic breaks/sleep for a long route."""
        with self._lock:
            self._break_every_s = max(0.0, float(break_every_s))
            self._break_duration_s = max(0.0, float(break_duration_s))
            self._sleep_every_s = max(0.0, float(sleep_every_s))
            self._sleep_duration_s = max(0.0, float(sleep_duration_s))

    def snapshot(self) -> dict:
        """Serializable progress used to resume after an app/device restart."""
        with self._lock:
            return {
                "mode": self._mode,
                "current": [float(self._current[0]), float(self._current[1])],
                "traveled_m": float(self._traveled),
                "direction": int(self._direction),
                "rest_left_s": float(self._rest_left),
                "rest_reason": self._rest_reason,
                "rest_done_m": sorted(float(d) for d in self._rest_done),
                "drive_since_break_s": float(self._drive_since_break),
                "drive_since_sleep_s": float(self._drive_since_sleep),
            }

    def restore_progress(self, data: dict) -> None:
        """Restore a validated checkpoint after set_route()/set_static()."""
        if not isinstance(data, dict):
            return
        with self._lock:
            if self._mode == Mode.ROUTE and self._poly is not None:
                try:
                    traveled = float(data.get("traveled_m", 0.0))
                except (TypeError, ValueError):
                    traveled = 0.0
                self._traveled = max(0.0, min(self._poly.length, traveled))
                self._direction = -1 if data.get("direction") == -1 else 1
                self._done = False
                coord, heading = self._poly.sample(self._traveled)
                self._current, self._heading = coord, heading
                raw_done = data.get("rest_done_m", [])
                if isinstance(raw_done, (list, tuple)):
                    self._rest_done = {
                        float(d) for d in raw_done
                        if isinstance(d, (int, float)) and 0 <= float(d) <= self._poly.length
                    }
            else:
                raw = data.get("current")
                if isinstance(raw, (list, tuple)) and len(raw) == 2:
                    try:
                        lat, lon = float(raw[0]), float(raw[1])
                    except (TypeError, ValueError):
                        pass
                    else:
                        if -90 <= lat <= 90 and -180 <= lon <= 180:
                            self._current = (lat, lon)
            self._rest_left = max(0.0, float(data.get("rest_left_s", 0.0) or 0.0))
            self._rest_reason = str(data.get("rest_reason", "") or "")
            self._drive_since_break = max(
                0.0, float(data.get("drive_since_break_s", 0.0) or 0.0))
            self._drive_since_sleep = max(
                0.0, float(data.get("drive_since_sleep_s", 0.0) or 0.0))

    def teleport(self, coord: Coord) -> None:
        """Jump instantly to a spot and hold it (switches to free/standing)."""
        self.set_static(coord)

    def set_joystick(self, heading_deg: float, magnitude: float) -> None:
        with self._lock:
            self._joystick = (heading_deg % 360.0, max(0.0, min(1.0, magnitude)))
            if magnitude > 0 and self._mode in (Mode.STATIC, Mode.MANUAL):
                self._mode = Mode.MANUAL

    # ── lifecycle ─────────────────────────────────────────────────────────────

    def _reset_session_counters(self) -> None:
        """Zero every per-run telemetry value. Caller must hold the lock."""
        now = time.monotonic()
        self.successful_fix_total = 0
        self.failed_fix_total = 0
        self.unconfirmed_fix_total = 0
        self.consecutive_successful = 0
        self._fix_streak_anchor = now
        self._stay_anchor = now
        self.last_success_monotonic = 0.0
        self.reconnecting = False
        self.reconnect_attempts = 0
        self._reconnect_deadline = None
        self.last_error_code = ""

    def start(self) -> bool:
        """
        Begin playback. Returns False if a run is already in progress.

        The check and the state change happen under one lock, so two threads
        racing to press Play cannot both win and spawn a worker each.
        """
        with self._lock:
            if self._state.is_active:
                return False
            if not self._set_state(EngineState.STARTING):
                return False
            self._generation += 1
            generation = self._generation
            self._wake.clear()
            # A new simulation session starts every counter from zero: totals,
            # the fix streak, the hold timer and any stale drop reason from
            # the previous run belong to that run, not this one.
            self._reset_session_counters()
            if self.stay.enabled:
                self.stay.arm()
            thread = threading.Thread(
                target=self._run, args=(generation,),
                name=f"bumpspoof-engine-{generation}", daemon=True,
            )
            self._thread = thread
        thread.start()
        return True

    def pause(self, value: bool = True) -> None:
        with self._lock:
            if value and self._state is EngineState.RUNNING:
                self._set_state(EngineState.PAUSED)
            elif not value and self._state is EngineState.PAUSED:
                self._set_state(EngineState.RUNNING)
        self._wake.set()

    def resume(self) -> None:
        self.pause(False)

    def stop(self, timeout: float = STOP_JOIN_TIMEOUT) -> None:
        """
        End the run and make the worker inert, whether or not it exits in time.

        Bumping the generation is the part that matters: a worker stuck in a
        20-second transport call will find its generation stale the moment it
        returns and will exit without pushing anything further. The join is
        best-effort politeness on top of that guarantee.
        """
        with self._lock:
            thread = self._thread
            if self._state.is_terminal and thread is None:
                self._state = EngineState.IDLE
                self.reconnecting = False
                return
            self._generation += 1          # every live worker is now stale
            self._set_state(EngineState.STOPPING)
            self._thread = None
            self.reconnecting = False
        self._wake.set()

        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=timeout)

        with self._lock:
            self._set_state(EngineState.IDLE)
            self._wake.clear()

    def _is_current(self, generation: int) -> bool:
        """Is this worker still the one in charge?"""
        with self._lock:
            return self._generation == generation

    def _sleep(self, seconds: float, generation: int) -> bool:
        """
        Sleep, but wake immediately on stop/pause. False means "stand down".

        Using an Event instead of time.sleep() is what makes Stop feel instant
        during a 60-second reconnect backoff.
        """
        if seconds > 0:
            self._wake.wait(seconds)
        return self._is_current(generation)

    # ── main loop ─────────────────────────────────────────────────────────────

    def _run(self, generation: int) -> None:
        with self._lock:
            if self._generation != generation:
                return                      # stopped before we even started
            self._set_state(EngineState.RUNNING)

        last = time.monotonic()
        # Absolute deadline for the next fix, so latency in one tick does not
        # accumulate into a slow, drifting clock over a multi-hour trip.
        next_due = last
        self._last_progress = last      # the reconnect budget starts counting here
        try:
            while self._is_current(generation):
                if self.state is EngineState.PAUSED:
                    self._wake.wait(_PAUSE_POLL)
                    self._wake.clear()
                    last = time.monotonic()
                    next_due = last
                    continue

                now = time.monotonic()
                dt = min(now - last, 1.0)   # clamp so a lag spike can't teleport us
                last = now

                fix = self._advance(dt)
                if fix is None:             # route finished, no loop
                    self._finish(generation, "Hoàn thành tuyến.", "done",
                                 EngineState.DONE)
                    return

                noisy = self.noise.apply(fix)
                ok = self._push(noisy, generation)
                if ok is None:              # stopped mid-push
                    return
                if not ok:
                    if not self._reconnect(generation):
                        if self._is_current(generation):
                            self._finish(
                                generation,
                                "Mất kết nối thiết bị quá lâu — đã dừng.", "error",
                                EngineState.ERROR)
                        return
                    # Reconnecting took real time; don't let that gap teleport
                    # the dot forward, and restart the send cadence from now.
                    last = time.monotonic()
                    next_due = last

                self._emit_update(noisy)

                # Stay mode: announce once when the requested hold time is up,
                # then KEEP holding — the timer informs, it does not stop.
                self._check_stay_timer()

                # Keep a steady send rate. Advancing an absolute deadline (as
                # opposed to sleeping a fixed interval) means tunnel latency is
                # absorbed rather than added, so the phone's speedometer stays
                # honest over a long run.
                tick = self._current_tick(noisy)
                next_due += tick
                delay = next_due - time.monotonic()
                if delay < -tick:
                    next_due = time.monotonic()   # fell far behind; resynchronise
                if not self._sleep(max(0.0, delay), generation):
                    return
                self._wake.clear()
        except Exception as exc:            # a worker must never die silently
            self._finish(generation, f"Lỗi bộ điều khiển: {type(exc).__name__}: {exc}",
                         "error", EngineState.ERROR)
            raise

    def _current_tick(self, noisy: dict) -> float:
        """
        Seconds until the next fix is due.

        ROUTE/MANUAL keep the speed-driven cadence (`tick_for`). STATIC only
        overrides it when a Stay profile asks for its gentler refresh rate —
        the moving tick must never slow down because stay happens to be armed.
        """
        speed = noisy.get("speed", 0.0)
        if (speed <= 0 and self.stay.enabled
                and self.stay.tick_seconds > 0):
            return max(MIN_TICK, float(self.stay.tick_seconds))
        return tick_for(speed)

    def _check_stay_timer(self) -> None:
        """Toast once when the requested hold duration has elapsed."""
        with self._lock:
            if not self.stay.enabled or self.stay._announced:
                return
            duration = self.stay.duration_seconds
            if not duration or duration <= 0 or self._stay_anchor <= 0.0:
                return
            elapsed = time.monotonic() - self._stay_anchor
            if elapsed < duration:
                return
            self.stay._announced = True      # exactly one announcement per hold
        # Deliberately kind "ok", never "done": "done" would make the bridge
        # stop the run, and Stay's contract is to keep holding until Stop.
        self._emit_state("Đã hoàn tất thời gian giữ vị trí — vẫn đang giữ. "
                         "Bấm Dừng khi muốn khôi phục GPS thật.", "ok")

    def _push(self, noisy: dict, generation: int) -> Optional[bool]:
        """
        Hand one fix to the transport. None means "we were stopped, give up".

        The generation is re-checked immediately before the call so a stopped
        engine cannot push one last fix after the user asked it not to.
        """
        if not self._is_current(generation):
            return None
        try:
            ok = bool(self.transport.send_location(
                noisy["lat"], noisy["lon"], noisy["altitude"],
                noisy["accuracy"], noisy["bearing"], noisy["speed"],
            ))
        except Exception:
            # A transport that raises rather than returning False is still just
            # a dropped link as far as playback is concerned.
            ok = False
        self._record_fix_outcome(ok)
        if ok:
            self._last_progress = time.monotonic()
        return ok

    def _record_fix_outcome(self, ok: bool) -> None:
        """
        Feed the telemetry counters. One writer (the engine worker), reads are
        lock-guarded in telemetry()/meta.

        Ack-capable links split sent vs applied: only an acked fix counts as
        successful; a rejection counts as failed and breaks the streak. Links
        without acks count a successful SEND as best-effort — honest about what
        we know, never pretending the phone confirmed anything.
        """
        now = time.monotonic()
        with self._lock:
            if not ok:
                self.failed_fix_total += 1
                self.consecutive_successful = 0
                code = ""
                status_fn = getattr(self.transport, "backend_status", None)
                if callable(status_fn):
                    try:
                        code = str(status_fn().get("last_error_code") or "")
                    except Exception:
                        code = ""
                if not code:
                    from .transport.status import ErrorCode
                    code = ErrorCode.DEVICE_DISCONNECTED.value
                self.last_error_code = code
                return
            accepted = getattr(self.transport, "last_send_accepted", None)
            supports_ack = bool(getattr(self.transport, "supports_ack", False))
            if supports_ack and accepted is False:
                # Sent fine but the phone refused it — a failure, not a fix.
                self.failed_fix_total += 1
                self.consecutive_successful = 0
                from .transport.status import ErrorCode
                self.last_error_code = ErrorCode.LOCATION_REJECTED.value
                return
            if supports_ack and accepted is None:
                # No ack yet within the short wait: unconfirmed, not failed.
                self.unconfirmed_fix_total += 1
            else:
                self.successful_fix_total += 1
                if self.consecutive_successful == 0:
                    self._fix_streak_anchor = now
                self.consecutive_successful += 1
                self.last_success_monotonic = now

    def _emit_update(self, noisy: dict) -> None:
        try:
            self._on_update(noisy, self._meta())
        except Exception:
            pass    # a broken UI callback must not end the trip

    def _emit_state(self, text: str, kind: str) -> None:
        try:
            self._on_state(text, kind)
        except Exception:
            pass

    def _finish(self, generation: int, text: str, kind: str,
                final: EngineState) -> None:
        """Land in a terminal state exactly once, then tell the UI."""
        with self._lock:
            if self._generation != generation:
                return                      # a stop already claimed this run
            self._set_state(final)
            self._thread = None
        self._emit_state(text, kind)

    def _advance(self, dt: float) -> Optional[dict]:
        with self._lock:
            mode = self._mode
            if mode == Mode.ROUTE and self._poly is not None:
                return self._advance_route(dt)
            if mode == Mode.MANUAL:
                return self._advance_manual(dt)
            return self._advance_static()

    def _advance_route(self, dt: float) -> Optional[dict]:
        if self._done:
            return None
        poly = self._poly
        assert poly is not None             # guarded by _advance

        # Sitting at a rest stop: hold position, report zero speed. A real
        # traveller stops at the places they went to see.
        if self._rest_left > 0.0:
            self._rest_left = max(0.0, self._rest_left - dt)
            if self._rest_left == 0.0:
                self._rest_reason = ""
            coord, _ = poly.sample(self._traveled)
            self._current = coord
            return self._fix(coord, self._heading, 0.0)

        # A long automatic journey alternates driving, short breaks and sleep.
        # Thresholds are checked before advancing so the resting fix is sent at
        # the exact last accepted coordinate, never one step farther on.
        if (self._sleep_every_s > 0 and self._sleep_duration_s > 0
                and self._drive_since_sleep >= self._sleep_every_s):
            self._rest_left = self._sleep_duration_s
            self._rest_reason = "sleep"
            self._drive_since_sleep = 0.0
            self._drive_since_break = 0.0
            coord, _ = poly.sample(self._traveled)
            self._current = coord
            return self._fix(coord, self._heading, 0.0)
        if (self._break_every_s > 0 and self._break_duration_s > 0
                and self._drive_since_break >= self._break_every_s):
            self._rest_left = self._break_duration_s
            self._rest_reason = "break"
            self._drive_since_break = 0.0
            coord, _ = poly.sample(self._traveled)
            self._current = coord
            return self._fix(coord, self._heading, 0.0)

        step = self.speed_ms * self.multiplier * dt * self._direction
        nxt = self._traveled + step

        # Did this step carry us past a waypoint we haven't stopped at yet?
        if self.rest_seconds > 0 and self._direction > 0:
            for d in self._rest_at:
                if d in self._rest_done:
                    continue
                if self._traveled < d <= nxt:
                    self._traveled = d
                    self._rest_done.add(d)
                    self._rest_left = self.rest_seconds
                    self._rest_reason = "waypoint"
                    coord, heading = poly.sample(d)
                    self._current = coord
                    self._heading = heading
                    return self._fix(coord, heading, 0.0)

        self._traveled += step
        moved_s = max(0.0, dt)
        self._drive_since_break += moved_s
        self._drive_since_sleep += moved_s

        # Guard on direction so the "reached the end" / "back at the start"
        # checks only fire for the edge we're actually moving toward — at the
        # very first tick traveled == 0 while heading forward, which must NOT
        # count as "returned to start".
        if self._direction > 0 and self._traveled >= poly.length:
            if self.pingpong:
                self._traveled = poly.length
                self._direction = -1
            elif self.loop:
                self._traveled = 0.0
                self._rest_done = set()     # a new lap earns its stops again
            else:
                self._traveled = poly.length
                self._done = True
        elif self._direction < 0 and self._traveled <= 0:
            if self.loop:
                self._traveled = 0.0
                self._direction = 1
                self._rest_done = set()
            else:
                self._traveled = 0.0
                self._done = True   # ping-pong (no loop): stop after the return

        coord, heading = poly.sample(self._traveled)
        self._current = coord
        self._heading = heading
        moving = not self._done
        return self._fix(coord, heading,
                         self.speed_ms * self.multiplier if moving else 0.0)

    def _advance_manual(self, dt: float) -> dict:
        heading, mag = self._joystick
        speed = self.walk_speed * mag
        if mag > 0:
            self._current = destination(self._current, heading, speed * dt)
            self._heading = heading
        return self._fix(self._current, self._heading, speed)

    def _advance_static(self) -> dict:
        return self._fix(self._current, self._heading, 0.0)

    def _fix(self, coord: Coord, heading: float, speed: float) -> dict:
        """One outgoing fix, with the terrain height for wherever we are."""
        alt = DEFAULT_ALTITUDE
        # The elevation profile is indexed by distance *along the route*, so it
        # only means anything in ROUTE mode. Walking freely with the joystick
        # used to report the height of the route's starting point regardless of
        # where you had actually wandered to.
        if self.elevation is not None and self._mode == Mode.ROUTE:
            try:
                alt = self.elevation.at(self._traveled)
            except Exception:
                alt = DEFAULT_ALTITUDE
        return {
            "lat": coord[0], "lon": coord[1],
            "bearing": heading, "speed": speed, "altitude": alt,
        }

    def _meta(self) -> dict:
        """Progress snapshot for the UI. Taken under the lock: reading
        `_traveled` against a `_poly` that `set_route` had just replaced could
        report a percentage above 100."""
        with self._lock:
            length = self._poly.length if self._poly else 0.0
            pct = 0
            if self._mode == Mode.ROUTE and length > 0:
                pct = int(max(0.0, min(1.0, self._traveled / length)) * 100)
            resting = self._rest_left > 0.0
            speed = self.speed_ms * self.multiplier
            remain = 0.0
            if self._mode == Mode.ROUTE and length > 0 and speed > 0:
                # Distance still to cover before the route ends. Going forward
                # that is the run to the far end; on the return leg (ping-pong)
                # it is the run back down to the start, i.e. what we have
                # already travelled.
                remaining_m = (length - self._traveled) if self._direction > 0 \
                    else self._traveled
                remain = max(0.0, remaining_m) / speed
            return {"mode": self._mode, "pct": pct, "eta_s": remain,
                    "resting": resting, "traveled_m": self._traveled,
                    "length_m": length, "state": self._state.value,
                    "rest_reason": self._rest_reason,
                    "rest_left_s": self._rest_left,
                    # Stay + fix telemetry — the HUD updates from these every
                    # fix; the full snapshot lives in telemetry().
                    "successful_fix_total": self.successful_fix_total,
                    "failed_fix_total": self.failed_fix_total,
                    "unconfirmed_fix_total": self.unconfirmed_fix_total,
                    "consecutive_successful": self.consecutive_successful,
                    "fix_counting":
                        "ack" if getattr(self.transport, "supports_ack", False)
                        else "best_effort",
                    "stay_enabled": self.stay.enabled,
                    "stay_elapsed_s": (max(0.0, time.monotonic() - self._stay_anchor)
                                       if self.stay.enabled
                                       and self._stay_anchor > 0.0 else 0.0),
                    "reconnecting": self.reconnecting,
                    "reconnect_attempts": self.reconnect_attempts}

    def _reconnect(self, generation: int) -> bool:
        """
        Keep trying to re-establish the transport, backing off as we go.

        Two quick attempts used to be the whole budget — about six seconds —
        so an ordinary blip (screen locks, WiFi roams, phone briefly out of
        range) ended the trip. Real interruptions are usually tens of seconds,
        so retry for minutes with exponential backoff, and keep the route
        position untouched meanwhile: when the link returns, playback simply
        carries on from where it stopped.

        The budget is measured from the **last fix the device accepted**, not
        from the start of this call. Measuring per call let a transport whose
        `connect()` succeeds while its pushes never land — precisely the iOS
        stall shape, where the tunnel rebuilds but nothing reaches the phone —
        cycle reconnect → push → fail → reconnect forever, each round handed a
        fresh half hour. The trip was dead and the app said "running"
        indefinitely. Anchoring the deadline to real progress makes the budget
        mean what it says: how long we will go without a fix landing.
        """
        with self._lock:
            if self._generation != generation:
                return False
            self._set_state(EngineState.RECONNECTING)
            # Telemetry: the link is down and we are working on it. The fix
            # streak is broken by definition — reconnecting succeeded later
            # starts a fresh one — but stay_elapsed keeps counting: the user
            # still wants THIS spot held, and a blip must not restart their
            # hold timer.
            self.consecutive_successful = 0
            self.reconnecting = True

        delay = RECONNECT_BASE_DELAY
        anchor = self._last_progress or time.monotonic()
        budget = self.reconnect_budget_s
        deadline = None if budget is None or budget <= 0 else anchor + budget
        with self._lock:
            self._reconnect_deadline = deadline
        attempt = 0
        while deadline is None or time.monotonic() < deadline:
            if not self._is_current(generation):
                return False
            attempt += 1
            with self._lock:
                self.reconnect_attempts = attempt
            if deadline is None:
                detail = "tự nối lại tới khi bấm dừng"
            else:
                left = max(0.0, (deadline - time.monotonic()) / 60.0)
                detail = f"còn kiên nhẫn {left:.0f} phút"
            self._emit_state(
                f"Mất kết nối — thử lại lần {attempt} (chờ {delay:.0f}s, "
                f"{detail})… tuyến giữ nguyên vị trí.", "warn")
            try:
                # Rebuilding a dead link must not explicitly clear the last
                # simulated fix. iOS normally keeps that coordinate while the
                # cable/tunnel is absent, then receives the same fix again as
                # soon as reconnect succeeds.
                try:
                    self.transport.disconnect(clear_location=False)
                except TypeError:
                    self.transport.disconnect()
            except Exception:
                pass

            # One interruptible wait, so Stop is instant even mid-backoff.
            self._wake.clear()
            if not self._sleep(delay, generation):
                return False

            try:
                connected = bool(self.transport.connect())
            except Exception:
                connected = False
            if connected:
                with self._lock:
                    if self._generation != generation:
                        return False
                    self._set_state(EngineState.RUNNING)
                    self.reconnecting = False
                    self._reconnect_deadline = None
                self._emit_state(f"Đã kết nối lại (lần {attempt}). Đi tiếp.", "ok")
                return True
            delay = min(delay * RECONNECT_BACKOFF, RECONNECT_MAX_DELAY)
        with self._lock:
            self.reconnecting = False
        return False

    # ── telemetry ─────────────────────────────────────────────────────────────

    def telemetry(self) -> dict:
        """
        One live snapshot for the HUD: hold timer, fix counters, link state.

        All durations come from time.monotonic() so a wall-clock change (NTP
        sync, DST, the user dragging the clock) cannot bend them. Transport
        details are merged by the caller (ui_bridge), which knows which
        backend_status() to ask.
        """
        now = time.monotonic()
        with self._lock:
            stay = self.stay
            duration = stay.duration_seconds if stay.enabled else None
            stay_elapsed = (now - self._stay_anchor
                            if self._stay_anchor > 0.0 and stay.enabled else 0.0)
            stay_remaining = None
            if duration and duration > 0:
                stay_remaining = max(0.0, duration - stay_elapsed)
            continuous_fix_s = (now - self._fix_streak_anchor
                                if self.consecutive_successful > 0 else 0.0)
            since_last_fix = (now - self.last_success_monotonic
                              if self.last_success_monotonic > 0.0 else None)
            reconnect_left = None
            if self.reconnecting and self._reconnect_deadline is not None:
                reconnect_left = max(0.0, self._reconnect_deadline - now)
            return {
                "state": self._state.value,
                "mode": self._mode,
                "successful_fix_total": self.successful_fix_total,
                "failed_fix_total": self.failed_fix_total,
                "unconfirmed_fix_total": self.unconfirmed_fix_total,
                "consecutive_successful": self.consecutive_successful,
                "fix_counting":
                    "ack" if getattr(self.transport, "supports_ack", False)
                    else "best_effort",
                "seconds_since_last_fix": since_last_fix,
                "continuous_fix_s": continuous_fix_s,
                "stay_enabled": stay.enabled,
                "stay_duration_s": duration,
                "stay_elapsed_s": max(0.0, stay_elapsed),
                "stay_remaining_s": stay_remaining,
                "reconnecting": self.reconnecting,
                "reconnect_attempts": self.reconnect_attempts,
                "reconnect_remaining_s": reconnect_left,   # None = unlimited
                "last_error_code": self.last_error_code,
            }
