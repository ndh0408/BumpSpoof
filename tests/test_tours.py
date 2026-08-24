"""Built-in and generated Vietnam journeys."""

from core import tours


def test_roaming_journey_starts_here_and_is_generated_without_place_list():
    start = (16.0678, 108.2208)
    route = tours.build_roaming_journey(start)
    assert route[0] == start
    assert len(route) >= 35
    named_stops = set(tours._one_per_province())
    assert not named_stops.intersection(route[1:])
    assert all(8.0 <= lat <= 23.5 and 102.0 <= lon <= 109.5
               for lat, lon in route[1:])


def test_roaming_journey_is_deterministic_and_alias_matches():
    start = (10.75, 106.65)
    route = tours.build_roaming_journey(start)
    assert route[0] == start
    assert route[1] != start
    assert route == tours.build_roaming_journey(start)
    assert route == tours.build_country_journey(start)
