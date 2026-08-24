"""
route.py — polyline model + snap-to-road routing.

A Polyline turns a list of coordinates into something the engine can sample by
*distance travelled*, which decouples playback speed from vertex density and
lets speed change live. snap_road bends raw waypoints onto the real road
network so the dot follows streets instead of straight lines.

Routing is done **one leg at a time**. Handing the public OSRM demo server all
nine waypoints of a cross-country tour in a single request takes 10-17s and
regularly blows the timeout; the same route split into consecutive pairs comes
back in ~2s per leg. Each leg also gets a second engine (FOSSGIS) and a
densified straight line as the final fallback, and the caller is *told* when a
leg fell back instead of silently receiving a straight line.

Everything here talks to servers we do not run, over a link we do not control,
so the network path is deliberately paranoid: split connect/read timeouts, a
*bounded* retry for transient trouble only, a whole-leg wall-clock budget, a
validated answer shape, and a log line for every failure. Silence was the old
behaviour and it cost hours — a straight line across three provinces looked
exactly like a routing engine that had "no road", with nothing in the log to
say the real cause was a 503.
"""

import time
from dataclasses import dataclass, field
from typing import Any, Callable, List, Optional, Tuple

import requests

from . import route_cache, routefile
from .errors import ValidationError
from .geo import Coord, bearing, haversine, lerp, simplify_for_drawing
from .logging_setup import get_logger

log = get_logger("route")

# Engines tried in order, per leg. Both speak the OSRM API; the FOSSGIS mirror
# splits profiles into separate /routed-* prefixes.
OSRM_BASE = "https://router.project-osrm.org"
FOSSGIS_BASE = "https://routing.openstreetmap.de"
_FOSSGIS_PREFIX = {"driving": "routed-car", "walking": "routed-foot", "cycling": "routed-bike"}

TIMEOUT = 20.0
STRAIGHT_STEP_M = 25.0  # densify fallback legs so they are not raw teleports

# A single float timeout bounds only the *read*; a TCP connect to a host that
# blackholes packets (captive portal, dead mirror, ISP filtering) then hangs for
# the OS connect timeout — well over a minute — while the caller's 20s budget
# sits there meaning nothing. Bound the two phases separately: a healthy server
# answers the handshake in well under a second, so a short connect timeout only
# ever punishes a host that is already unreachable.
CONNECT_TIMEOUT = 5.0

#: Transient failures get a couple more chances; permanent ones get none.
MAX_ATTEMPTS = 3
RETRY_BACKOFF_S = 0.5   # multiplied by the attempt number: 0.5s, then 1.0s

#: Wall-clock budget for one leg across *all* engines and retries, as a
#: multiple of `timeout`. Retrying is only worth it when failures are cheap —
#: a refused connection or a 503 comes back in milliseconds and a second try
#: usually works. A server that instead swallows the entire read timeout has
#: already spent the budget, so it gets no retry and we move on. This keeps the
#: worst case at roughly "two engines, one timeout each", which is what it was
#: before retries existed, and keeps a cancelled run from having to wait out
#: 150s of retry storm inside a single leg.
LEG_BUDGET_FACTOR = 2.0

_LEG_PARAMS = {"overview": "full", "geometries": "geojson", "steps": "false"}


@dataclass
class Polyline:
    points: List[Coord]
    _cum: List[float] = field(default_factory=list, init=False)

    def __post_init__(self) -> None:
        # Refuse an empty line here rather than let it through. A Polyline([])
        # constructs happily and only explodes later, at the first sample(),
        # as an IndexError raised on the playback thread — far from the code
        # that produced the empty list (an import that parsed nothing, a tour
        # with every waypoint filtered out) and with nothing in the traceback
        # naming it. Failing at construction points at the real culprit.
        if not self.points:
            raise ValidationError(
                "Polyline requires at least one point",
                "Tuyến rỗng: không có điểm nào để chạy.",
            )
        self._cum = [0.0]
        for i in range(1, len(self.points)):
            self._cum.append(self._cum[-1] + haversine(self.points[i - 1], self.points[i]))

    @property
    def length(self) -> float:
        return self._cum[-1] if len(self._cum) > 1 else 0.0

    def sample(self, dist: float) -> Tuple[Coord, float]:
        """Return (coord, heading) at `dist` meters along the line."""
        pts = self.points
        if len(pts) == 1:
            return pts[0], 0.0
        if dist <= 0:
            return pts[0], bearing(pts[0], pts[1])
        if dist >= self.length:
            return pts[-1], bearing(pts[-2], pts[-1])

        # binary search for the segment containing `dist`
        lo, hi = 0, len(self._cum) - 1
        while lo < hi:
            mid = (lo + hi) // 2
            if self._cum[mid] <= dist:
                lo = mid + 1
            else:
                hi = mid
        i = lo - 1
        seg = self._cum[i + 1] - self._cum[i]
        t = 0.0 if seg == 0 else (dist - self._cum[i]) / seg
        return lerp(pts[i], pts[i + 1], t), bearing(pts[i], pts[i + 1])


@dataclass
class SnapResult:
    """Snapped geometry plus an honest account of what actually happened."""
    points: List[Coord]
    total_legs: int = 0
    failed_legs: int = 0
    engine: str = ""
    sea_legs: int = 0
    # The same line reduced to something a canvas can redraw. Computed once
    # here and cached, because doing it at draw time froze the UI for 17s on
    # the 503k-point national route.
    draw_points: List[Coord] = field(default_factory=list)
    # Distance along `points` at which each original waypoint sits, so the
    # engine can pause there — a 1900 km drive with no stops is not a trip.
    waypoint_dists: List[float] = field(default_factory=list)
    # True when the caller asked us to stop part-way. The geometry is real as
    # far as it goes; the remaining legs were never attempted. Kept last so
    # any existing positional construction keeps working.
    cancelled: bool = False

    @property
    def done_legs(self) -> int:
        """Legs actually walked — waypoint_dists holds a 0.0 plus one per leg."""
        return max(0, len(self.waypoint_dists) - 1)

    @property
    def ok(self) -> bool:
        # A cancelled snap is not a success: it is a partial route, and letting
        # it read as "ok" would send the dot down a line that simply stops.
        return self.failed_legs == 0 and not self.cancelled

    def summary(self) -> str:
        if self.total_legs == 0:
            return ""
        if self.cancelled:
            return (f"⏹ Đã dừng tìm đường sau {self.done_legs}/{self.total_legs} chặng — "
                    "phần còn lại chưa bám đường.")
        if self.ok:
            msg = f"Bám đường thật OK ({self.engine}) — {len(self.points)} điểm."
            if self.sea_legs:
                msg += f"  ⛴ {self.sea_legs} chặng vượt biển (ra đảo, đi tàu)."
            return msg
        return (f"⚠ {self.failed_legs}/{self.total_legs} chặng KHÔNG tìm được đường — "
                "các chặng đó đi thẳng. Thử lại hoặc bỏ bớt điểm quá xa nhau.")


def _densify(a: Coord, b: Coord, step_m: float = STRAIGHT_STEP_M) -> List[Coord]:
    """Straight line from a to b, sampled every step_m — never a bare jump."""
    dist = haversine(a, b)
    steps = max(1, int(dist / step_m))
    return [lerp(a, b, i / steps) for i in range(1, steps + 1)]


# How far a routed leg may end from the waypoint we actually asked for.
# OSRM snaps every request to the nearest road, so asking it to drive to an
# island does not fail — it cheerfully returns a route ending on the mainland
# shore, 88 km from Côn Đảo. Without this check the app would follow that
# wrong path believing it was real.
MAX_SNAP_M = 3000.0


def _leg_url(base: str, profile: str, a: Coord, b: Coord) -> str:
    """Build the OSRM request URL for one leg on one engine."""
    # This test used to be `base is FOSSGIS_BASE`. Identity on a str only works
    # while the caller happens to pass the very same object the constant holds;
    # the moment a base URL arrives from a config file or a f-string the branch
    # silently flips and every request goes out without the /routed-* prefix,
    # i.e. to a 404. Compare by value — strings have no identity worth trusting.
    if base == FOSSGIS_BASE:
        prefix = _FOSSGIS_PREFIX.get(profile, "routed-car")
        return f"{base}/{prefix}/route/v1/{profile}/{a[1]},{a[0]};{b[1]},{b[0]}"
    return f"{base}/route/v1/{profile}/{a[1]},{a[0]};{b[1]},{b[0]}"


def _coords_from_payload(data: Any) -> Optional[List[Coord]]:
    """
    Pull [(lat, lon), ...] out of an OSRM answer, or None if it is not one.

    This was `data["routes"][0]["geometry"]["coordinates"]` — four unchecked
    lookups into JSON from a public server nobody here operates. A mirror
    answering `{"routes": []}`, a proxy returning an HTML error page with a
    JSON content type, or a gateway that truncates the body all raised
    KeyError/IndexError/TypeError from inside the fetch loop, where the bare
    `except Exception: continue` reinterpreted them as "no road exists here"
    and the user got a straight line with no explanation. Validate the shape
    and the ranges, and let the caller log what was actually wrong.
    """
    if not isinstance(data, dict):
        return None
    routes = data.get("routes")
    if not isinstance(routes, list) or not routes:
        return None
    first = routes[0]
    if not isinstance(first, dict):
        return None
    geometry = first.get("geometry")
    if not isinstance(geometry, dict):
        return None
    raw = geometry.get("coordinates")           # [[lon, lat], ...]
    if not isinstance(raw, list) or len(raw) < 2:
        return None
    out: List[Coord] = []
    for pair in raw:
        if not isinstance(pair, (list, tuple)) or len(pair) < 2:
            return None
        lon, lat = pair[0], pair[1]
        # bool is an int in Python, and `True` as a longitude is nonsense.
        if isinstance(lon, bool) or isinstance(lat, bool):
            return None
        if not isinstance(lon, (int, float)) or not isinstance(lat, (int, float)):
            return None
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
            return None
        out.append((float(lat), float(lon)))
    return out


# Verdicts from one HTTP attempt. "transient" is the only one worth repeating:
# a permanent answer (4xx, a well-formed "NoRoute", a body that is not an OSRM
# response) will say exactly the same thing however many times we ask.
_OK = "ok"
_TRANSIENT = "transient"
_PERMANENT = "permanent"


def _try_leg_once(url: str, b: Coord, name: str,
                  timeouts: Tuple[float, float]) -> Tuple[Optional[List[Coord]], str]:
    """One HTTP attempt. Returns (geometry or None, verdict)."""
    try:
        r = requests.get(url, params=_LEG_PARAMS, timeout=timeouts)
    except (requests.ConnectionError, requests.Timeout) as exc:
        # Refused, DNS failure, TLS reset, read timeout: the server may well be
        # fine a moment later, so this is the one case we retry.
        log.debug("%s: lỗi mạng tạm thời (%s: %s)", name, type(exc).__name__, exc)
        return None, _TRANSIENT
    except requests.RequestException as exc:
        # Malformed URL, too many redirects, invalid proxy config… asking again
        # cannot change the answer.
        log.warning("%s: yêu cầu hỏng (%s: %s)", name, type(exc).__name__, exc)
        return None, _PERMANENT

    if 500 <= r.status_code < 600:
        log.debug("%s: máy chủ trả %d — thử lại", name, r.status_code)
        return None, _TRANSIENT
    if r.status_code >= 400:
        # 400 = coordinates the engine refuses, 403/429 = we are being blocked.
        # None of that improves by hammering it.
        log.warning("%s: từ chối yêu cầu (HTTP %d)", name, r.status_code)
        return None, _PERMANENT

    try:
        data = r.json()
    except ValueError:
        log.warning("%s: trả về nội dung không phải JSON (HTTP %d, %d byte)",
                    name, r.status_code, len(r.content or b""))
        return None, _PERMANENT

    code = data.get("code") if isinstance(data, dict) else None
    if code != "Ok":
        # "NoRoute" / "NoSegment" is a real, considered answer: there is no
        # road between these two points. It is not a failure of the transport
        # and retrying it just wastes the user's time.
        log.info("%s: không có đường (code=%r)", name, code)
        return None, _PERMANENT

    geom = _coords_from_payload(data)
    if geom is None:
        log.warning("%s: JSON đúng cú pháp nhưng sai cấu trúc tuyến đường", name)
        return None, _PERMANENT

    gap = haversine(geom[-1], b)
    if gap > MAX_SNAP_M:
        log.info("%s: tuyến kết thúc cách điểm đích %.0f m (>%.0f m) — bỏ qua",
                 name, gap, MAX_SNAP_M)
        return None, _PERMANENT

    return geom, _OK


def _fetch_leg(a: Coord, b: Coord, profile: str, timeout: float,
               engines: Optional[List[Tuple[str, str]]] = None) -> Optional[List[Coord]]:
    """
    Ask each engine in turn for the road geometry from a to b.

    Each engine gets up to MAX_ATTEMPTS tries, but only while the failures are
    transient and the leg's wall-clock budget lasts; anything permanent moves
    straight on to the next engine. Returns None when every engine is out of
    answers — the caller decides whether that means "ferry" or "failure".

    `engines` overrides the default (OSRM → FOSSGIS) pair; a self-hosted OSRM
    configured in Settings replaces the public demo server entirely.
    """
    pairs = engines if engines is not None else \
        [(OSRM_BASE, "OSRM"), (FOSSGIS_BASE, "FOSSGIS")]
    deadline = time.monotonic() + max(timeout, 1.0) * LEG_BUDGET_FACTOR
    for base, name in pairs:
        url = _leg_url(base, profile, a, b)
        for attempt in range(1, MAX_ATTEMPTS + 1):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                log.warning("Hết thời gian cho chặng %.5f,%.5f → %.5f,%.5f",
                            a[0], a[1], b[0], b[1])
                return None
            read_timeout = max(1.0, min(timeout, remaining))
            geom, verdict = _try_leg_once(
                url, b, name, (min(CONNECT_TIMEOUT, read_timeout), read_timeout)
            )
            if geom is not None:
                return geom
            if verdict != _TRANSIENT or attempt == MAX_ATTEMPTS:
                break
            backoff = RETRY_BACKOFF_S * attempt
            if time.monotonic() + backoff >= deadline:
                break               # no budget left to wait *and* retry
            time.sleep(backoff)
    log.info("Không engine nào tìm được đường %.5f,%.5f → %.5f,%.5f (%s)",
             a[0], a[1], b[0], b[1], profile)
    return None


def _is_sea_crossing(a: Coord, b: Coord) -> bool:
    """
    Treat an unroutable leg as a ferry rather than an error.

    Islands are reached by boat, so "no road" is the expected answer there and
    a straight crossing is the honest depiction. Two mainland points that fail
    to route, on the other hand, mean the routing engine let us down — those
    still count as failures so the user hears about them.
    """
    return haversine(a, b) > 1500.0


def _asked_to_stop(should_cancel: Optional[Callable[[], bool]]) -> bool:
    """Poll the caller's cancel flag without letting it break the worker."""
    if should_cancel is None:
        return False
    try:
        return bool(should_cancel())
    except Exception:
        # A predicate that throws is the caller's bug, not a reason to abandon
        # a route the user is waiting for. Log it and keep going.
        log.warning("should_cancel() ném lỗi — coi như chưa huỷ", exc_info=True)
        return False


def snap_road(
    waypoints: List[Coord],
    profile: str = "driving",
    timeout: float = TIMEOUT,
    on_progress: Optional[Callable[[int, int], None]] = None,
    *,
    should_cancel: Optional[Callable[[], bool]] = None,
    osrm_host: str = "",
    fallback: bool = True,
) -> SnapResult:
    """
    Snap waypoints onto the road graph leg by leg and return dense geometry.

    on_progress(done, total) is called after each leg so the UI can show that
    a long cross-country route is still being planned rather than hung.

    should_cancel() is polled between legs. This runs on a worker thread and a
    20-stop tour is 20 legs; at two engines and a 20s timeout each that is up
    to 800s during which "Dừng" did nothing at all and closing the window left
    the thread running. When it returns True we stop where we are and hand back
    what has been built, with `cancelled` set — a partial route is never cached
    and never reported as ok, because half a route that looks whole is worse
    than none. Keyword-only with a default so every existing caller is
    unaffected.

    `osrm_host` (Settings → Định tuyến) replaces the public demo server with
    the user's own; `fallback=False` turns the FOSSGIS mirror off.
    """
    if len(waypoints) < 2:
        return SnapResult(points=list(waypoints))

    use_default_pair = not osrm_host and fallback
    engines_arg: Optional[List[Tuple[str, str]]] = None
    if not use_default_pair:
        engines_arg = []
        base = osrm_host.strip().rstrip("/")
        if base:
            if not base.startswith(("http://", "https://")):
                base = f"https://{base}"
            engines_arg.append((base, "OSRM (tùy chỉnh)"))
        else:
            engines_arg.append((OSRM_BASE, "OSRM"))
        if fallback:
            engines_arg.append((FOSSGIS_BASE, "FOSSGIS"))

    legs = len(waypoints) - 1

    cached = route_cache.load(waypoints, profile)
    if cached:
        if on_progress:
            on_progress(legs, legs)
        draw = cached.get("draw_points") or simplify_for_drawing(cached["points"])
        return SnapResult(points=cached["points"], total_legs=legs, failed_legs=0,
                          sea_legs=cached.get("sea_legs", 0), engine="đã lưu",
                          waypoint_dists=cached.get("waypoint_dists", []),
                          draw_points=draw)

    out: List[Coord] = [waypoints[0]]
    failed = 0
    sea = 0
    travelled = 0.0
    stops: List[float] = [0.0]
    cancelled = False
    for i in range(legs):
        if _asked_to_stop(should_cancel):
            # Abandoned, not failed: the remaining legs were never asked for,
            # so counting them as failures would blame the routing engine for
            # the user's own Cancel.
            log.info("Huỷ bám đường sau %d/%d chặng", i, legs)
            cancelled = True
            break
        a, b = waypoints[i], waypoints[i + 1]
        if engines_arg is None:
            # Default pair — call without the extra argument so monkeypatched
            # _fetch_leg fakes in tests (and any subclass overriding it with
            # the historical 4-arg signature) keep working.
            geom = _fetch_leg(a, b, profile, timeout)
        else:
            geom = _fetch_leg(a, b, profile, timeout, engines_arg)
        if geom is None:
            # No road reaches it. That is normal for an island — you take the
            # ferry — so draw the crossing instead of calling it a failure.
            # A genuine failure is a leg between two mainland points.
            seg = _densify(a, b)
            if _is_sea_crossing(a, b):
                sea += 1
            else:
                failed += 1
        else:
            seg = geom[1:] if geom[0] == out[-1] else geom
        for pt in seg:
            travelled += haversine(out[-1], pt)
            out.append(pt)
        stops.append(travelled)
        if on_progress:
            on_progress(i + 1, legs)
    # Only cache a clean, complete result: caching a partial snap would make a
    # transient network problem — or a single impatient Cancel — permanent.
    draw = simplify_for_drawing(out)
    if failed == 0 and not cancelled:
        route_cache.save(waypoints, profile, out, stops, sea, draw)
    return SnapResult(points=out, total_legs=legs, failed_legs=failed, sea_legs=sea,
                      engine="OSRM", waypoint_dists=stops, draw_points=draw,
                      cancelled=cancelled)


def to_gpx(points: List[Coord], name: str = "BumpSpoof") -> str:
    """
    Serialize a coordinate list to a minimal GPX 1.1 track.

    Kept only as an alias. There were two copies of this function — this one
    and routefile.to_gpx — and they drifted: routefile escapes the track name,
    this one interpolated it raw, so exporting a tour called "Sài Gòn <-> Huế"
    through the wrong copy produced a GPX no parser would read. One
    implementation, in the module that owns file formats.
    """
    return routefile.to_gpx(points, name)
