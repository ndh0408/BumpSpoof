"""Snapped-route cache: keying, atomic write, corruption resilience, policy."""

import json
import os
import time

import core.route_cache as rc


WPS = [(10.0, 106.0), (10.5, 106.5), (11.0, 107.0)]
PTS = [(10.0, 106.0), (10.25, 106.25), (10.5, 106.5), (11.0, 107.0)]
DISTS = [0.0, 40000.0, 80000.0]

DAY = 86400.0


def _age_entry(path, seconds):
    """Backdate an entry's recorded fetch time without touching the clock."""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    data["saved_at"] = time.time() - seconds
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)


def _set_mtime(path, seconds_ago):
    when = time.time() - seconds_ago
    os.utime(path, (when, when))
    return when


def test_cache_roundtrip(isolated_storage):
    assert rc.load(WPS, "driving") is None
    rc.save(WPS, "driving", PTS, DISTS, sea_legs=1, draw_points=PTS)
    got = rc.load(WPS, "driving")
    assert got is not None
    assert got["points"][0] == (10.0, 106.0)
    assert got["sea_legs"] == 1
    assert got["waypoint_dists"] == DISTS
    assert all(isinstance(p, tuple) for p in got["points"])


def test_cache_key_depends_on_profile(isolated_storage):
    rc.save(WPS, "driving", PTS, DISTS)
    assert rc.load(WPS, "walking") is None  # different profile -> miss


def test_cache_key_depends_on_waypoints(isolated_storage):
    rc.save(WPS, "driving", PTS, DISTS)
    other = WPS[:-1] + [(11.5, 107.5)]
    assert rc.load(other, "driving") is None


def test_cache_key_ignores_float_noise(isolated_storage):
    rc.save(WPS, "driving", PTS, DISTS)
    # Sub-micro-degree jitter must still hit (keys round to 6 dp).
    jittered = [(lat + 1e-9, lon + 1e-9) for lat, lon in WPS]
    assert rc.load(jittered, "driving") is not None


def test_corrupted_cache_returns_none(isolated_storage):
    import os
    os.makedirs(rc.CACHE_DIR, exist_ok=True)
    path = rc._path(WPS, "driving")
    with open(path, "w", encoding="utf-8") as f:
        f.write("<<<not json>>>")
    assert rc.load(WPS, "driving") is None


def test_empty_points_treated_as_miss(isolated_storage):
    import json, os
    os.makedirs(rc.CACHE_DIR, exist_ok=True)
    with open(rc._path(WPS, "driving"), "w", encoding="utf-8") as f:
        json.dump({"points": []}, f)
    assert rc.load(WPS, "driving") is None


def test_no_part_file_left_behind(isolated_storage):
    import os
    rc.save(WPS, "driving", PTS, DISTS)
    leftovers = [f for f in os.listdir(rc.CACHE_DIR) if f.endswith(".part")]
    assert leftovers == []


# ── expiry ───────────────────────────────────────────────────────────────

def test_entry_records_when_it_was_fetched(isolated_storage):
    rc.save(WPS, "driving", PTS, DISTS)
    with open(rc._path(WPS, "driving"), "r", encoding="utf-8") as f:
        assert abs(json.load(f)["saved_at"] - time.time()) < 60


def test_expired_entry_is_a_miss(isolated_storage):
    """Roads get rebuilt; a snap from last spring is not evidence of today."""
    rc.save(WPS, "driving", PTS, DISTS)
    _age_entry(rc._path(WPS, "driving"), rc.TTL_SECONDS + DAY)
    assert rc.load(WPS, "driving") is None


def test_expired_entry_is_deleted_not_just_ignored(isolated_storage):
    rc.save(WPS, "driving", PTS, DISTS)
    path = rc._path(WPS, "driving")
    _age_entry(path, rc.TTL_SECONDS + DAY)
    rc.load(WPS, "driving")
    assert not os.path.exists(path)


def test_entry_just_inside_the_ttl_still_loads(isolated_storage):
    rc.save(WPS, "driving", PTS, DISTS)
    _age_entry(rc._path(WPS, "driving"), rc.TTL_SECONDS - DAY)
    assert rc.load(WPS, "driving") is not None


def test_legacy_entry_without_a_stamp_ages_on_mtime(isolated_storage):
    """Files written before saved_at existed must still expire, not live forever."""
    os.makedirs(rc.CACHE_DIR, exist_ok=True)
    path = rc._path(WPS, "driving")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"points": [list(p) for p in PTS], "waypoint_dists": DISTS}, f)
    _set_mtime(path, rc.TTL_SECONDS + DAY)
    assert rc.load(WPS, "driving") is None


def test_legacy_entry_within_ttl_is_not_touched(isolated_storage):
    """
    Touching an unstamped entry would reset the only clock it has, so a legacy
    file that is read every week would never expire at all.
    """
    os.makedirs(rc.CACHE_DIR, exist_ok=True)
    path = rc._path(WPS, "driving")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"points": [list(p) for p in PTS]}, f)
    when = _set_mtime(path, DAY)
    assert rc.load(WPS, "driving") is not None
    assert abs(os.path.getmtime(path) - when) < 2.0


# ── size cap / LRU ───────────────────────────────────────────────────────

def test_reading_an_entry_marks_it_recently_used(isolated_storage):
    rc.save(WPS, "driving", PTS, DISTS)
    path = rc._path(WPS, "driving")
    old = _set_mtime(path, 3 * DAY)
    assert rc.load(WPS, "driving") is not None
    assert os.path.getmtime(path) > old + DAY


def test_prune_evicts_least_recently_used_not_oldest_written(isolated_storage):
    """
    FIFO would throw away the tour the user replays every day just because it
    was snapped first. Recency of *use* is what matters.
    """
    other = [(20.0, 105.0), (21.0, 105.5)]
    rc.save(WPS, "driving", PTS, DISTS)          # A, written first
    rc.save(other, "driving", PTS, DISTS)        # B, written second
    a_path, b_path = rc._path(WPS, "driving"), rc._path(other, "driving")
    _set_mtime(a_path, 5 * DAY)
    _set_mtime(b_path, 4 * DAY)
    rc.load(WPS, "driving")                      # A is used now -> newest

    one_entry = max(os.path.getsize(a_path), os.path.getsize(b_path))
    rc._prune(limit_bytes=one_entry)
    assert os.path.exists(a_path)                # recently used survives
    assert not os.path.exists(b_path)


def test_prune_does_nothing_under_the_cap(isolated_storage):
    rc.save(WPS, "driving", PTS, DISTS)
    assert rc._prune(limit_bytes=10 * 1024 * 1024) == 0
    assert rc.load(WPS, "driving") is not None


def test_save_enforces_the_cap(isolated_storage, monkeypatch):
    rc.save(WPS, "driving", PTS, DISTS)
    cap = os.path.getsize(rc._path(WPS, "driving"))
    monkeypatch.setattr(rc, "MAX_CACHE_BYTES", cap)
    for i in range(4):
        rc.save([(20.0 + i, 105.0), (21.0 + i, 105.5)], "driving", PTS, DISTS)
    total = sum(os.path.getsize(os.path.join(rc.CACHE_DIR, n))
                for n in os.listdir(rc.CACHE_DIR))
    assert total <= cap


def test_load_never_scans_the_directory(isolated_storage, monkeypatch):
    """
    The cap is enforced on save. Pruning on load would make the read path pay
    a full directory walk — the exact cost this cache exists to avoid.
    """
    rc.save(WPS, "driving", PTS, DISTS)
    monkeypatch.setattr(rc, "MAX_CACHE_BYTES", 1)     # wildly over the cap
    calls = []
    monkeypatch.setattr(rc.os, "listdir", lambda p: calls.append(p) or [])
    assert rc.load(WPS, "driving") is not None
    assert calls == []


def test_stale_part_file_is_cleaned_up(isolated_storage):
    """A .part is what a process that died mid-write leaves behind."""
    os.makedirs(rc.CACHE_DIR, exist_ok=True)
    stale = os.path.join(rc.CACHE_DIR, "dead.json.part")
    with open(stale, "w", encoding="utf-8") as f:
        f.write('{"points": [[1, 2]')
    _set_mtime(stale, rc._STALE_PART_SECONDS + 60)
    rc._prune()
    assert not os.path.exists(stale)


def test_fresh_part_file_is_left_alone(isolated_storage):
    """It may belong to another BumpSpoof window writing right now."""
    os.makedirs(rc.CACHE_DIR, exist_ok=True)
    fresh = os.path.join(rc.CACHE_DIR, "busy.json.part")
    with open(fresh, "w", encoding="utf-8") as f:
        f.write("{")
    rc._prune()
    assert os.path.exists(fresh)


# ── failures are audible ─────────────────────────────────────────────────

def test_unwritable_cache_is_logged_not_swallowed(isolated_storage, log_capture):
    """
    A full disk used to look exactly like "snapping is slow every single time".
    """
    rec = log_capture("route_cache")
    # A *file* where the cache directory should be: makedirs cannot proceed.
    os.makedirs(os.path.dirname(rc.CACHE_DIR), exist_ok=True)
    with open(rc.CACHE_DIR, "w", encoding="utf-8") as f:
        f.write("not a directory")
    rc.save(WPS, "driving", PTS, DISTS)          # must not raise
    assert any("cache" in m.lower() for m in rec.messages())


def test_corrupt_entry_is_logged(isolated_storage, log_capture):
    rec = log_capture("route_cache")
    os.makedirs(rc.CACHE_DIR, exist_ok=True)
    with open(rc._path(WPS, "driving"), "w", encoding="utf-8") as f:
        f.write("<<<not json>>>")
    assert rc.load(WPS, "driving") is None
    assert rec.records


def test_plain_miss_is_not_logged_as_a_problem(isolated_storage, log_capture):
    """Most loads are misses; logging each one would drown the real failures."""
    rec = log_capture("route_cache")
    assert rc.load(WPS, "driving") is None
    assert rec.records == []
