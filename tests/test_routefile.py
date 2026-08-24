"""Route import/export: round-trips, malformed input, and XML-bomb defence."""

import pytest

from core import routefile as rf
from core.errors import FileImportError


PTS = [(10.762622, 106.660172), (16.047079, 108.206230), (21.028511, 105.804817)]

# A GPX that looks like something a real device or site exports: default GPX
# namespace, two vendor namespaces, a schemaLocation, and all three point
# flavours. The parser matched local names for a reason — this is the shape
# that arrives in practice, and an ElementTree query written as "trkpt" finds
# nothing in it.
STRAVA_GPX = """<?xml version="1.0" encoding="UTF-8"?>
<gpx creator="StravaGPX" version="1.1"
     xmlns="http://www.topografix.com/GPX/1/1"
     xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
     xmlns:gpxtpx="http://www.garmin.com/xmlschemas/TrackPointExtension/v1"
     xmlns:gpxx="http://www.garmin.com/xmlschemas/GpxExtensions/v3"
     xsi:schemaLocation="http://www.topografix.com/GPX/1/1 gpx.xsd">
  <metadata><time>2024-01-01T00:00:00Z</time></metadata>
  <wpt lat="10.762622" lon="106.660172"><name>Chợ Bến Thành</name></wpt>
  <rte><name>Tuyến</name>
    <rtept lat="16.047079" lon="108.206230"><ele>5.0</ele></rtept>
  </rte>
  <trk><name>Chặng 1</name><type>9</type>
    <trkseg>
      <trkpt lat="21.028511" lon="105.804817">
        <ele>12.3</ele><time>2024-01-01T00:00:05Z</time>
        <extensions>
          <gpxtpx:TrackPointExtension><gpxtpx:hr>121</gpxtpx:hr></gpxtpx:TrackPointExtension>
        </extensions>
      </trkpt>
    </trkseg>
  </trk>
</gpx>
"""

NAMESPACED_KML = """<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2"
     xmlns:gx="http://www.google.com/kml/ext/2.2">
  <Document>
    <name>Chuyến đi</name>
    <Placemark>
      <name>Điểm đầu</name>
      <Point><coordinates>106.660172,10.762622,0</coordinates></Point>
    </Placemark>
    <Placemark>
      <LineString>
        <tessellate>1</tessellate>
        <coordinates>
          108.206230,16.047079,0
          105.804817,21.028511,12.5
        </coordinates>
      </LineString>
    </Placemark>
  </Document>
</kml>
"""


def test_gpx_roundtrip():
    text = rf.to_gpx(PTS, "Test")
    back = rf.from_gpx(text)
    assert len(back) == len(PTS)
    for (a1, a2), (b1, b2) in zip(back, PTS):
        assert abs(a1 - b1) < 1e-5 and abs(a2 - b2) < 1e-5


def test_kml_roundtrip():
    back = rf.from_kml(rf.to_kml(PTS, "Test"))
    assert len(back) == len(PTS)
    assert abs(back[0][0] - PTS[0][0]) < 1e-5


def test_csv_roundtrip():
    back = rf.from_csv(rf.to_csv(PTS))
    assert back == [(round(a, 6), round(b, 6)) for a, b in PTS]


def test_from_gpx_malformed_returns_empty():
    assert rf.from_gpx("not xml at all") == []
    assert rf.from_gpx("<gpx><trk><trkseg></trkseg></trk></gpx>") == []


def test_from_gpx_rejects_out_of_range():
    bad = ('<gpx><trk><trkseg>'
           '<trkpt lat="200" lon="500"/>'
           '<trkpt lat="10.0" lon="106.0"/>'
           '</trkseg></trk></gpx>')
    assert rf.from_gpx(bad) == [(10.0, 106.0)]


def test_xml_bomb_is_refused():
    """A billion-laughs DOCTYPE must not be expanded — return [], not hang."""
    bomb = (
        '<?xml version="1.0"?>\n'
        '<!DOCTYPE lolz [\n'
        '  <!ENTITY lol "lol">\n'
        '  <!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">\n'
        '  <!ENTITY lol3 "&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;">\n'
        ']>\n'
        '<gpx><trk><trkseg><trkpt lat="10.0" lon="106.0"/>&lol3;</trkseg></trk></gpx>'
    )
    # Must return quickly with no expansion (either refused, or defused).
    assert rf.from_gpx(bomb) in ([], [(10.0, 106.0)])


def test_load_save_dispatch_by_extension(tmp_path):
    for ext in (".gpx", ".kml", ".csv"):
        p = tmp_path / f"route{ext}"
        rf.save_route(str(p), PTS, "T")
        back = rf.load_route(str(p))
        assert len(back) == len(PTS), ext


def test_load_oversized_file_returns_empty(tmp_path, monkeypatch):
    p = tmp_path / "big.csv"
    p.write_text("lat,lon\n10.0,106.0\n")
    monkeypatch.setattr(rf, "MAX_FILE_BYTES", 5)  # smaller than the file
    assert rf.load_route(str(p)) == []


def test_load_unknown_extension_sniffs(tmp_path):
    p = tmp_path / "route.dat"
    p.write_text(rf.to_gpx(PTS))
    assert len(rf.load_route(str(p))) == len(PTS)


# ── GPX / KML as they actually arrive ─────────────────────────────────────

def test_gpx_wpt_rtept_and_trkpt_all_import():
    """wpt and rtept parsing existed but nothing ever proved it worked."""
    got = rf.from_gpx(STRAVA_GPX)
    assert got == [(10.762622, 106.660172),
                   (16.047079, 108.206230),
                   (21.028511, 105.804817)]


def test_gpx_vendor_namespaces_do_not_confuse_the_parser():
    """gpxtpx:hr and friends are not points and must not be counted as any."""
    assert len(rf.from_gpx(STRAVA_GPX)) == 3


def test_gpx_keeps_document_order():
    got = rf.from_gpx(STRAVA_GPX)
    assert got[0][0] < got[1][0] < got[2][0]      # south to north, as written


def test_kml_with_namespaces_and_mixed_placemarks():
    got = rf.from_kml(NAMESPACED_KML)
    assert got == [(10.762622, 106.660172),
                   (16.047079, 108.206230),
                   (21.028511, 105.804817)]


def test_kml_altitude_component_is_ignored_not_misread_as_a_coordinate():
    got = rf.from_kml(NAMESPACED_KML)
    assert all(-90 <= lat <= 90 and -180 <= lon <= 180 for lat, lon in got)


def test_load_route_reads_a_namespaced_gpx_file(tmp_path):
    p = tmp_path / "strava.gpx"
    p.write_text(STRAVA_GPX, encoding="utf-8")
    assert len(rf.load_route(str(p))) == 3


# ── DTD scanning without copying the whole document ───────────────────────

def test_prologue_stops_at_the_root_element():
    """The old check lower()-ed the entire 32 MB document. Twice."""
    text = '<?xml version="1.0"?><gpx>' + '<trkpt lat="1" lon="2"/>' * 500 + "</gpx>"
    assert rf._prologue_end(text) == text.index("<gpx>")


def test_prologue_still_contains_a_doctype_hidden_behind_a_comment():
    text = ('<?xml version="1.0"?>\n<!-- <gpx> decoy -->\n'
            '<!DOCTYPE gpx [<!ENTITY x "boom">]>\n<gpx/>')
    prologue = text[:rf._prologue_end(text)]
    assert "<!DOCTYPE" in prologue and "<!ENTITY" in prologue


def test_dtd_behind_a_comment_is_still_refused():
    text = ('<?xml version="1.0"?>\n<!-- <gpx> decoy -->\n'
            '<!DOCTYPE gpx [<!ENTITY x "boom">]>\n'
            '<gpx><trk><trkseg><trkpt lat="10.0" lon="106.0"/></trkseg></trk></gpx>')
    assert rf.from_gpx(text) == []


def test_unterminated_comment_is_not_an_infinite_loop():
    assert rf.from_gpx('<!-- never closed <gpx>') == []


# ── CSV: headers, column names, and saying why ────────────────────────────

def test_csv_header_is_honoured_whatever_the_column_order():
    """`name,lon,lat` used to import every point mirrored into the sea."""
    text = "name,lon,lat\nBến Thành,106.660172,10.762622\nHuế,107.5,16.4\n"
    assert rf.from_csv(text) == [(10.762622, 106.660172), (16.4, 107.5)]


def test_csv_accepts_the_usual_spellings():
    for header in ("lat,lon", "Latitude,Longitude", "LAT,LNG", "lat,long"):
        text = f"{header}\n10.5,106.5\n"
        assert rf.from_csv(text) == [(10.5, 106.5)], header


def test_csv_accepts_vietnamese_headers():
    text = "Vĩ độ,Kinh độ\n10.5,106.5\n"
    assert rf.from_csv(text) == [(10.5, 106.5)]


def test_csv_accepts_unaccented_vietnamese_headers():
    """Typed on a keyboard with no Vietnamese input — still the same file."""
    text = "vi do,kinh do\n10.5,106.5\n"
    assert rf.from_csv(text) == [(10.5, 106.5)]


def test_csv_header_with_a_byte_order_mark():
    """Excel writes a BOM, and it lands glued to the first header cell."""
    text = "﻿lat,lon\n10.5,106.5\n"
    assert rf.from_csv(text) == [(10.5, 106.5)]


def test_csv_ignores_columns_it_does_not_know():
    text = "time,lat,lon,hr\n2024-01-01,10.5,106.5,120\n"
    assert rf.from_csv(text) == [(10.5, 106.5)]


def test_csv_altitude_column_is_captured():
    text = "lat,lon,ele\n10.5,106.5,12.5\n10.6,106.6,\n"
    assert rf.from_csv_with_alt(text) == [(10.5, 106.5, 12.5), (10.6, 106.6, None)]


def test_csv_altitude_aliases():
    for name in ("alt", "altitude", "ele", "elevation", "Độ cao"):
        text = f"lat,lon,{name}\n10.5,106.5,7\n"
        assert rf.from_csv_with_alt(text) == [(10.5, 106.5, 7.0)], name


def test_headerless_csv_keeps_the_old_positional_behaviour():
    """Files people already have have no header at all."""
    assert rf.from_csv("10.5,106.5\n11.0,107.0\n") == [(10.5, 106.5), (11.0, 107.0)]


def test_unrecognised_preamble_row_is_skipped_not_treated_as_a_header():
    text = "# xuất từ máy GPS\n10.5,106.5\n"
    assert rf.from_csv(text) == [(10.5, 106.5)]


def test_csv_with_unknown_column_names_falls_back_to_positional():
    assert rf.from_csv("x,y\n10.5,106.5\n") == [(10.5, 106.5)]


def test_blank_csv_is_empty_not_an_error():
    assert rf.from_csv("") == []
    assert rf.from_csv("\n\n") == []


def test_missing_longitude_column_says_which_one():
    with pytest.raises(FileImportError) as exc:
        rf.from_csv("name,lat,ele\nA,10.5,12\n")
    assert "kinh độ" in exc.value.user_message
    assert "vĩ độ" not in exc.value.user_message      # that one was present


def test_missing_latitude_column_says_which_one():
    with pytest.raises(FileImportError) as exc:
        rf.from_csv("name,lon\nA,106.5\n")
    assert "vĩ độ" in exc.value.user_message


def test_import_error_carries_detail_for_the_log_and_prose_for_the_user():
    with pytest.raises(FileImportError) as exc:
        rf.from_csv("name,lon\nA,106.5\n")
    assert "lat" in exc.value.detail                  # technical, for the log
    assert "Traceback" not in exc.value.user_message  # never shown to a person


def test_load_route_stays_forgiving_and_logs_the_reason(tmp_path, log_capture):
    """The UI calls this with no try/except — it must not raise."""
    rec = log_capture("routefile")
    p = tmp_path / "bad.csv"
    p.write_text("name,lon\nA,106.5\n", encoding="utf-8")
    assert rf.load_route(str(p)) == []
    assert rec.records


def test_load_route_checked_raises_with_the_reason(tmp_path):
    p = tmp_path / "bad.csv"
    p.write_text("name,lon\nA,106.5\n", encoding="utf-8")
    with pytest.raises(FileImportError) as exc:
        rf.load_route_checked(str(p))
    assert "vĩ độ" in exc.value.user_message


def test_load_route_checked_explains_an_oversized_file(tmp_path, monkeypatch):
    p = tmp_path / "big.csv"
    p.write_text("lat,lon\n10.0,106.0\n")
    monkeypatch.setattr(rf, "MAX_FILE_BYTES", 5)
    with pytest.raises(FileImportError) as exc:
        rf.load_route_checked(str(p))
    assert "lớn" in exc.value.user_message


def test_load_route_checked_explains_a_missing_file(tmp_path):
    with pytest.raises(FileImportError):
        rf.load_route_checked(str(tmp_path / "khong-co.gpx"))


def test_csv_roundtrip_survives_the_header_it_writes():
    """to_csv writes `lat,lon`; from_csv must read it as a header, not data."""
    assert rf.from_csv(rf.to_csv(PTS)) == [(round(a, 6), round(b, 6)) for a, b in PTS]
