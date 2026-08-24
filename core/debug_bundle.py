"""
debug_bundle.py — one sanitized ZIP for bug reports ("Xuất gói debug").

Contents, and the reason each is safe to ship:

  info.txt                 app version, Python, OS, wall-clock time
  doctor_system.txt        the same report the in-app doctor prints
  transport_status.json    structured backend + engine telemetry snapshot
  settings_sanitized.json  whitelisted keys only — the selected device is cut
                           down to platform/link (no UDID, no IP, no serial)
  log_tail.txt             tail of the app log; the redaction filter already
                           masks UUID/UDID/long-hex secrets at write time

Deliberately NOT included: pairing records, PSKs, tokens, full log history,
route caches, tile caches, the raw devices.json / settings.json files. A bug
report should explain the state of the link, not leak identities.
"""

from __future__ import annotations

import json
import os
import platform as _platform
import sys
import time
import zipfile
from typing import Any, Dict, List

from . import diagnostics
from .logging_setup import LOG_FILE, get_logger, redact

log = get_logger("debugbundle")

#: Settings keys that may leave the machine, with device reduced to a shape.
_SETTINGS_ALLOWLIST = (
    "speed_kmh", "speed_mode", "free_speed_kmh", "noise_m", "rest_s",
    "terrain", "loop", "pingpong", "snap", "snap_profile", "osrm_host",
    "osrm_fallback", "leg_timeout_s", "leg_retries", "tile_source",
    "auto_reconnect_min", "reconnect_forever", "prefer_wifi", "deep_scan",
    "remember_device", "android_fallback_policy", "stay_minutes",
    "stay_tick_s", "stay_enabled", "gps_env", "theme", "language",
    "wizard_done", "wizard_step",
)

_LOG_TAIL_BYTES = 64 * 1024          # ~ last few hundred lines


def sanitize_settings(values: Dict[str, Any]) -> Dict[str, Any]:
    """Whitelist → redact strings → shrink the device entry to its shape."""
    out: Dict[str, Any] = {}
    for key in _SETTINGS_ALLOWLIST:
        if key in values:
            value = values[key]
            if isinstance(value, str):
                value = redact(value)
            out[key] = value
    device = values.get("device")
    if isinstance(device, dict):
        out["device"] = {
            "platform": device.get("platform"),
            "link": device.get("link"),
            # id/ip/ports stay out: an IP is private network information under
            # our own sanitizer policy, and a UDID is an identity.
        }
    return out


def _log_tail() -> str:
    try:
        with open(LOG_FILE, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            fh.seek(max(0, size - _LOG_TAIL_BYTES))
            data = fh.read()
        return data.decode("utf-8", errors="replace")
    except OSError:
        return "(không đọc được log)"


def collect(transport_status: Dict[str, Any], settings: Dict[str, Any],
            doctor_checks: List) -> str:
    """
    Build the ZIP and return its path. Raises only on real I/O failure.

    `doctor_checks` are core.diagnostics Check objects from a fresh run; the
    caller (ui_bridge worker) runs them so the bundle matches what the user
    just saw on screen.
    """
    stamp = time.strftime("%Y%m%d-%H%M%S")
    out_dir = os.path.join(os.path.expanduser("~"), ".bumpspoof", "exports")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"bumpspoof-debug-{stamp}.zip")

    info = {
        "version": _app_version(),
        "python": ".".join(map(str, sys.version_info[:3])),
        "os": f"{_platform.system()} {_platform.release()} {_platform.machine()}",
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "contents_note": "Dữ liệu đã lọc: không có UDID/IP/serial/log đầy đủ.",
    }
    status = {
        "backend": transport_status.get("backend"),
        "telemetry": transport_status.get("telemetry"),
    }

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("info.txt", json.dumps(info, ensure_ascii=False, indent=2))
        zf.writestr(
            "doctor_system.txt",
            diagnostics.format_report(doctor_checks),
        )
        zf.writestr("transport_status.json",
                    json.dumps(status, ensure_ascii=False, indent=2,
                               default=str))
        zf.writestr("settings_sanitized.json",
                    json.dumps(sanitize_settings(settings),
                               ensure_ascii=False, indent=2))
        zf.writestr("log_tail.txt", _log_tail())
    log.info("Đã xuất gói debug: %s", path)
    return path


def _app_version() -> str:
    from . import __version__
    return __version__
