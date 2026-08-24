"""
Durability of the on-disk state.

Everything here is about not losing the user's work. The original code wrote
JSON directly into the live file and answered any parse failure with `{}`, so
a crash mid-write turned every saved tour into an empty list — no error, no
backup, no way back. These tests hold the replacement to its promises.
"""

import json
import os

import pytest

import core.storage as storage


@pytest.fixture
def store(tmp_path, monkeypatch):
    app = tmp_path / ".bumpspoof"
    app.mkdir()
    monkeypatch.setattr(storage, "APP_DIR", str(app))
    monkeypatch.setattr(storage, "TOURS_FILE", str(app / "tours.json"))
    monkeypatch.setattr(storage, "FAVS_FILE", str(app / "favorites.json"))
    monkeypatch.setattr(storage, "DEVICES_FILE", str(app / "devices.json"))
    monkeypatch.setattr(storage, "RUN_FILE", str(app / "active_run.json"))
    return app


# ── atomic writes ─────────────────────────────────────────────────────────

def test_save_is_atomic_no_partial_file_remains(store):
    storage.save_tour("bắc", [(21.0, 105.8), (21.1, 105.9)], {})
    storage.save_tour("nam", [(10.0, 106.0), (10.1, 106.1)], {})
    leftovers = [n for n in os.listdir(store) if n.endswith(".tmp")]
    assert not leftovers, f"temp files left behind: {leftovers}"
    assert sorted(storage.list_tours()) == ["bắc", "nam"]


def test_a_failed_write_leaves_the_previous_file_intact(store, monkeypatch):
    """
    The whole point of writing to a temp file first.

    If serialisation blows up halfway, the live file must still hold the last
    good version rather than a truncated one.
    """
    storage.save_tour("giữ được", [(21.0, 105.8), (21.1, 105.9)], {})
    before = (store / "tours.json").read_text(encoding="utf-8")

    real_dump = json.dump

    def explode(obj, fp, **kw):
        fp.write('{"partial": ')       # write some bytes, then die
        raise OSError("disk full")

    monkeypatch.setattr(storage.json, "dump", explode)
    with pytest.raises(OSError):
        storage.save_tour("không lưu được", [(1.0, 2.0), (3.0, 4.0)], {})

    monkeypatch.setattr(storage.json, "dump", real_dump)
    assert (store / "tours.json").read_text(encoding="utf-8") == before
    assert storage.list_tours() == ["giữ được"]
    assert not [n for n in os.listdir(store) if n.endswith(".tmp")]


# ── corruption ────────────────────────────────────────────────────────────

def test_a_truncated_file_is_quarantined_not_discarded(store):
    """
    The original failure: a half-written tours.json silently became "no tours
    at all", and the bytes were then overwritten by the next save.
    """
    storage.save_tour("chuyến đi", [(21.0, 105.8), (21.1, 105.9)], {})
    truncated = '{"chuyến đi": {"waypoints": [[21.0, 105.'
    (store / "tours.json").write_text(truncated, encoding="utf-8")

    assert storage.list_tours() == []            # unreadable, so nothing listed

    backups = [n for n in os.listdir(store) if ".corrupt-" in n]
    assert backups, "the damaged file must be preserved for recovery"
    assert (store / backups[0]).read_text(encoding="utf-8") == truncated


def test_writing_after_corruption_does_not_destroy_the_backup(store):
    storage.save_tour("a", [(1.0, 2.0), (3.0, 4.0)], {})
    (store / "tours.json").write_text("{ not json", encoding="utf-8")
    storage.save_tour("b", [(5.0, 6.0), (7.0, 8.0)], {})

    assert storage.list_tours() == ["b"]
    backups = [n for n in os.listdir(store) if ".corrupt-" in n]
    assert len(backups) == 1
    assert (store / backups[0]).read_text(encoding="utf-8") == "{ not json"


def test_a_json_array_where_an_object_belongs_is_rejected(store):
    (store / "favorites.json").write_text("[1, 2, 3]", encoding="utf-8")
    assert storage.list_favorites() == {}
    assert [n for n in os.listdir(store) if ".corrupt-" in n]


def test_missing_file_is_not_treated_as_corruption(store):
    assert storage.list_tours() == []
    assert storage.list_favorites() == {}
    assert storage.last_device() is None
    assert storage.load_run_checkpoint() is None
    assert not [n for n in os.listdir(store) if ".corrupt-" in n]


def test_active_run_checkpoint_round_trips_and_clears(store):
    checkpoint = {
        "mode": "journey",
        "journey": True,
        "waypoints": [[10.0, 106.0], [21.0, 105.8]],
        "engine": {"traveled_m": 12345.0},
        "last_fix": {"lat": 12.0, "lon": 107.0},
    }
    storage.save_run_checkpoint(checkpoint)
    loaded = storage.load_run_checkpoint()
    assert loaded["mode"] == "journey"
    assert loaded["waypoints"] == [(10.0, 106.0), (21.0, 105.8)]
    assert loaded["engine"]["traveled_m"] == 12345.0
    storage.clear_run_checkpoint()
    assert storage.load_run_checkpoint() is None


# ── validation ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("junk", [
    "not-a-coord",
    [1, 2, 3, 4],
    [],
    None,
    {"lat": 1, "lon": 2},
    ["abc", "def"],
    [1000.0, 2000.0],          # out of range
    [float("nan"), 1.0],
])
def test_corrupt_favourites_are_dropped_not_returned_broken(store, junk):
    """
    A bad entry used to survive as `tuple("not-a-coord")` — an 11-element
    tuple of characters — and blew up later at the point of use with an error
    naming neither the file nor the entry.
    """
    (store / "favorites.json").write_text(
        json.dumps({"ok": [21.0, 105.8], "hỏng": junk}), encoding="utf-8")
    favs = storage.list_favorites()
    assert "hỏng" not in favs
    assert favs["ok"] == (21.0, 105.8)
    lat, lon = favs["ok"]                     # unpacking must not raise
    assert (lat, lon) == (21.0, 105.8)


def test_tour_with_no_valid_waypoints_is_reported_as_missing(store):
    (store / "tours.json").write_text(
        json.dumps({"rỗng": {"waypoints": ["junk", None], "settings": {}}}),
        encoding="utf-8")
    assert storage.load_tour("rỗng") is None


def test_tour_keeps_only_the_valid_waypoints(store):
    (store / "tours.json").write_text(
        json.dumps({"lẫn lộn": {
            "waypoints": [[21.0, 105.8], "junk", [10.0, 106.0], [999, 999]],
            "settings": {"speed_kmh": 40},
        }}), encoding="utf-8")
    tour = storage.load_tour("lẫn lộn")
    assert tour["waypoints"] == [(21.0, 105.8), (10.0, 106.0)]
    assert tour["settings"] == {"speed_kmh": 40}


def test_tour_with_non_dict_settings_still_loads(store):
    (store / "tours.json").write_text(
        json.dumps({"x": {"waypoints": [[1.0, 2.0], [3.0, 4.0]],
                          "settings": "nonsense"}}), encoding="utf-8")
    assert storage.load_tour("x")["settings"] == {}


# ── device bookkeeping ────────────────────────────────────────────────────

def test_last_device_is_the_one_most_recently_seen(store):
    """
    WiFi pairing addresses the phone by this UDID, so returning the wrong one
    means trying to reach a phone that is not on the network.

    Insertion order cannot answer this: re-saving an existing key leaves it
    where it was, so plugging A, then B, then A again used to still report B.
    """
    storage.remember_device("UDID-A", "Phone A", "18.0")
    storage.remember_device("UDID-B", "Phone B", "17.5")
    assert storage.last_device()[0] == "UDID-B"

    storage.remember_device("UDID-A", "Phone A", "18.1")   # A seen again
    udid, info = storage.last_device()
    assert udid == "UDID-A", "re-plugging an earlier phone must make it current"
    assert info["version"] == "18.1"


def test_wifi_bookkeeping_key_is_not_mistaken_for_a_device(store):
    storage.remember_device("UDID-A", "Phone A")
    storage.remember_wifi("192.168.1.50", 49152, "Phone A")
    assert "_wifi" not in storage.list_devices()
    assert storage.last_device()[0] == "UDID-A"
    assert storage.last_wifi()["ip"] == "192.168.1.50"


def test_schema_version_is_written_and_not_shown_as_data(store):
    storage.save_tour("a", [(1.0, 2.0), (3.0, 4.0)], {})
    raw = json.loads((store / "tours.json").read_text(encoding="utf-8"))
    assert raw["schema_version"] == storage.SCHEMA_VERSION
    assert "schema_version" not in storage.list_tours()
    assert storage.list_favorites() == {}


def test_a_version_1_file_without_a_wrapper_still_loads(store):
    """Files written before schema versioning must keep working."""
    (store / "tours.json").write_text(
        json.dumps({"cũ": {"waypoints": [[21.0, 105.8], [21.1, 105.9]],
                           "settings": {}}}), encoding="utf-8")
    assert storage.list_tours() == ["cũ"]
    assert storage.load_tour("cũ")["waypoints"] == [(21.0, 105.8), (21.1, 105.9)]


def test_a_file_from_a_newer_schema_is_read_not_wiped(store):
    (store / "favorites.json").write_text(
        json.dumps({"schema_version": 99, "nhà": [21.0, 105.8]}),
        encoding="utf-8")
    assert storage.list_favorites() == {"nhà": (21.0, 105.8)}
    assert not [n for n in os.listdir(store) if ".corrupt-" in n]


# ── round trip ────────────────────────────────────────────────────────────

def test_unicode_names_survive_a_round_trip(store):
    name = "Chuyến đi Hà Giang — Mã Pí Lèng 🏔"
    storage.save_tour(name, [(23.1, 105.3), (23.2, 105.4)], {"speed_kmh": 30})
    assert storage.list_tours() == [name]
    assert storage.load_tour(name)["settings"]["speed_kmh"] == 30


def test_delete_removes_only_the_named_entry(store):
    storage.save_tour("a", [(1.0, 2.0), (3.0, 4.0)], {})
    storage.save_tour("b", [(5.0, 6.0), (7.0, 8.0)], {})
    storage.delete_tour("a")
    assert storage.list_tours() == ["b"]
    storage.delete_tour("không tồn tại")     # must not raise
    assert storage.list_tours() == ["b"]
