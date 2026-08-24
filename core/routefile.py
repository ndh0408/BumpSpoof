"""
routefile.py — import/export a route as GPX, KML or CSV.

Reading a route file means parsing untrusted input, so this module is defensive:
a size cap guards against a giant file, coordinates are range-checked, and XML is
parsed with the stdlib ElementTree (which does not resolve external entities, so
there is no XXE exposure). Anything malformed yields an empty list rather than a
crash.

"An empty list" is a safe answer but a useless explanation, so where the reason
is actually knowable — the CSV has a header and it has no longitude column, the
file is 40 MB, the file is gone — it is raised as a FileImportError carrying a
sentence for the user. load_route() still swallows those (the file dialog has
no handler around it) but logs them; load_route_checked() hands them on.
"""

import csv
import io
import os
import xml.etree.ElementTree as ET
from typing import Dict, List, Optional, Tuple

from .errors import FileImportError
from .logging_setup import get_logger

log = get_logger("routefile")

Coord = Tuple[float, float]

MAX_FILE_BYTES = 32 * 1024 * 1024   # 32 MB — a 500k-point GPX is ~20 MB


def _prologue_end(text: str) -> int:
    """
    Index of the root element's start-tag — everything before it is prologue.

    Only the prologue can contain a DTD, so only the prologue needs scanning
    for one. The check used to be `"<!entity" in text.lower()`, which builds a
    second copy of the entire document: on the 32 MB file the size cap still
    allows, that is 64 MB of allocation and a visible stall, twice, before a
    single coordinate is read. Walking to the root tag instead touches a few
    hundred bytes for any real file.

    Comments are skipped rather than trusted, because `<!-- <gpx> -->` before
    the DOCTYPE would otherwise cut the prologue short and hide the very thing
    we are looking for.
    """
    i, n = 0, len(text)
    while i < n:
        j = text.find("<", i)
        if j < 0:
            return n
        if text.startswith("<!--", j):
            k = text.find("-->", j + 4)
            if k < 0:
                return n            # unterminated comment: it is all prologue
            i = k + 3
            continue
        nxt = text[j + 1:j + 2]
        if nxt == "?" or nxt == "!":
            i = j + 1               # <?xml?>, <!DOCTYPE>, <!ENTITY>: still prologue
            continue
        return j                    # first real element start-tag
    return n


def _parse_xml(text: str) -> "Optional[ET.Element]":
    """
    Parse XML defensively.

    stdlib ElementTree expands internal entities, so a DOCTYPE with nested
    ENTITY definitions is a "billion laughs" bomb, and a DOCTYPE can also carry
    an external-entity (XXE) reference. Prefer defusedxml when installed; when
    it is not, refuse any document carrying a DTD at all — a GPX/KML route file
    never needs one — which closes both holes without a dependency.
    """
    try:
        import defusedxml.ElementTree as DET  # type: ignore
        return DET.fromstring(text)
    except ImportError:
        pass
    except Exception:
        return None
    # No defusedxml: reject documents that declare a DTD/entities outright.
    prologue = text[:_prologue_end(text)].lower()
    if "<!doctype" in prologue or "<!entity" in prologue:
        return None
    try:
        return ET.fromstring(text)
    except ET.ParseError:
        return None


# ── export ───────────────────────────────────────────────────────────────

def to_gpx(points: List[Coord], name: str = "BumpSpoof") -> str:
    head = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<gpx version="1.1" creator="BumpSpoof" '
        'xmlns="http://www.topografix.com/GPX/1/1">\n'
        f"  <trk><name>{_xml_escape(name)}</name><trkseg>\n"
    )
    body = "".join(f'    <trkpt lat="{lat:.6f}" lon="{lon:.6f}"/>\n'
                   for lat, lon in points)
    return head + body + "  </trkseg></trk>\n</gpx>\n"


def to_kml(points: List[Coord], name: str = "BumpSpoof") -> str:
    coords = " ".join(f"{lon:.6f},{lat:.6f},0" for lat, lon in points)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<kml xmlns="http://www.opengis.net/kml/2.2">\n'
        f"  <Document><name>{_xml_escape(name)}</name>\n"
        f"    <Placemark><name>{_xml_escape(name)}</name>\n"
        f"      <LineString><coordinates>{coords}</coordinates></LineString>\n"
        "    </Placemark>\n  </Document>\n</kml>\n"
    )


def to_csv(points: List[Coord]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["lat", "lon"])
    for lat, lon in points:
        w.writerow([f"{lat:.6f}", f"{lon:.6f}"])
    return buf.getvalue()


# ── import ───────────────────────────────────────────────────────────────

def from_gpx(text: str) -> List[Coord]:
    out: List[Coord] = []
    root = _parse_xml(text)
    if root is None:
        return []
    # Accept trkpt, rtept and wpt regardless of namespace.
    for el in root.iter():
        tag = _localname(el.tag)
        if tag in ("trkpt", "rtept", "wpt"):
            c = _coord(el.get("lat"), el.get("lon"))
            if c is not None:
                out.append(c)
    return out


def from_kml(text: str) -> List[Coord]:
    out: List[Coord] = []
    root = _parse_xml(text)
    if root is None:
        return []
    for el in root.iter():
        if _localname(el.tag) == "coordinates" and el.text:
            for tok in el.text.replace("\n", " ").split():
                parts = tok.split(",")
                if len(parts) >= 2:
                    c = _coord(parts[1], parts[0])   # KML is lon,lat[,alt]
                    if c is not None:
                        out.append(c)
    return out


# Column names we answer to, normalised (lower-case, single spaces). People
# export CSV from a dozen tools and half of them are Vietnamese spreadsheets,
# so "Vĩ độ" has to work as well as "Latitude"; the unaccented spellings are
# here because a keyboard without Vietnamese input produces them.
_LAT_NAMES = {"lat", "latitude", "vĩ độ", "vĩđộ", "vi do", "vido"}
_LON_NAMES = {"lon", "lng", "long", "longitude", "kinh độ", "kinhđộ", "kinh do", "kinhdo"}
# Altitude column names. Be honest about the state of this one: **no part of the
# app consumes altitude from a CSV today.** `from_csv()` drops it, and the
# altitude the engine ships comes from `core/elevation.py` (an online terrain
# lookup along the snapped route), which never looks at the imported file. So
# _ALT_NAMES and the alt branch below feed exactly one caller, the public
# `from_csv_with_alt()`, which currently only tests call. It is kept because
# parsing a column the format defines is the parser's job, and because throwing
# the data away *inside the parser* is what would have to be undone the day a
# caller wants it — but nobody should read this and conclude the app honours
# elevation from an imported CSV. It does not.
_ALT_NAMES = {"alt", "altitude", "ele", "elevation", "độ cao", "độcao", "do cao", "docao"}

_MISSING_LABEL = {
    "lat": "vĩ độ (lat / latitude)",
    "lon": "kinh độ (lon / lng / longitude)",
}


def _norm(cell: str) -> str:
    """Fold a header cell to its comparable form: no BOM, no case, one space."""
    return " ".join(str(cell).replace(chr(0xFEFF), "").strip().lower().split())


def _csv_header(row: List[str]) -> Optional[Dict[str, int]]:
    """
    Recognise a header row and map lat/lon/alt onto column indexes.

    Returns None when this row is not a header, which keeps the old positional
    contract (column 0 = lat, column 1 = lon) alive for the headerless files
    people already have. Two ways to not be a header: the row parses as a
    coordinate — data, obviously — or none of its cells is a name we know, in
    which case it is some tool's junk preamble and the row-level parser will
    skip it exactly as it always did.
    """
    if len(row) >= 2 and _coord(row[0], row[1]) is not None:
        return None
    idx: Dict[str, int] = {}
    for i, cell in enumerate(row):
        name = _norm(cell)
        if name in _LAT_NAMES:
            idx.setdefault("lat", i)
        elif name in _LON_NAMES:
            idx.setdefault("lon", i)
        elif name in _ALT_NAMES:
            idx.setdefault("alt", i)
    return idx or None


def from_csv_with_alt(text: str) -> List[Tuple[float, float, Optional[float]]]:
    """
    Parse CSV into (lat, lon, altitude-or-None).

    The header is honoured when there is one. This used to read column 0 and
    column 1 and nothing else, so a perfectly ordinary `name,lon,lat` export
    was imported with latitude and longitude swapped — every point landed in
    the sea off Somalia — and a `lat,lon,ele` file quietly lost its elevation.

    The altitude half of the return value has **no consumer in the app** — see
    the note on `_ALT_NAMES`. This is the public entry point for it if one ever
    appears; `from_csv()` is what the import path actually calls.
    """
    rows = list(csv.reader(io.StringIO(text)))
    start = None
    for i, row in enumerate(rows):
        if any(str(c).strip() for c in row):
            start = i
            break
    if start is None:
        return []

    header = _csv_header(rows[start])
    if header is None:
        lat_i, lon_i, alt_i = 0, 1, None
        data = rows[start:]
    else:
        missing = [k for k in ("lat", "lon") if k not in header]
        if missing:
            # The file *does* have a header, so we can say precisely what is
            # wrong instead of handing back an empty list and letting the user
            # guess whether the file was unreadable, empty, or misnamed.
            raise FileImportError(
                f"CSV header missing {missing}: {[_norm(c) for c in rows[start]]}",
                "File CSV thiếu cột " + " và ".join(_MISSING_LABEL[k] for k in missing)
                + ".\n\nDòng tiêu đề cần cả hai cột, ví dụ:  lat,lon",
            )
        lat_i, lon_i = header["lat"], header["lon"]
        alt_i = header.get("alt")
        data = rows[start + 1:]

    out: List[Tuple[float, float, Optional[float]]] = []
    for row in data:
        if len(row) <= max(lat_i, lon_i):
            continue
        c = _coord(row[lat_i], row[lon_i])
        if c is None:
            continue
        alt: Optional[float] = None
        if alt_i is not None and len(row) > alt_i:
            try:
                alt = float(row[alt_i])
            except (TypeError, ValueError):
                alt = None      # a blank or "N/A" altitude is not a bad point
        out.append((c[0], c[1], alt))
    return out


def from_csv(text: str) -> List[Coord]:
    """Parse CSV into (lat, lon) pairs, dropping any altitude column."""
    # Callers of this one want waypoints, and a waypoint is a 2-tuple
    # everywhere else in the app; altitude is available through
    # from_csv_with_alt for the code that can use it.
    return [(lat, lon) for lat, lon, _alt in from_csv_with_alt(text)]


# ── file dispatch ────────────────────────────────────────────────────────

def save_route(path: str, points: List[Coord], name: str = "BumpSpoof") -> None:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".kml":
        data = to_kml(points, name)
    elif ext == ".csv":
        data = to_csv(points)
    else:
        data = to_gpx(points, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(data)


def _parse_by_extension(path: str, text: str) -> List[Coord]:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".gpx":
        return from_gpx(text)
    if ext == ".kml":
        return from_kml(text)
    if ext == ".csv":
        return from_csv(text)
    # Unknown extension: sniff the content.
    stripped = text.lstrip()
    if "<kml" in stripped[:200]:
        return from_kml(text)
    if "<gpx" in stripped[:200] or "<trkpt" in text[:2000]:
        return from_gpx(text)
    return from_csv(text)


def load_route_checked(path: str) -> List[Coord]:
    """
    Read a route file and raise FileImportError, with a reason, on failure.

    Use this from anywhere that can show the user `exc.user_message`. The
    forgiving load_route() below stays for the file-dialog path, which has no
    handler around it — but "returns []" is not a diagnosis, and "File không
    chứa toạ độ hợp lệ, hoặc quá lớn / sai định dạng" makes the user guess
    between three unrelated causes we already know how to tell apart.
    """
    try:
        size = os.path.getsize(path)
    except OSError as exc:
        raise FileImportError(
            f"stat {path!r}: {exc}",
            "Không mở được file tuyến.\n\nFile có còn ở đó không?",
        ) from exc
    if size > MAX_FILE_BYTES:
        raise FileImportError(
            f"{size} bytes > MAX_FILE_BYTES ({MAX_FILE_BYTES})",
            f"File quá lớn ({size / (1024 * 1024):.0f} MB, tối đa "
            f"{MAX_FILE_BYTES // (1024 * 1024)} MB).",
        )
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError as exc:
        raise FileImportError(
            f"read {path!r}: {exc}",
            "Không đọc được nội dung file tuyến.",
        ) from exc
    return _parse_by_extension(path, text)


def load_route(path: str) -> List[Coord]:
    """
    Read a route file, dispatching by extension. [] on any problem.

    Deliberately forgiving: the UI calls this straight from a file dialog with
    no try/except around it, so an exception here would take the window down
    over a bad CSV. The reason is not thrown away though — it goes to the log,
    and load_route_checked() hands it to callers that can display it.
    """
    try:
        return load_route_checked(path)
    except FileImportError as exc:
        log.warning("Không nhập được %s: %s", os.path.basename(path), exc.detail or exc)
        return []


# ── helpers ──────────────────────────────────────────────────────────────

def _localname(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _coord(lat_s, lon_s) -> "Coord | None":
    try:
        lat, lon = float(lat_s), float(lon_s)
    except (TypeError, ValueError):
        return None
    if -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0:
        return (lat, lon)
    return None


def _xml_escape(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;")
             .replace(">", "&gt;").replace('"', "&quot;"))
