"""Polyline sampling + leg-by-leg snap-to-road, all offline via monkeypatch."""

import pytest

import core.route as route
from core.errors import ValidationError
from core.geo import haversine
from core.route import (Polyline, _densify,
                        _is_sea_crossing, snap_road, to_gpx)


# ── Polyline ─────────────────────────────────────────────────────────────

def test_polyline_length():
    p = Polyline([(10.0, 106.0), (10.0, 106.01), (10.0, 106.02)])
    assert abs(p.length - haversine((10.0, 106.0), (10.0, 106.02))) < 1.0


def test_polyline_sample_endpoints():
    p = Polyline([(10.0, 106.0), (10.0, 106.02)])
    coord, _ = p.sample(0.0)
    assert coord == (10.0, 106.0)
    coord, _ = p.sample(p.length)
    assert coord == (10.0, 106.02)


def test_polyline_sample_beyond_end_clamps():
    p = Polyline([(10.0, 106.0), (10.0, 106.02)])
    coord, _ = p.sample(p.length * 10)
    assert coord == (10.0, 106.02)


def test_polyline_sample_midpoint():
    p = Polyline([(10.0, 106.0), (10.0, 106.02)])
    coord, _ = p.sample(p.length / 2)
    assert abs(coord[1] - 106.01) < 1e-4


def test_polyline_single_point():
    p = Polyline([(10.0, 106.0)])
    assert p.length == 0.0
    coord, heading = p.sample(100.0)
    assert coord == (10.0, 106.0)


# ── snap_road (offline) ──────────────────────────────────────────────────

def test_snap_road_too_few_waypoints():
    r = snap_road([(10.0, 106.0)])
    assert r.points == [(10.0, 106.0)]
    assert r.total_legs == 0


def test_snap_road_all_legs_ok(monkeypatch, isolated_storage):
    import core.route as route

    def fake(a, b, profile, timeout):
        return _densify(a, b, 200.0)  # pretend the server gave dense geometry

    monkeypatch.setattr(route, "_fetch_leg", fake)
    wps = [(10.0, 106.0), (10.0, 106.05), (10.0, 106.1)]
    r = snap_road(wps, "driving")
    assert r.ok
    assert r.failed_legs == 0
    assert r.total_legs == 2
    assert r.points[0] == wps[0]
    # waypoint_dists must be monotone and start at 0.
    assert r.waypoint_dists[0] == 0.0
    assert all(x <= y for x, y in zip(r.waypoint_dists, r.waypoint_dists[1:]))


def test_snap_road_no_duplicate_at_leg_boundary(monkeypatch, isolated_storage):
    """A -> B then B -> C must not yield ...B, B... back to back."""
    import core.route as route

    def fake(a, b, profile, timeout):
        # geometry that STARTS exactly at `a` (like OSRM does)
        return [a] + _densify(a, b, 500.0)

    monkeypatch.setattr(route, "_fetch_leg", fake)
    wps = [(10.0, 106.0), (10.0, 106.05), (10.0, 106.1)]
    r = snap_road(wps, "driving")
    # no two consecutive identical points
    for p, q in zip(r.points, r.points[1:]):
        assert p != q, f"duplicate consecutive point {p}"


def test_snap_road_mainland_failure_reported(monkeypatch, isolated_storage):
    import core.route as route
    monkeypatch.setattr(route, "_fetch_leg", lambda a, b, p, t: None)
    # two nearby mainland points (< 1500 m): unroutable == genuine failure
    wps = [(10.000, 106.000), (10.005, 106.000)]
    r = snap_road(wps, "driving")
    assert r.failed_legs == 1
    assert not r.ok
    assert "KHÔNG" in r.summary()


def test_snap_road_sea_crossing_not_a_failure(monkeypatch, isolated_storage):
    import core.route as route
    monkeypatch.setattr(route, "_fetch_leg", lambda a, b, p, t: None)
    # far-apart points (island): unroutable == ferry, not a failure
    wps = [(10.34, 107.09), (8.72, 106.60)]  # Vũng Tàu -> Côn Đảo
    r = snap_road(wps, "driving")
    assert r.failed_legs == 0
    assert r.sea_legs == 1
    assert r.ok


def test_is_sea_crossing_threshold():
    assert _is_sea_crossing((10.0, 106.0), (9.0, 106.0)) is True   # ~111 km
    assert _is_sea_crossing((10.0, 106.0), (10.001, 106.0)) is False


def test_densify_never_bare_jump():
    seg = _densify((10.0, 106.0), (10.0, 106.02), step_m=25.0)
    assert len(seg) > 2
    for p, q in zip(seg, seg[1:]):
        assert haversine(p, q) < 60.0


def test_failed_route_not_cached(monkeypatch, isolated_storage):
    import core.route as route, core.route_cache as rc
    monkeypatch.setattr(route, "_fetch_leg", lambda a, b, p, t: None)
    wps = [(10.000, 106.000), (10.005, 106.000)]  # mainland fail
    snap_road(wps, "driving")
    assert rc.load(wps, "driving") is None  # partial result must not persist


def test_to_gpx_wellformed():
    gpx = to_gpx([(10.0, 106.0), (10.1, 106.1)], name="Test")
    assert gpx.startswith("<?xml")
    assert "<trkpt" in gpx and 'lat="10.000000"' in gpx


# ── network hardening ────────────────────────────────────────────────────
#
# Everything below drives _fetch_leg through a fake requests.get. Nothing here
# touches the network, sleeps, or reads a real clock: core.route's `time` is
# swapped for a counter the fake responses advance themselves, so "this attempt
# took 19 seconds" is expressible without the test taking 19 seconds.

A = (10.762622, 106.660172)
B = (10.772622, 106.670172)


class _FakeClock:
    """Stands in for the `time` module inside core.route."""

    def __init__(self):
        self.now = 1000.0
        self.slept = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


class _FakeResponse:
    def __init__(self, status=200, payload=None, body=b"{}", bad_json=False):
        self.status_code = status
        self.content = body
        self._payload = payload
        self._bad_json = bad_json

    def json(self):
        if self._bad_json:
            raise ValueError("Expecting value: line 1 column 1")
        return self._payload


def _osrm_ok(points):
    """A well-formed OSRM answer for `points` (given as (lat, lon))."""
    return _FakeResponse(payload={
        "code": "Ok",
        "routes": [{"geometry": {"coordinates": [[lon, lat] for lat, lon in points]}}],
    })


def _patch_get(monkeypatch, script, clock=None, cost=0.0):
    """
    Replace requests.get inside core.route.

    `script` is a list of responses/exceptions; the last entry repeats, so a
    one-element script means "always answer this". Returns the call log.
    """
    calls = []

    def fake_get(url, params=None, timeout=None):
        calls.append({"url": url, "params": params, "timeout": timeout})
        if clock is not None:
            clock.now += cost          # pretend the round trip took `cost`
        item = script[min(len(calls) - 1, len(script) - 1)]
        if isinstance(item, BaseException):
            raise item
        return item

    monkeypatch.setattr(route.requests, "get", fake_get)
    monkeypatch.setattr(route, "RETRY_BACKOFF_S", 0.0)
    return calls


@pytest.fixture
def clock(monkeypatch):
    c = _FakeClock()
    monkeypatch.setattr(route, "time", c)
    return c


# ── timeouts ──

def test_fetch_leg_splits_connect_and_read_timeouts(monkeypatch, clock):
    """A single float bounds only the read; a dead host hangs on connect."""
    calls = _patch_get(monkeypatch, [_osrm_ok([A, B])])
    assert route._fetch_leg(A, B, "driving", 20.0) is not None
    timeout = calls[0]["timeout"]
    assert isinstance(timeout, tuple) and len(timeout) == 2
    connect, read = timeout
    assert 0 < connect <= route.CONNECT_TIMEOUT
    assert connect < read <= 20.0


def test_fetch_leg_never_asks_for_more_than_the_caller_allowed(monkeypatch, clock):
    calls = _patch_get(monkeypatch, [_osrm_ok([A, B])])
    route._fetch_leg(A, B, "driving", 2.0)
    connect, read = calls[0]["timeout"]
    assert read <= 2.0 and connect <= 2.0


# ── retry policy ──

def test_transient_connection_error_is_retried_on_both_engines(monkeypatch, clock):
    calls = _patch_get(monkeypatch, [route.requests.ConnectionError("refused")])
    assert route._fetch_leg(A, B, "driving", 5.0) is None
    # MAX_ATTEMPTS per engine, two engines — bounded, not forever.
    assert len(calls) == route.MAX_ATTEMPTS * 2


def test_server_error_is_retried(monkeypatch, clock):
    calls = _patch_get(monkeypatch, [_FakeResponse(status=503)])
    assert route._fetch_leg(A, B, "driving", 5.0) is None
    assert len(calls) == route.MAX_ATTEMPTS * 2


def test_retry_succeeds_after_a_blip(monkeypatch, clock):
    calls = _patch_get(monkeypatch, [
        route.requests.ConnectionError("reset"),
        _osrm_ok([A, B]),
    ])
    geom = route._fetch_leg(A, B, "driving", 5.0)
    assert geom is not None and len(calls) == 2


def test_client_error_is_permanent_and_not_retried(monkeypatch, clock):
    """400/403/429 say the same thing however often you ask."""
    calls = _patch_get(monkeypatch, [_FakeResponse(status=400)])
    assert route._fetch_leg(A, B, "driving", 5.0) is None
    assert len(calls) == 2          # one per engine, no repeats


def test_no_route_answer_is_permanent_and_not_retried(monkeypatch, clock):
    calls = _patch_get(monkeypatch, [_FakeResponse(payload={"code": "NoRoute"})])
    assert route._fetch_leg(A, B, "driving", 5.0) is None
    assert len(calls) == 2


def test_malformed_json_body_is_not_retried(monkeypatch, clock):
    calls = _patch_get(monkeypatch, [_FakeResponse(bad_json=True, body=b"<html>502</html>")])
    assert route._fetch_leg(A, B, "driving", 5.0) is None
    assert len(calls) == 2


def test_a_slow_failure_burns_the_budget_instead_of_retrying(monkeypatch, clock):
    """
    Retries are only cheap when failures are cheap.

    A server that swallows the whole read timeout has already spent the leg's
    budget, so nothing else gets tried — otherwise one stalled mirror turns a
    20-leg tour into a 15-minute freeze that Cancel cannot interrupt. Two
    engines x three attempts x 20s would be 120s for this one leg; the budget
    holds it to what it cost before retries existed.
    """
    started = clock.now
    calls = _patch_get(monkeypatch, [route.requests.Timeout("read timed out")],
                       clock=clock, cost=20.0)
    assert route._fetch_leg(A, B, "driving", 20.0) is None
    assert len(calls) < route.MAX_ATTEMPTS * 2
    assert clock.now - started <= 20.0 * route.LEG_BUDGET_FACTOR


def test_zero_budget_makes_no_request_at_all(monkeypatch, clock):
    monkeypatch.setattr(route, "LEG_BUDGET_FACTOR", 0.0)
    calls = _patch_get(monkeypatch, [_osrm_ok([A, B])])
    assert route._fetch_leg(A, B, "driving", 20.0) is None
    assert calls == []


def test_failures_are_logged(monkeypatch, clock, log_capture):
    rec = log_capture("route")
    _patch_get(monkeypatch, [_FakeResponse(status=503)])
    route._fetch_leg(A, B, "driving", 5.0)
    assert rec.records, "a swallowed network failure must leave a trace"


# ── response validation ──

def test_fossgis_prefix_survives_a_copied_base_url():
    """`base is FOSSGIS_BASE` passed only because the constant was reused."""
    copied = "".join(route.FOSSGIS_BASE)          # equal value, different object
    assert copied is not route.FOSSGIS_BASE
    url = route._leg_url(copied, "walking", A, B)
    assert "/routed-foot/route/v1/walking/" in url


def test_osrm_base_has_no_prefix():
    assert "/routed-" not in route._leg_url(route.OSRM_BASE, "driving", A, B)


@pytest.mark.parametrize("payload", [
    None,
    {},
    {"routes": []},
    {"routes": "nope"},
    {"routes": [{}]},
    {"routes": [{"geometry": {}}]},
    {"routes": [{"geometry": {"coordinates": []}}]},
    {"routes": [{"geometry": {"coordinates": [[106.0, 10.0]]}}]},          # 1 point
    {"routes": [{"geometry": {"coordinates": [[106.0, 10.0], [106.1]]}}]},  # short pair
    {"routes": [{"geometry": {"coordinates": [[106.0, 10.0], ["a", "b"]]}}]},
    {"routes": [{"geometry": {"coordinates": [[106.0, 10.0], [999.0, 10.0]]}}]},
    {"routes": [{"geometry": {"coordinates": [[106.0, 10.0], [True, False]]}}]},
])
def test_malformed_payloads_return_none_not_an_exception(payload):
    assert route._coords_from_payload(payload) is None


def test_valid_payload_is_converted_to_lat_lon():
    got = route._coords_from_payload(
        {"routes": [{"geometry": {"coordinates": [[106.0, 10.0], [106.5, 10.5]]}}]})
    assert got == [(10.0, 106.0), (10.5, 106.5)]


def test_wrongly_shaped_body_does_not_reach_the_caller(monkeypatch, clock):
    """A 200 with a body that is not an OSRM route must not become geometry."""
    _patch_get(monkeypatch, [_FakeResponse(payload={"code": "Ok", "routes": [{}]})])
    assert route._fetch_leg(A, B, "driving", 5.0) is None


def test_route_ending_far_from_the_waypoint_is_rejected(monkeypatch, clock):
    far = (10.0, 106.0)             # ~100 km from B: OSRM snapped to the mainland
    _patch_get(monkeypatch, [_osrm_ok([A, far])])
    assert route._fetch_leg(A, B, "driving", 5.0) is None


# ── cancellation ──

def _count_legs(monkeypatch, seen):
    def fake(a, b, profile, timeout):
        seen.append((a, b))
        return _densify(a, b, 200.0)
    monkeypatch.setattr(route, "_fetch_leg", fake)


def test_cancel_before_the_first_leg_stops_immediately(monkeypatch, isolated_storage):
    seen = []
    _count_legs(monkeypatch, seen)
    r = snap_road([(10.0, 106.0), (10.0, 106.05), (10.0, 106.1)],
                  should_cancel=lambda: True)
    assert seen == []
    assert r.cancelled and not r.ok
    assert r.points == [(10.0, 106.0)]
    assert r.done_legs == 0


def test_cancel_midway_keeps_what_was_built(monkeypatch, isolated_storage):
    seen = []
    _count_legs(monkeypatch, seen)
    wps = [(10.0, 106.0), (10.0, 106.05), (10.0, 106.1), (10.0, 106.15)]
    r = snap_road(wps, should_cancel=lambda: len(seen) >= 1)
    assert len(seen) == 1                     # stopped before leg 2
    assert r.cancelled and r.done_legs == 1
    assert r.failed_legs == 0                 # abandoned is not failed
    assert r.points[-1] != wps[0]             # leg 1 really is in there


def test_cancelled_route_is_not_cached(monkeypatch, isolated_storage):
    import core.route_cache as rc
    seen = []
    _count_legs(monkeypatch, seen)
    wps = [(10.0, 106.0), (10.0, 106.05), (10.0, 106.1)]
    snap_road(wps, should_cancel=lambda: len(seen) >= 1)
    assert rc.load(wps, "driving") is None    # half a route must not become permanent


def test_cancelled_summary_says_so(monkeypatch, isolated_storage):
    seen = []
    _count_legs(monkeypatch, seen)
    r = snap_road([(10.0, 106.0), (10.0, 106.05), (10.0, 106.1)],
                  should_cancel=lambda: True)
    assert "dừng" in r.summary().lower()


def test_a_throwing_cancel_predicate_does_not_abort_the_route(monkeypatch,
                                                              isolated_storage):
    seen = []
    _count_legs(monkeypatch, seen)

    def boom():
        raise RuntimeError("caller's bug")

    r = snap_road([(10.0, 106.0), (10.0, 106.05)], should_cancel=boom)
    assert not r.cancelled and r.ok and len(seen) == 1


def test_should_cancel_is_keyword_only(monkeypatch, isolated_storage):
    """Existing positional callers must keep working unchanged."""
    seen = []
    _count_legs(monkeypatch, seen)
    r = snap_road([(10.0, 106.0), (10.0, 106.05)], "driving", 5.0, None)
    assert r.ok and not r.cancelled
    with pytest.raises(TypeError):
        snap_road([(10.0, 106.0), (10.0, 106.05)], "driving", 5.0, None, lambda: True)


# ── Polyline / to_gpx ──

def test_polyline_empty_is_refused_at_construction():
    """It used to build fine and raise IndexError later, on the worker thread."""
    with pytest.raises(ValidationError) as exc:
        Polyline([])
    assert exc.value.user_message                 # something showable, not a traceback


def test_to_gpx_delegates_to_routefile():
    from core import routefile
    pts = [(10.0, 106.0), (10.1, 106.1)]
    assert to_gpx(pts, "Tour") == routefile.to_gpx(pts, "Tour")


def test_to_gpx_escapes_the_name():
    """The old duplicate in route.py interpolated the name raw."""
    gpx = to_gpx([(10.0, 106.0)], name='Sài Gòn <-> Huế & "biển"')
    assert "<->" not in gpx and "&amp;" in gpx and "&lt;" in gpx
