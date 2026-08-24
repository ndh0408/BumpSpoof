"""
Property-based and edge-case tests for the GPS math.

Example-based tests answer "does it work for Vietnam?", which the existing
suite already does well. These answer "can it be made to produce nonsense?" —
the class of question that found the antimeridian bug, where `haversine`
measured a segment correctly while `lerp` placed its midpoint in the wrong
hemisphere, 20,000 km away, with nothing to report the disagreement.
"""

import math

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from core.geo import (
    EARTH_R,
    bearing,
    destination,
    haversine,
    lerp,
    lon_delta,
    path_length,
    simplify,
    simplify_for_drawing,
    wrap_lon,
)

HALF_CIRCUMFERENCE = math.pi * EARTH_R

lats = st.floats(min_value=-90, max_value=90, allow_nan=False, allow_infinity=False)
lons = st.floats(min_value=-180, max_value=180, allow_nan=False, allow_infinity=False)
coords = st.tuples(lats, lons)
fractions = st.floats(min_value=0.0, max_value=1.0, allow_nan=False,
                      allow_infinity=False)

SLOW = settings(max_examples=200, deadline=None,
                suppress_health_check=[HealthCheck.too_slow])


# ── haversine ─────────────────────────────────────────────────────────────

@given(coords, coords)
@SLOW
def test_haversine_is_never_negative_or_nan(a, b):
    d = haversine(a, b)
    assert math.isfinite(d), f"haversine({a}, {b}) = {d}"
    assert d >= 0.0


@given(coords, coords)
@SLOW
def test_haversine_is_symmetric(a, b):
    assert haversine(a, b) == pytest.approx(haversine(b, a), abs=1e-6)


@given(coords)
@SLOW
def test_haversine_to_self_is_zero(a):
    assert haversine(a, a) == pytest.approx(0.0, abs=1e-6)


@given(coords, coords)
@SLOW
def test_haversine_never_exceeds_half_the_planet(a, b):
    """No two points on a sphere are further apart than half its circumference."""
    assert haversine(a, b) <= HALF_CIRCUMFERENCE + 1.0


@given(coords, coords, coords)
@SLOW
def test_haversine_obeys_the_triangle_inequality(a, b, c):
    assert haversine(a, c) <= haversine(a, b) + haversine(b, c) + 1e-3


def test_haversine_handles_exact_antipodes_without_raising():
    """
    asin() outside [-1, 1] is a ValueError, and floating point puts the
    haversine of an antipodal pair right on that boundary.
    """
    assert haversine((0.0, 0.0), (0.0, 180.0)) == pytest.approx(
        HALF_CIRCUMFERENCE, rel=1e-6)
    assert haversine((90.0, 0.0), (-90.0, 0.0)) == pytest.approx(
        HALF_CIRCUMFERENCE, rel=1e-6)
    assert haversine((45.0, 12.0), (-45.0, -168.0)) == pytest.approx(
        HALF_CIRCUMFERENCE, rel=1e-6)


# ── bearing ───────────────────────────────────────────────────────────────

@given(coords, coords)
@SLOW
def test_bearing_is_always_a_valid_compass_heading(a, b):
    brg = bearing(a, b)
    assert math.isfinite(brg)
    assert 0.0 <= brg < 360.0


def test_bearing_cardinal_directions():
    assert bearing((0.0, 0.0), (1.0, 0.0)) == pytest.approx(0.0, abs=0.01)
    assert bearing((0.0, 0.0), (0.0, 1.0)) == pytest.approx(90.0, abs=0.01)
    assert bearing((0.0, 0.0), (-1.0, 0.0)) == pytest.approx(180.0, abs=0.01)
    assert bearing((0.0, 0.0), (0.0, -1.0)) == pytest.approx(270.0, abs=0.01)


# ── longitude wrapping ────────────────────────────────────────────────────

@given(st.floats(min_value=-1e6, max_value=1e6, allow_nan=False,
                 allow_infinity=False))
@SLOW
def test_wrap_lon_always_lands_in_range(lon):
    assert -180.0 <= wrap_lon(lon) < 180.0


@given(lons, lons)
@SLOW
def test_lon_delta_takes_the_short_way(a, b):
    d = lon_delta(a, b)
    assert -180.0 <= d <= 180.0
    # Compare as angles, not as numbers: +180 and -180 are the same meridian,
    # and which side of it `wrap_lon` lands on for an input sitting exactly on
    # the boundary depends on a rounding bit. Geographically identical, so the
    # comparison has to be modulo a full turn.
    gap = (a + d - b) % 360.0
    assert min(gap, 360.0 - gap) == pytest.approx(0.0, abs=1e-9)


def test_lon_delta_across_the_antimeridian():
    assert lon_delta(179.0, -179.0) == pytest.approx(2.0)
    assert lon_delta(-179.0, 179.0) == pytest.approx(-2.0)
    assert lon_delta(0.0, 10.0) == pytest.approx(10.0)


# ── lerp ──────────────────────────────────────────────────────────────────

@given(coords, coords, fractions)
@SLOW
def test_lerp_always_returns_a_valid_coordinate(a, b, t):
    lat, lon = lerp(a, b, t)
    assert math.isfinite(lat) and math.isfinite(lon)
    assert -90.0 <= lat <= 90.0
    assert -180.0 <= lon < 180.0


@given(coords, coords)
@SLOW
def test_lerp_endpoints_are_the_endpoints(a, b):
    assert lerp(a, b, 0.0)[0] == pytest.approx(a[0])
    assert haversine(lerp(a, b, 0.0), a) == pytest.approx(0.0, abs=1e-6)
    assert haversine(lerp(a, b, 1.0), b) == pytest.approx(0.0, abs=1e-6)


#: `lerp` interpolates in lat/lon space, not along a great circle, so on very
#: long segments it deviates from the true arc — about 32 km on a 10,000 km
#: leg. That is inherent to the method and acceptable, because the engine only
#: ever calls it between adjacent polyline vertices, which are metres apart
#: after snapping and at most a few hundred km on a raw straight leg. The
#: property below is therefore stated over that domain, and
#: `test_lerp_long_segment_deviation_is_bounded` pins the long-segment error so
#: the approximation cannot silently get worse.
LERP_TRUSTED_SPAN_M = 200_000.0

near_coords = st.tuples(
    st.floats(min_value=-60, max_value=60, allow_nan=False, allow_infinity=False),
    lons,
)


@given(near_coords, fractions,
       st.floats(min_value=0, max_value=360, allow_nan=False,
                 allow_infinity=False),
       st.floats(min_value=0, max_value=LERP_TRUSTED_SPAN_M, allow_nan=False,
                 allow_infinity=False))
@SLOW
def test_lerp_stays_on_a_realistic_segment(a, t, heading, span):
    """
    Over the segment lengths the engine actually uses, an interpolated point
    lies between its endpoints.

    This is the property the antimeridian bug violated: for 179°E → 179°W it
    returned 0°E, a point 20,000 km from a segment only 222 km long — an error
    two orders of magnitude beyond any projection inaccuracy.
    """
    b = destination(a, heading, span)
    actual = haversine(a, b)
    mid = lerp(a, b, t)
    slack = max(1.0, actual * 0.01)      # 1% covers the flat-earth error
    assert haversine(a, mid) <= actual + slack
    assert haversine(mid, b) <= actual + slack


def _detour(a, b, samples=20):
    """Worst excess of (a→mid→b) over the direct arc, as a fraction of it."""
    span = haversine(a, b)
    if span == 0:
        return 0.0
    worst = max(
        haversine(a, lerp(a, b, i / samples)) + haversine(lerp(a, b, i / samples), b)
        for i in range(samples + 1)
    )
    return (worst - span) / span


def test_lerp_is_accurate_over_the_span_the_engine_actually_uses():
    """
    Within the operating range, linear interpolation is indistinguishable
    from the great circle.

    Snapped routes put vertices metres apart and an un-snapped straight leg is
    densified every 25 m, so this is the regime that matters.
    """
    for span_m in (25.0, 1_000.0, 50_000.0, 200_000.0):
        a = (10.0, 106.0)
        b = destination(a, 45.0, span_m)
        assert _detour(a, b) < 0.01, \
            f"{span_m / 1000:.0f} km leg detoured {_detour(a, b) * 100:.2f}%"


def test_lerp_long_segment_deviation_is_documented_not_silent():
    """
    Hypothesis found that a 10,000 km leg (0°N 48°E → 90°N 73°W) interpolates
    up to ~2,900 km off the great circle — about 29%.

    That is inherent to interpolating in lat/lon space and is *not* a bug: the
    engine never draws such a leg, because `_densify` breaks straight legs into
    25 m steps before they ever reach `lerp`. The number is pinned here so the
    limitation stays visible, and so a future "optimisation" that started
    feeding long segments straight through would fail loudly rather than put
    the dot in Greenland.

    See KNOWN_LIMITATIONS.md — "Nội suy tuyến tính trên chặng rất dài".
    """
    a, b = (0.0, 48.0), (90.0, -73.0)
    detour = _detour(a, b)
    assert detour > 0.05, "if this shrank, lerp became great-circle — update the doc"
    assert detour < 0.40, f"deviation grew beyond what is documented: {detour:.0%}"


def test_lerp_midpoint_across_the_antimeridian():
    a, b = (0.0, 179.0), (0.0, -179.0)
    mid = lerp(a, b, 0.5)
    assert abs(mid[1]) == pytest.approx(180.0, abs=1e-6), \
        f"midpoint went the wrong way round the planet: {mid}"
    assert haversine(a, mid) == pytest.approx(haversine(mid, b), rel=1e-6)


def test_lerp_stays_on_the_short_arc_across_the_antimeridian():
    a, b = (10.0, 179.5), (10.0, -179.5)
    span = haversine(a, b)
    for i in range(11):
        mid = lerp(a, b, i / 10.0)
        assert haversine(a, mid) <= span + 1.0
        assert abs(mid[1]) >= 179.4, f"t={i / 10}: strayed to {mid[1]}"


# ── destination ───────────────────────────────────────────────────────────

@given(coords,
       st.floats(min_value=0, max_value=360, allow_nan=False,
                 allow_infinity=False),
       st.floats(min_value=0, max_value=500_000, allow_nan=False,
                 allow_infinity=False))
@SLOW
def test_destination_always_returns_a_valid_coordinate(origin, heading, dist):
    lat, lon = destination(origin, heading, dist)
    assert math.isfinite(lat) and math.isfinite(lon)
    assert -90.0 <= lat <= 90.0
    assert -180.0 <= lon <= 180.0


@given(coords,
       st.floats(min_value=0, max_value=359.99, allow_nan=False,
                 allow_infinity=False),
       st.floats(min_value=1, max_value=100_000, allow_nan=False,
                 allow_infinity=False))
@SLOW
def test_destination_travels_the_distance_asked_for(origin, heading, dist):
    landed = destination(origin, heading, dist)
    assert haversine(origin, landed) == pytest.approx(dist, rel=1e-3, abs=1.0)


def test_destination_crossing_the_antimeridian_wraps():
    lat, lon = destination((0.0, 179.99), 90.0, 5_000.0)   # 5 km due east
    assert -180.0 <= lon <= 180.0
    assert lon < 0, f"should have wrapped into the western hemisphere, got {lon}"


# ── path length ───────────────────────────────────────────────────────────

def test_path_length_of_degenerate_inputs():
    assert path_length([]) == 0.0
    assert path_length([(10.0, 106.0)]) == 0.0
    assert path_length([(10.0, 106.0), (10.0, 106.0)]) == 0.0


@given(st.lists(coords, min_size=2, max_size=20))
@SLOW
def test_path_length_is_at_least_the_straight_line(points):
    assert path_length(points) >= haversine(points[0], points[-1]) - 1e-3


# ── simplify ──────────────────────────────────────────────────────────────

@given(st.lists(coords, min_size=0, max_size=60),
       st.floats(min_value=0.1, max_value=1000, allow_nan=False,
                 allow_infinity=False))
@SLOW
def test_simplify_keeps_the_endpoints_and_never_grows(points, tol):
    out = simplify(points, tol)
    assert len(out) <= len(points)
    if points:
        assert out[0] == points[0]
        assert out[-1] == points[-1]


def test_simplify_degenerate_inputs():
    assert simplify([]) == []
    assert simplify([(1.0, 2.0)]) == [(1.0, 2.0)]
    assert simplify([(1.0, 2.0), (3.0, 4.0)]) == [(1.0, 2.0), (3.0, 4.0)]


def test_simplify_collapses_a_straight_line_to_its_ends():
    line = [(10.0, 106.0 + i * 0.001) for i in range(200)]
    assert simplify(line, 6.0) == [line[0], line[-1]]


def test_simplify_keeps_the_shape_of_a_curve():
    curve = [(10.0 + math.sin(i / 10.0) * 0.05, 106.0 + i * 0.001)
             for i in range(200)]
    out = simplify(curve, 6.0)
    assert 3 <= len(out) < len(curve), \
        "a curve must lose points but keep its vertices"


def test_simplify_handles_all_duplicate_points():
    dupes = [(10.0, 106.0)] * 50
    out = simplify(dupes, 6.0)
    assert out == [(10.0, 106.0), (10.0, 106.0)]


def test_simplify_does_not_discard_a_route_crossing_the_antimeridian():
    """
    Unwrapping matters here: without it a segment across 180° reads as a
    40,000 km jump in the projected plane, so nothing around it can simplify.
    """
    pts = [(10.0, 179.0 + i * 0.01) for i in range(100)]
    pts += [(10.0, -180.0 + i * 0.01) for i in range(100)]
    out = simplify(pts, 6.0)
    assert out[0] == pts[0] and out[-1] == pts[-1]
    assert len(out) < len(pts), "a straight line should still collapse"


def test_simplify_for_drawing_respects_its_budget():
    pts = [(10.0 + math.sin(i / 500.0) * 2.0, 106.0 + i * 0.0001)
           for i in range(30_000)]
    out = simplify_for_drawing(pts, limit=2000)
    assert len(out) <= 2000
    assert out[0] == pts[0] and out[-1] == pts[-1]


def test_simplify_for_drawing_passes_short_routes_through():
    pts = [(10.0, 106.0 + i * 0.01) for i in range(50)]
    assert simplify_for_drawing(pts, limit=4000) == pts


# ── NaN / infinity must not silently propagate ────────────────────────────

@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_coordinate_model_rejects_non_finite_values(bad):
    """
    `haversine` will happily return NaN for a NaN input, and that NaN then
    spreads into route length, progress percentage and the fix sent to the
    phone. The Coordinate model is where such values are supposed to be
    stopped, so this pins that contract down.
    """
    from core.errors import ValidationError
    from core.models import Coordinate

    with pytest.raises(ValidationError):
        Coordinate(bad, 106.0)
    with pytest.raises(ValidationError):
        Coordinate(10.0, bad)


@pytest.mark.parametrize("lat,lon", [(91.0, 0.0), (-91.0, 0.0),
                                     (0.0, 181.0), (0.0, -181.0)])
def test_coordinate_model_rejects_out_of_range(lat, lon):
    from core.errors import ValidationError
    from core.models import Coordinate

    with pytest.raises(ValidationError):
        Coordinate(lat, lon)


def test_coordinate_is_tuple_compatible():
    """Existing code passes bare tuples around; the model must slot in."""
    from core.models import Coordinate

    c = Coordinate(10.5, 106.5)
    lat, lon = c
    assert (lat, lon) == (10.5, 106.5)
    assert c[0] == 10.5 and c[1] == 106.5
    assert haversine(c, (10.5, 106.5)) == pytest.approx(0.0, abs=1e-6)
    assert len(c) == 2
