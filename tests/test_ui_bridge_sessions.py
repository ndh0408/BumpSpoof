"""Resumable runs and automatic country journeys at the WebUI boundary."""

from core import storage
import ui_bridge


def _isolated_store(tmp_path, monkeypatch):
    app = tmp_path / ".bumpspoof"
    monkeypatch.setattr(storage, "APP_DIR", str(app))
    monkeypatch.setattr(storage, "TOURS_FILE", str(app / "tours.json"))
    monkeypatch.setattr(storage, "FAVS_FILE", str(app / "favorites.json"))
    monkeypatch.setattr(storage, "DEVICES_FILE", str(app / "devices.json"))
    monkeypatch.setattr(storage, "RUN_FILE", str(app / "active_run.json"))
    return app


def test_boot_reports_a_resumable_run(tmp_path, monkeypatch):
    _isolated_store(tmp_path, monkeypatch)
    storage.save_run_checkpoint({
        "mode": "journey",
        "journey": True,
        "waypoints": [[10.0, 106.0], [21.0, 105.8]],
        "progress": {"pct": 42, "traveled_m": 1234},
        "last_fix": {"lat": 12.0, "lon": 107.0},
    })
    api = ui_bridge.Api(ui_bridge.UiBus())
    result = api.get_boot_state()
    resume = result["data"]["resume"]
    assert resume["journey"] is True
    assert resume["pct"] == 42
    assert resume["last_fix"]["lat"] == 12.0


def test_boot_reports_the_remembered_device_for_the_titlebar(tmp_path, monkeypatch):
    _isolated_store(tmp_path, monkeypatch)
    settings = dict(ui_bridge.DEFAULT_SETTINGS)
    settings["device"] = {
        "id": "UDID-A", "name": "Kayn", "platform": "ios",
        "link": "wifi", "os": "18.2", "ip": "192.168.1.50",
    }
    ui_bridge._save_settings(settings)
    api = ui_bridge.Api(ui_bridge.UiBus())
    device = api.get_boot_state()["data"]["device"]
    assert device["name"] == "Kayn"
    assert "WiFi" in device["meta"]
    assert "192.168.1.50" in device["meta"]


def test_old_usb_selection_migrates_to_remembered_wifi(tmp_path, monkeypatch):
    _isolated_store(tmp_path, monkeypatch)
    storage.remember_device("UDID-A", "Kayn", "18.2")
    storage.remember_wifi("192.168.1.50", 49152, "Kayn", [49152])
    settings = dict(ui_bridge.DEFAULT_SETTINGS)
    settings["device"] = {
        "id": "UDID-A", "name": "Kayn", "platform": "ios",
        "link": "usb", "os": "18.2",
    }
    ui_bridge._save_settings(settings)
    api = ui_bridge.Api(ui_bridge.UiBus())
    selected = api.get_settings()["data"]
    assert selected["device"]["link"] == "wifi"
    assert selected["device"]["ip"] == "192.168.1.50"


def test_wifi_scan_reuses_udid_and_address_from_the_first_usb_pair(
        tmp_path, monkeypatch):
    _isolated_store(tmp_path, monkeypatch)
    from core.transport import ios_wifi
    storage.remember_device("UDID-A", "Kayn", "18.2")
    storage.remember_wifi("192.168.1.50", 49152, "Kayn", [49152, 50123])

    class Bus:
        def __init__(self):
            self.events = []
        def emit(self, name, payload):
            self.events.append((name, payload))
        def toast(self, *args):
            pass

    monkeypatch.setattr(ios_wifi, "tls_psk_supported", lambda: True)
    monkeypatch.setattr(ios_wifi, "discover_sync", lambda **kwargs: ios_wifi.Discovery(
        devices=[ios_wifi.WifiDevice("192.168.1.50", 50123, "Kayn", method="nhớ")]))
    bus = Bus()
    api = ui_bridge.Api(bus)
    api._scan_wifi_worker(False)
    wifi_events = [p for name, p in bus.events if name == "wifi"]
    assert wifi_events[0]["devices"][0]["remembered"] is True
    assert wifi_events[-1]["devices"][0]["id"] == "UDID-A"
    assert wifi_events[-1]["devices"][0]["link"] == "wifi"


def test_auto_journey_is_generated_before_the_device_worker_starts(
        tmp_path, monkeypatch):
    _isolated_store(tmp_path, monkeypatch)
    started = []

    class DeferredThread:
        def __init__(self, target=None, args=(), **kwargs):
            self.target, self.args = target, args
        def start(self):
            started.append((self.target, self.args))

    monkeypatch.setattr(ui_bridge.threading, "Thread", DeferredThread)
    api = ui_bridge.Api(ui_bridge.UiBus())
    result = api.start_auto_journey(16.0678, 108.2208)
    payload = result["data"]
    assert payload["started"] is True
    assert payload["mode"] == "journey"
    assert payload["waypoints"][0] == (16.0678, 108.2208)
    assert len(payload["waypoints"]) >= 35
    assert started and started[0][1][0] == "journey"
    checkpoint = storage.load_run_checkpoint()
    assert checkpoint["journey"] is True
    assert checkpoint["progress"]["state"] == "starting"


def test_hold_stop_preserves_checkpoint_and_skips_location_clear(
        tmp_path, monkeypatch):
    _isolated_store(tmp_path, monkeypatch)

    class Engine:
        def stop(self):
            pass
        def snapshot(self):
            return {"traveled_m": 500.0}

    class Transport:
        def __init__(self):
            self.clear = []
        def disconnect(self, clear_location=True):
            self.clear.append(clear_location)

    api = ui_bridge.Api(ui_bridge.UiBus())
    api._engine = Engine()
    api._transport = Transport()
    api._run_context = {
        "mode": "journey", "journey": True,
        "waypoints": [(10.0, 106.0), (21.0, 105.8)],
        "settings": {},
    }
    api._last_fix = {"lat": 12.0, "lon": 107.0}
    api._save_checkpoint(force=True)
    transport = api._transport
    api._stop_worker(api._engine, transport, False, False, False)
    assert transport.clear == [False]
    assert storage.load_run_checkpoint() is not None


def test_clear_all_data_removes_only_app_owned_state(tmp_path, monkeypatch):
    app = _isolated_store(tmp_path, monkeypatch)
    from core import route_cache, tiles
    monkeypatch.setattr(route_cache, "CACHE_DIR", str(app / "routes"))
    monkeypatch.setattr(tiles, "CACHE_DIR", str(app / "tiles"))
    storage.save_tour("x", [(10.0, 106.0), (11.0, 107.0)], {})
    storage.save_favorite("nhà", (10.0, 106.0))
    storage.remember_device("UDID-A", "Phone A")
    (app / "routes").mkdir(parents=True)
    (app / "routes" / "x.json").write_text("{}", encoding="utf-8")
    (app / "tiles").mkdir(parents=True)
    (app / "tiles" / "x.png").write_bytes(b"png")

    api = ui_bridge.Api(ui_bridge.UiBus())
    result = api.clear_all_data()
    assert result["data"]["removed"] >= 5
    assert storage.list_tours() == []
    assert storage.list_favorites() == {}
    assert storage.list_devices() == {}
    assert not (app / "routes").exists()
    assert not (app / "tiles").exists()


def test_stop_cancels_a_start_worker_before_engine_exists(tmp_path, monkeypatch):
    _isolated_store(tmp_path, monkeypatch)
    storage.save_run_checkpoint({
        "mode": "route", "waypoints": [[10.0, 106.0], [11.0, 107.0]],
    })

    class Starting:
        def is_alive(self):
            return True

    api = ui_bridge.Api(ui_bridge.UiBus())
    api._start_thread = Starting()
    assert api._request_stop(clear_checkpoint=True) is True
    assert api._start_cancel.is_set()
    assert storage.load_run_checkpoint() is None


def test_free_speed_setting_updates_a_live_engine(tmp_path, monkeypatch):
    _isolated_store(tmp_path, monkeypatch)

    class Engine:
        running = True
        speed_ms = 1.0
        walk_speed = 1.0
        rest_seconds = 0.0
        loop = False
        pingpong = False
        class Noise:
            sigma_m = 0.0
        noise = Noise()

    api = ui_bridge.Api(ui_bridge.UiBus())
    api._engine = Engine()
    result = api.set_settings({"free_speed_kmh": 15})
    assert result["ok"] is True
    assert api._engine.walk_speed == 15 / 3.6


def test_initial_wifi_connection_retries_before_giving_up(tmp_path, monkeypatch):
    _isolated_store(tmp_path, monkeypatch)

    class Cancel:
        def is_set(self):
            return False
        def wait(self, seconds):
            return False

    class Transport:
        def __init__(self):
            self.calls = 0
            self.disconnects = []
        def connect(self):
            self.calls += 1
            return self.calls == 3
        def disconnect(self, clear_location=True):
            self.disconnects.append(clear_location)

    api = ui_bridge.Api(ui_bridge.UiBus())
    api._start_cancel = Cancel()
    transport = Transport()
    settings = {"device": {"platform": "ios", "link": "wifi"}}
    assert api._connect_transport(transport, settings) is True
    assert transport.calls == 3
    assert transport.disconnects == [False, False]


def test_device_connection_check_opens_real_transport_without_starting_route(
        tmp_path, monkeypatch):
    _isolated_store(tmp_path, monkeypatch)

    class Bus:
        def __init__(self):
            self.events = []
            self.devices = []
        def emit(self, name, payload):
            self.events.append((name, payload))
        def device(self, payload):
            self.devices.append(payload)
        def toast(self, *args):
            pass

    class Transport:
        def __init__(self):
            self.disconnects = []
        def connect(self):
            return True
        def status(self):
            return "iOS 27.0 · DVT qua WiFi"
        def disconnect(self, clear_location=True):
            self.disconnects.append(clear_location)

    bus = Bus()
    api = ui_bridge.Api(bus)
    transport = Transport()
    monkeypatch.setattr(api, "_build_transport", lambda settings: transport)
    settings = {"device": {"name": "Kayn", "platform": "ios", "link": "wifi"}}
    api._test_device_worker(settings)
    assert ("device-test", {"ok": True, "status": "iOS 27.0 · DVT qua WiFi"}) \
        in bus.events
    assert bus.devices[-1]["state"] == "ready"
    assert transport.disconnects == [False]
