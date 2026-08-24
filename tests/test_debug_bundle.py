"""Debug bundle — the ZIP must explain the link without leaking identities."""

import io
import json
import zipfile

from core import debug_bundle


def _zip_from(collect_args, monkeypatch, tmp_path):
    """Build a bundle with the export dir pinned to tmp; return name→bytes."""
    out_dir = tmp_path / "exports"
    monkeypatch.setattr(debug_bundle, "_app_version", lambda: "2.1.0")
    # Redirect the export root by pointing expanduser at tmp.
    import core.debug_bundle as db
    monkeypatch.setattr(db.os.path, "expanduser", lambda p: str(tmp_path / "home"))
    path = debug_bundle.collect(*collect_args)
    assert str(out_dir) in path or (tmp_path / "home") in __import__("pathlib").Path(path).parents
    with zipfile.ZipFile(path) as zf:
        return {n: zf.read(n) for n in zf.namelist()}


def test_sanitize_settings_strips_device_identity():
    settings = {
        "speed_kmh": 40.0,
        "noise_m": 4.0,
        "device": {
            "id": "DEADBEEF-1122334455667788",   # UDID
            "name": "Kayn",
            "platform": "ios",
            "link": "wifi",
            "ip": "192.168.1.50",                 # private network info
            "port": 49152,
            "os": "18.2",
        },
        "unknown_key_that_must_not_leak": "secret-value",
    }
    clean = debug_bundle.sanitize_settings(settings)
    blob = json.dumps(clean)
    assert "DEADBEEF" not in blob
    assert "192.168.1.50" not in blob
    assert "49152" not in blob
    assert "unknown_key" not in blob
    assert clean["device"] == {"platform": "ios", "link": "wifi"}
    assert clean["speed_kmh"] == 40.0


def test_sanitize_settings_redacts_long_hex_in_strings():
    settings = {"osrm_host": "http://DEADBEEF1122334455667788.example.com"}
    clean = debug_bundle.sanitize_settings(settings)
    assert "DEADBEEF1122334455667788" not in json.dumps(clean)


def test_bundle_contains_expected_files_and_no_secrets(monkeypatch, tmp_path):
    from core.diagnostics import Check

    checks = [Check("Python", "PASS", "3.13.0")]
    status = {
        "backend": {"platform": "android", "backend_id": "emu",
                    "mock_state": "false", "device_label": "emulator-5554"},
        "telemetry": {"state": "running", "stay_elapsed_s": 12.0},
    }
    settings = {
        "speed_kmh": 40,
        "device": {"id": "ABC123", "serial": "R58NABCDEFGH12345"},
    }
    files = _zip_from((status, settings, checks), monkeypatch, tmp_path)

    names = set(files)
    assert {"info.txt", "doctor_system.txt", "transport_status.json",
            "settings_sanitized.json", "log_tail.txt"} <= names

    info = json.loads(files["info.txt"].decode("utf-8"))
    assert info["version"] == "2.1.0"
    status_doc = files["transport_status.json"].decode("utf-8")
    assert "emulator-5554" in status_doc          # transport label is allowed
    settings_doc = files["settings_sanitized.json"].decode("utf-8")
    assert "ABC123" not in settings_doc           # device id never ships
    assert "R58NABCDEFGH12345" not in settings_doc
