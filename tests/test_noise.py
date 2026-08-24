"""GPS noise layer: bounded, never produces invalid coordinates."""

import math
import random
import statistics

import pytest

from core import noise as noise_mod
from core.errors import ValidationError
from core.noise import GpsNoise


BASE = {"lat": 10.0, "lon": 106.0, "speed": 10.0, "bearing": 90.0, "altitude": 12.0}
M_PER_DEG_LAT = 111_320.0
M_PER_DEG_LON = 111_320.0 * math.cos(math.radians(BASE["lat"]))


def _offsets(out, base=BASE):
    """Recover the injected (east, north) error in meters from a noisy fix."""
    return ((out["lon"] - base["lon"]) * M_PER_DEG_LON,
            (out["lat"] - base["lat"]) * M_PER_DEG_LAT)


def test_noise_bounded_drift():
    random.seed(1234)
    n = GpsNoise(sigma_m=4.0)
    base = {"lat": 10.0, "lon": 106.0, "speed": 10.0, "bearing": 90.0, "altitude": 12.0}
    max_off = 0.0
    for _ in range(10_000):
        out = n.apply(base)
        dlat_m = (out["lat"] - base["lat"]) * 111_320.0
        dlon_m = (out["lon"] - base["lon"]) * 111_320.0 * math.cos(math.radians(10.0))
        max_off = max(max_off, math.hypot(dlat_m, dlon_m))
    # Drift is clamped to ±3σ on each axis, so the offset is bounded.
    assert max_off < 3 * 4.0 * math.sqrt(2) + 1.0


def test_noise_never_nan_or_infinite():
    random.seed(1)
    n = GpsNoise(4.0)
    for speed in (0.0, 0.3, 5.0, 80.0):
        for _ in range(500):
            out = n.apply({"lat": 21.0, "lon": 105.8, "speed": speed, "bearing": 30.0})
            for k in ("lat", "lon", "bearing", "speed", "accuracy", "altitude"):
                assert math.isfinite(out[k]), f"{k} not finite at speed {speed}"


def test_noise_zero_sigma_is_stable_position():
    n = GpsNoise(0.0)
    out = n.apply({"lat": 10.0, "lon": 106.0, "speed": 5.0})
    assert out["lat"] == 10.0 and out["lon"] == 106.0


def test_noise_speed_stays_nonnegative():
    random.seed(7)
    n = GpsNoise(4.0)
    for _ in range(1000):
        out = n.apply({"lat": 10.0, "lon": 106.0, "speed": 0.05, "bearing": 0.0})
        assert out["speed"] >= 0.0


def test_noise_accuracy_floor():
    random.seed(3)
    n = GpsNoise(4.0)
    for _ in range(1000):
        out = n.apply({"lat": 10.0, "lon": 106.0, "speed": 1.0})
        assert out["accuracy"] >= 3.0


def test_noise_bearing_in_range():
    random.seed(9)
    n = GpsNoise(4.0)
    for _ in range(1000):
        out = n.apply({"lat": 10.0, "lon": 106.0, "speed": 10.0, "bearing": 350.0})
        assert 0.0 <= out["bearing"] < 360.0


def test_reset_clears_drift():
    n = GpsNoise(4.0)
    random.seed(0)
    for _ in range(100):
        n.apply({"lat": 10.0, "lon": 106.0, "speed": 10.0})
    n.reset()
    assert n._dx == 0.0 and n._dy == 0.0


# ── determinism ──────────────────────────────────────────────────────────

def test_same_seed_gives_the_same_sequence():
    assert GpsNoise(4.0, seed=42).apply(BASE) == GpsNoise(4.0, seed=42).apply(BASE)


def test_same_seed_matches_over_a_long_run():
    one, two = GpsNoise(4.0, seed=7), GpsNoise(4.0, seed=7)
    for _ in range(200):
        assert one.apply(BASE) == two.apply(BASE)


def test_different_seeds_diverge():
    assert GpsNoise(4.0, seed=1).apply(BASE) != GpsNoise(4.0, seed=2).apply(BASE)


def test_seeded_stream_ignores_the_global_random_module():
    """
    The point of the per-instance Random: a test can pin this module down
    without seeding process-wide state that then leaks into whatever runs next.
    """
    random.seed(999)
    first = [GpsNoise(4.0, seed=5).apply(BASE) for _ in range(20)]
    random.seed(111)
    random.random()                      # move the global stream on
    second = [GpsNoise(4.0, seed=5).apply(BASE) for _ in range(20)]
    assert first == second


def test_unseeded_instances_are_independent():
    """Two engines running at once must not share one stream."""
    a, b = GpsNoise(4.0), GpsNoise(4.0)
    assert [a.apply(BASE) for _ in range(50)] != [b.apply(BASE) for _ in range(50)]


def test_reset_with_a_seed_restarts_the_stream():
    n = GpsNoise(4.0, seed=3)
    first = [n.apply(BASE) for _ in range(10)]
    n.reset(seed=3)
    assert [n.apply(BASE) for _ in range(10)] == first


def test_reset_without_a_seed_keeps_the_old_meaning():
    n = GpsNoise(4.0, seed=3)
    n.apply(BASE)
    n.reset()
    assert n._dx == 0.0 and n._dy == 0.0


# ── named levels ─────────────────────────────────────────────────────────

def test_levels_are_ordered_and_medium_is_the_historical_default():
    lv = noise_mod.NOISE_LEVELS
    assert lv["none"] == 0.0 < lv["low"] < lv["medium"] < lv["high"]
    assert lv["medium"] == 4.0 == noise_mod.DEFAULT_SIGMA_M
    assert GpsNoise().sigma_m == 4.0        # unchanged default behaviour


@pytest.mark.parametrize("name,expected", [
    ("none", 0.0), ("low", 2.0), ("medium", 4.0), ("high", 8.0),
    ("HIGH", 8.0), ("  Medium  ", 4.0),
])
def test_resolve_sigma_by_name(name, expected):
    assert noise_mod.resolve_sigma(name) == expected


@pytest.mark.parametrize("value,expected", [
    (7.5, 7.5), (0, 0.0), ("12", 12.0), ("4,5", 4.5),
])
def test_resolve_sigma_accepts_a_custom_number(value, expected):
    assert noise_mod.resolve_sigma(value) == expected


@pytest.mark.parametrize("bad", ["hight", "", "medium-ish", -1.0, "-2", True,
                                 None, float("nan"), float("inf"), object()])
def test_resolve_sigma_rejects_nonsense_loudly(bad):
    """Quietly defaulting means the user never learns their setting did nothing."""
    with pytest.raises(ValidationError) as exc:
        noise_mod.resolve_sigma(bad)
    assert exc.value.user_message


def test_from_level_builds_a_matching_generator():
    assert GpsNoise.from_level("high").sigma_m == 8.0
    assert GpsNoise.from_level("none").sigma_m == 0.0


def test_from_level_is_seedable():
    a = GpsNoise.from_level("low", seed=11)
    b = GpsNoise.from_level("low", seed=11)
    assert a.apply(BASE) == b.apply(BASE)


def test_negative_sigma_is_treated_as_off():
    """The UI writes sigma_m live from a slider; a negative would invert the clamp."""
    n = GpsNoise(4.0, seed=1)
    n.sigma_m = -5.0
    assert n.sigma_m == 0.0
    out = n.apply(BASE)
    assert out["lat"] == BASE["lat"] and out["lon"] == BASE["lon"]


# ── reported accuracy matches the error actually injected ────────────────

def test_accuracy_covers_the_error_it_injected():
    """A fix 18 m off that claims 6 m accuracy is a contradiction no receiver
    produces — and exactly the tell that marks a feed as synthetic."""
    n = GpsNoise(8.0, seed=21)
    for _ in range(2000):
        out = n.apply(BASE)
        east, north = _offsets(out)
        assert out["accuracy"] + 1e-9 >= math.hypot(east, north)


def test_accuracy_grows_with_sigma():
    def mean_accuracy(sigma):
        n = GpsNoise(sigma, seed=5)
        return statistics.fmean(n.apply(BASE)["accuracy"] for _ in range(2000))

    low, medium, high = mean_accuracy(2.0), mean_accuracy(4.0), mean_accuracy(20.0)
    assert low < medium < high
    assert high > 15.0          # 20 m of noise no longer claims ~6 m


def test_default_sigma_still_reports_about_six_meters():
    """The number this field used to hardcode. Keeping it means the default
    playback looks exactly as it always did."""
    n = GpsNoise(4.0, seed=5)
    mean = statistics.fmean(n.apply(BASE)["accuracy"] for _ in range(4000))
    assert 5.0 < mean < 7.0


def test_accuracy_is_constant_and_clean_when_noise_is_off():
    n = GpsNoise(0.0, seed=1)
    assert {n.apply(BASE)["accuracy"] for _ in range(50)} == {noise_mod.ACCURACY_CLEAN_M}


# ── "off" means off, in every field ──────────────────────────────────────

def test_zero_sigma_leaves_altitude_untouched():
    """It used to wobble even with the noise slider at zero, which made the
    setting look broken to anyone watching the altitude field."""
    n = GpsNoise(0.0, seed=1)
    for _ in range(100):
        assert n.apply(BASE)["altitude"] == BASE["altitude"]


def test_zero_sigma_leaves_speed_and_bearing_untouched():
    n = GpsNoise(0.0, seed=1)
    for _ in range(100):
        out = n.apply(BASE)
        assert out["speed"] == BASE["speed"] and out["bearing"] == BASE["bearing"]


def test_altitude_does_move_when_noise_is_on():
    n = GpsNoise(4.0, seed=1)
    assert len({n.apply(BASE)["altitude"] for _ in range(50)}) > 10


def test_altitude_noise_scales_with_sigma():
    def spread(sigma):
        n = GpsNoise(sigma, seed=4)
        return statistics.pstdev([n.apply(BASE)["altitude"] for _ in range(2000)])

    assert spread(2.0) < spread(4.0) < spread(16.0)


def test_missing_altitude_falls_back_to_the_documented_default():
    n = GpsNoise(0.0, seed=1)
    assert n.apply({"lat": 10.0, "lon": 106.0})["altitude"] == 12.0


# ── the drift itself: bounded, and not a slow slide in one direction ─────

@pytest.mark.parametrize("seed", [1, 7, 1234, 2026])
def test_drift_is_bounded_and_unbiased(seed):
    """
    10 000 samples per seed. The mean offset must sit on zero — a drift with a
    systematic bias would walk the dot steadily off the road over a long tour,
    which is the one failure mode this layer must never introduce — and no
    sample may leave the documented ±3σ-per-axis clamp.
    """
    sigma = 4.0
    n = GpsNoise(sigma, seed=seed)
    east, north = [], []
    worst = 0.0
    for _ in range(10_000):
        e, nn = _offsets(n.apply(BASE))
        east.append(e)
        north.append(nn)
        worst = max(worst, math.hypot(e, nn))

    clamp = noise_mod.DRIFT_CLAMP_SIGMAS * sigma
    assert max(map(abs, east)) <= clamp + 1e-6
    assert max(map(abs, north)) <= clamp + 1e-6
    assert worst <= clamp * math.sqrt(2) + 1e-6

    # Mean-reverting, so the average sits far below one sigma even though any
    # single sample may be metres out.
    assert abs(statistics.fmean(east)) < 0.5
    assert abs(statistics.fmean(north)) < 0.5
    # ...and it genuinely wanders both ways rather than parking on one side.
    assert min(east) < 0 < max(east)
    assert min(north) < 0 < max(north)


def test_drift_is_correlated_not_white_noise():
    """Consecutive fixes must look like a wandering receiver, not a shotgun."""
    n = GpsNoise(4.0, seed=2)
    steps = []
    prev = _offsets(n.apply(BASE))
    for _ in range(2000):
        cur = _offsets(n.apply(BASE))
        steps.append(math.hypot(cur[0] - prev[0], cur[1] - prev[1]))
        prev = cur
    # A step between fixes is much smaller than the spread of the drift itself.
    assert statistics.fmean(steps) < 4.0
