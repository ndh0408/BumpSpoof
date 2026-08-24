"""
noise.py — GPS realism layer.

A real GPS receiver never reports a perfectly clean coordinate. This applies
*temporally-correlated* jitter (a bounded random walk) to position, plus small
noise on accuracy/speed/bearing/altitude, so the injected fixes look like a
moving device rather than a mathematically exact programmatic feed.

Two rules this module learned the hard way:

  1. Randomness is per-instance. It used to call the module-level `random`
     functions, i.e. the process-wide Mersenne Twister that every other library
     also draws from. A test could only pin it down by seeding global state,
     which then leaked into whatever ran next, and two engines running at once
     stole each other's stream. `GpsNoise(seed=…)` is reproducible in
     isolation; the default (seed=None) is as unpredictable as before.
  2. Every reported field follows sigma. Accuracy used to be a fixed
     gauss(6.0, 1.5) no matter how much error was being injected, so a 20 m
     noise setting shipped fixes that were 20 m wrong while swearing they were
     accurate to 6 m — a contradiction no real receiver produces, and exactly
     the kind of tell that gets a feed flagged as synthetic.
"""

import math
import random
from typing import Optional, Union

from .errors import ValidationError

#: Named strengths, in meters of 1-sigma horizontal error. "medium" is the
#: historical default and is kept at 4.0 so existing behaviour is unchanged.
#:
#: NOTE — the named levels are a **public API that the UI does not use yet**.
#: The slider in `ui/app.py` writes `engine.noise.sigma_m` directly as a raw
#: number of meters, so nothing in the running app ever reaches NOISE_LEVELS,
#: DEFAULT_LEVEL, `resolve_sigma()` or `GpsNoise.from_level()` — only tests do.
#: They stay because they are the documented spelling for saved settings and
#: for any caller (a future preset dropdown, a CLI flag, a `settings.json`
#: written by hand) that wants "high" instead of 8.0, and because
#: `resolve_sigma` is the only place that rejects a bad level *loudly*.
#: Do not read their unused-ness as "the UI depends on this" — it does not.
NOISE_LEVELS = {
    "none": 0.0,
    "low": 2.0,
    "medium": 4.0,
    "high": 8.0,
}
DEFAULT_LEVEL = "medium"
DEFAULT_SIGMA_M = NOISE_LEVELS[DEFAULT_LEVEL]

#: Nothing consumer-grade claims to be better than this, so never report it.
ACCURACY_FLOOR_M = 3.0
#: What to report with the noise turned off — a plausible constant, as before.
ACCURACY_CLEAN_M = 5.0
#: Drift is clamped to this many sigma per axis, which is what makes the error
#: bounded rather than a random walk that eventually wanders off the road.
DRIFT_CLAMP_SIGMAS = 3.0

_OU_RETENTION = 0.82        # how much of last fix's drift carries over
_OU_INNOVATION = 0.55       # fresh noise per step, as a fraction of sigma
_ALT_SIGMA_FRACTION = 0.25  # vertical wobble relative to horizontal sigma
_ACC_SIGMA_FRACTION = 0.35  # unknowable part of the accuracy we report


def resolve_sigma(level: Union[str, int, float]) -> float:
    """
    Turn a level name ("low") or a raw number (7.5) into sigma in meters.

    Settings arrive from a JSON file the user can edit and from a dropdown, so
    both spellings have to work. Anything else is rejected loudly rather than
    quietly defaulted: silently treating "hight" as medium means the user never
    finds out why their setting does nothing.
    """
    if isinstance(level, str):
        key = level.strip().lower()
        if key in NOISE_LEVELS:
            return NOISE_LEVELS[key]
        try:
            value = float(key.replace(",", "."))    # "4,5" — Vietnamese decimal comma
        except ValueError:
            raise ValidationError(
                f"unknown noise level {level!r}",
                "Mức nhiễu GPS không hợp lệ.\n\nChọn: "
                + ", ".join(NOISE_LEVELS) + " hoặc một số mét.",
            ) from None
    elif isinstance(level, bool) or not isinstance(level, (int, float)):
        # bool is an int in Python; noise=True has no meaning in meters.
        raise ValidationError(
            f"unsupported noise level type {type(level).__name__}",
            "Mức nhiễu GPS không hợp lệ.",
        )
    else:
        value = float(level)
    if not math.isfinite(value) or value < 0.0:
        raise ValidationError(
            f"noise sigma out of range: {value!r}",
            "Mức nhiễu GPS phải là số mét không âm.",
        )
    return value


class GpsNoise:
    def __init__(self, sigma_m: float = DEFAULT_SIGMA_M, seed: Optional[int] = None):
        self._rng = random.Random(seed)
        self.sigma_m = sigma_m      # via the property: clamps, never negative
        self._dx = 0.0  # correlated east/west drift, meters
        self._dy = 0.0  # correlated north/south drift, meters

    @classmethod
    def from_level(cls, level: Union[str, int, float],
                   seed: Optional[int] = None) -> "GpsNoise":
        """Build one from a level name — GpsNoise.from_level("high")."""
        return cls(resolve_sigma(level), seed=seed)

    @property
    def sigma_m(self) -> float:
        return self._sigma_m

    @sigma_m.setter
    def sigma_m(self, value: float) -> None:
        # The UI writes this attribute directly from a slider while a run is in
        # progress, so the clamp has to live here and not only in __init__.
        # A negative sigma inverts the max/min clamp below and produces drift
        # that is neither bounded nor mean-reverting.
        self._sigma_m = max(0.0, float(value))

    def reset(self, seed: Optional[int] = None) -> None:
        """Clear the accumulated drift; optionally restart the stream."""
        self._dx = self._dy = 0.0
        if seed is not None:
            self._rng.seed(seed)

    def apply(self, fix: dict) -> dict:
        """Return a new fix dict with realistic noise layered on top."""
        lat = fix["lat"]
        lon = fix["lon"]
        s = self._sigma_m
        rng = self._rng

        # Ornstein-Uhlenbeck-style drift: smooth wander, mean-reverting, bounded.
        if s > 0:
            clamp = DRIFT_CLAMP_SIGMAS * s
            self._dx = _OU_RETENTION * self._dx + rng.gauss(0.0, s * _OU_INNOVATION)
            self._dy = _OU_RETENTION * self._dy + rng.gauss(0.0, s * _OU_INNOVATION)
            self._dx = max(-clamp, min(clamp, self._dx))
            self._dy = max(-clamp, min(clamp, self._dy))
        else:
            self._dx = self._dy = 0.0

        m_per_deg_lat = 111_320.0
        m_per_deg_lon = 111_320.0 * max(math.cos(math.radians(lat)), 1e-3)

        speed = fix.get("speed", 0.0)
        bearing = fix.get("bearing", 0.0)
        altitude = fix.get("altitude", 12.0)

        if s > 0:
            if speed > 0.3:
                bearing = (bearing + rng.gauss(0.0, 1.5)) % 360.0
            if speed > 0:
                speed = max(0.0, speed * rng.uniform(0.96, 1.04))
            # Altitude used to be jittered even at sigma 0. "Nhiễu: 0" has to
            # mean the fix is passed through untouched — otherwise a user who
            # turns noise off to debug a route still sees the altitude twitch
            # and reasonably concludes the setting does nothing.
            altitude += rng.gauss(0.0, s * _ALT_SIGMA_FRACTION)
            # Report an accuracy that actually covers the lie we just told: the
            # radius of the error we injected, plus a little for the part a
            # receiver could not know. At the 4 m default this still averages
            # ~6 m, the number this field used to hardcode — but now 20 m of
            # noise reports ~24 m instead of insisting on 6.
            radial = math.hypot(self._dx, self._dy)
            accuracy = max(ACCURACY_FLOOR_M,
                           radial + abs(rng.gauss(0.0, s * _ACC_SIGMA_FRACTION)))
        else:
            accuracy = ACCURACY_CLEAN_M

        return {
            "lat": lat + self._dy / m_per_deg_lat,
            "lon": lon + self._dx / m_per_deg_lon,
            "bearing": bearing,
            "speed": speed,
            "accuracy": accuracy,
            "altitude": altitude,
        }
