"""25 dec: welke datums vraag je aan in Snapchat voor snaps zonder plek of datum."""
import json, os, zipfile
from datetime import datetime, timezone
from kern import snapdatums as sd
from testdata import cfg_voor
from test_locaties import _beeld, _exif, _mtime

UTC = timezone.utc


def _snap(cfg, naam, t, *tags, waar="import"):
    p = os.path.join(cfg[waar], naam)
    _beeld(p, len(naam))
    if tags:
        _exif(p, *tags)
    _mtime(p, t)
    return p


def test_periode_van_eerste_tot_laatste_snap_zonder_gegevens(tmp_path):
    cfg = cfg_voor(str(tmp_path))
    gps = ("-GPSLatitude=1.55", "-GPSLatitudeRef=N", "-GPSLongitude=110.33", "-GPSLongitudeRef=E")
    _snap(cfg, "Snapchat-1.jpg", datetime(2026, 6, 3, 12, tzinfo=UTC))
    _snap(cfg, "Snapchat-22.jpg", datetime(2026, 6, 10, 12, tzinfo=UTC), "-DateTimeOriginal=2026:06:10 14:00:00")   # wel datum, geen plek
    _snap(cfg, "Snapchat-333.jpg", datetime(2026, 1, 1, 12, tzinfo=UTC), "-DateTimeOriginal=2026:01:01 13:00:00", *gps)   # compleet
    _snap(cfg, "IMG_1.jpg", datetime(2020, 1, 1, tzinfo=UTC))                                                       # geen snap
    r = sd.overzicht(cfg, [], "import")
    assert r["totaal"] == {"van": "2026-06-03", "tot": "2026-06-10", "n": 2} and len(r["perioden"]) == 1
    assert (r["snaps"], r["zonder_plek"], r["zonder_datum"]) == (3, 2, 1)
    assert sd.overzicht(cfg, [], "bibliotheek")["totaal"] is None


def test_groot_gat_geeft_losse_perioden_en_middernacht_valt_erin(tmp_path):
    cfg = cfg_voor(str(tmp_path))
    _snap(cfg, "Snapchat-1.jpg", datetime(2026, 2, 1, 12, tzinfo=UTC))
    _snap(cfg, "Snapchat-22.jpg", datetime(2026, 6, 3, 22, 30, tzinfo=UTC))          # in Nederland al 4 juni
    r = sd.overzicht(cfg, [], "import")
    assert [(p["van"], p["n"]) for p in r["perioden"]] == [("2026-02-01", 1), ("2026-06-03", 1)]
    assert r["totaal"]["van"] == "2026-02-01" and r["totaal"]["tot"] == "2026-06-04"


def test_al_gedownloade_periode_en_kapotte_zip(tmp_path):
    cfg = cfg_voor(str(tmp_path))
    _snap(cfg, "Snapchat-1.jpg", datetime(2026, 6, 3, 12, tzinfo=UTC), waar="bibliotheek")
    _snap(cfg, "Snapchat-22.jpg", datetime(2026, 8, 3, 12, tzinfo=UTC), waar="bibliotheek")
    d = sd.exportmap(cfg)
    open(os.path.join(d, "half.zip"), "wb").write(b"PK kapot")
    with zipfile.ZipFile(os.path.join(d, "mydata.zip"), "w") as z:
        z.writestr("json/memories_history.json", json.dumps({"Saved Media": [{"Date": "2026-06-01 10:00:00 UTC"}, {"Date": "2026-06-09 10:00:00 UTC"}]}))
    r = sd.overzicht(cfg, [], "bibliotheek")
    assert r["al_gedownload"] == 1 and r["totaal"]["van"] == "2026-08-03" and r["aantal"] == 1
