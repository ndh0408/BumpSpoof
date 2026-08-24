"""
tours.py — built-in tours, derived from the 320-place dataset.

The app advertises ready-made tours (a full cross-country Cà Mau → Lũng Cú run
plus regional and city loops). Rather than hand-write coordinate lists — which
would drift from the place data and could name places that do not exist — every
built-in tour is COMPUTED from core.places at import time. So each waypoint is a
real, validated place, and the set can never over-claim.

Tours are ordered south → north (by latitude) so playback runs the length of
the country the way the flagship route is described.
"""

from typing import Dict, List, Optional, Tuple

from .geo import haversine
from .places import VN_PLACE_INFO

Coord = Tuple[float, float]

# Provinces that make up the Mekong Delta "miền Tây" loop.
_MEKONG = {
    "An Giang", "Cà Mau", "Bạc Liêu", "Bến Tre", "Cần Thơ", "Kiên Giang",
    "Đồng Tháp", "Vĩnh Long", "Trà Vinh", "Sóc Trăng", "Hậu Giang",
    "Tiền Giang", "Long An",
}


def _sorted_coords(items) -> List[Coord]:
    items = sorted(items, key=lambda kv: kv[1][0])  # by latitude, S → N
    return [(v[0], v[1]) for _, v in items]


def _by_region(*regions: str) -> List[Coord]:
    return _sorted_coords((k, v) for k, v in VN_PLACE_INFO.items() if v[4] in regions)


def _by_province(*provinces: str) -> List[Coord]:
    return _sorted_coords((k, v) for k, v in VN_PLACE_INFO.items() if v[3] in provinces)


def _full_country() -> List[Coord]:
    return _sorted_coords(VN_PLACE_INFO.items())


def _one_per_province() -> List[Coord]:
    """Southernmost place of each province, chained S → N — a shorter spine."""
    picked: Dict[str, Coord] = {}
    for _k, v in sorted(VN_PLACE_INFO.items(), key=lambda kv: kv[1][0]):
        picked.setdefault(v[3], (v[0], v[1]))
    return sorted(picked.values(), key=lambda c: c[0])


def _mekong() -> List[Coord]:
    return _sorted_coords((k, v) for k, v in VN_PLACE_INFO.items() if v[3] in _MEKONG)


# Built-in tours, in display order. Values are computed once at import.
BUILTIN_TOURS: "Dict[str, List[Coord]]" = {
    "🇻🇳 Xuyên Việt đầy đủ — 320 điểm (Cà Mau → Lũng Cú)": _full_country(),
    "🇻🇳 Xuyên Việt rút gọn — mỗi tỉnh 1 điểm": _one_per_province(),
    "⛰️ Cung Đông – Tây Bắc": _by_region("Tây Bắc", "Đông Bắc"),
    "🌾 Miền Tây sông nước": _mekong(),
    "🏙️ Hà Nội": _by_province("Hà Nội"),
    "🏙️ Sài Gòn (TP.HCM)": _by_province("TP.HCM"),
    "🏯 Cố đô Huế": _by_province("Huế"),
    "🌉 Đà Nẵng": _by_province("Đà Nẵng"),
    "🌸 Đà Lạt (Lâm Đồng)": _by_province("Lâm Đồng"),
    "🏖️ Nha Trang (Khánh Hòa)": _by_province("Khánh Hòa"),
    "⛵ Hạ Long (Quảng Ninh)": _by_province("Quảng Ninh"),
    "🏝️ Phú Quốc & Kiên Giang": _by_province("Kiên Giang"),
}


def tour_names() -> List[str]:
    return list(BUILTIN_TOURS.keys())


def get_tour(name: str) -> Optional[List[Coord]]:
    """Waypoints for a built-in tour, or None if the name is not built in."""
    pts = BUILTIN_TOURS.get(name)
    return list(pts) if pts else None


def build_country_journey(start: Coord) -> List[Coord]:
    """Backward-compatible name for the generated roaming journey."""
    return build_roaming_journey(start)


# Approximate west/east edges of Vietnam by latitude. These are a geographic
# envelope, not destination addresses; the actual stops are generated as a
# coverage mesh and later snapped onto real roads by OSRM.
_ROAM_ENVELOPE = [
    (8.3, 104.7, 105.1),
    (9.5, 104.8, 106.8),
    (11.0, 105.8, 108.9),
    (13.0, 107.0, 109.3),
    (15.0, 107.2, 109.2),
    (17.0, 105.8, 107.8),
    (19.0, 104.5, 106.8),
    (21.0, 103.0, 107.6),
    (23.3, 102.2, 106.5),
]


def _edge_at(lat: float) -> Tuple[float, float]:
    for i in range(1, len(_ROAM_ENVELOPE)):
        a, b = _ROAM_ENVELOPE[i - 1], _ROAM_ENVELOPE[i]
        if lat <= b[0]:
            frac = (lat - a[0]) / (b[0] - a[0])
            return (a[1] + (b[1] - a[1]) * frac,
                    a[2] + (b[2] - a[2]) * frac)
    return _ROAM_ENVELOPE[-1][1], _ROAM_ENVELOPE[-1][2]


def _coverage_mesh() -> List[Coord]:
    points: List[Coord] = []
    lat = 8.6
    row = 0
    while lat <= 23.0:
        west, east = _edge_at(lat)
        width = east - west
        cols = 2 if width < 1.8 else 3
        row_points = [
            (lat, west + width * (col + 0.5) / cols)
            for col in range(cols)
        ]
        if row % 2:
            row_points.reverse()
        points.extend(row_points)
        row += 1
        lat += 0.8
    return points


def build_roaming_journey(start: Coord) -> List[Coord]:
    """
    Generate a road-coverage journey from the current coordinate.

    No saved place or named destination participates. A mesh is generated over
    the map, then visited nearest-first from the current fix. The engine runs
    it ping-pong, so reaching the last cell turns around instead of teleporting.
    """
    lat, lon = float(start[0]), float(start[1])
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("start ngoài phạm vi tọa độ")
    start = (lat, lon)
    remaining = _coverage_mesh()
    out = [start]
    while remaining:
        current = out[-1]
        idx = min(range(len(remaining)),
                  key=lambda i: haversine(current, remaining[i]))
        point = remaining.pop(idx)
        if haversine(current, point) > 1000.0:
            out.append(point)
    return out
