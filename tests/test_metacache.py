"""Sneller laden, taak 1: metadata-cache."""
import json, os, threading, pytest
import testdata
from kern import bibliotheek as bb, media, metacache

DAVAO = "2026/2026-09 Filipijnen (Davao)"


@pytest.fixture
def bib(tmp_path):
    testdata.maak(str(tmp_path))
    cfg = testdata.cfg_voor(str(tmp_path))
    os.makedirs(cfg["werkmap"], exist_ok=True)
    return cfg


@pytest.fixture
def teller(monkeypatch):
    aantal = {"n": 0, "paden": []}
    echt = media.exif

    def tel(exiftool, paden):
        aantal["n"] += 1
        aantal["paden"] += list(paden)
        return echt(exiftool, paden)
    monkeypatch.setattr(media, "exif", tel)
    return aantal


def test_tweede_inhoud_gebruikt_cache(bib, teller):
    eerste = bb.inhoud(bib, DAVAO, [])
    assert teller["n"] == 1
    tweede = bb.inhoud(bib, DAVAO, [])
    assert teller["n"] == 1 and tweede == eerste


def test_veranderd_bestand_wordt_opnieuw_gelezen(bib, teller):
    bb.inhoud(bib, DAVAO, [])
    p = os.path.join(bib["bibliotheek"], *DAVAO.split("/"), "IMG_20260926_101500.jpg")
    testdata.exif(p, "-DateTimeOriginal=2026:09:29 08:00:00")   # grootte én mtime veranderen
    teller["paden"].clear()
    r = bb.inhoud(bib, DAVAO, [])
    assert [os.path.basename(x) for x in teller["paden"]] == ["IMG_20260926_101500.jpg"]
    assert "2026-09-29" in [d["dag"] for d in r["dagen"]]


def test_leeg_resultaat_wordt_onthouden(bib, monkeypatch):
    """ExifTool gaf het bestand terug, maar zonder datum/GPS: onthouden, niet elke keer opnieuw lezen."""
    p = os.path.join(bib["bibliotheek"], "2025", "IMG_20250301_120000.jpg")
    n = {"n": 0}

    def leeg(exiftool, paden):
        n["n"] += 1
        return {os.path.normcase(os.path.normpath(x)): {"SourceFile": x} for x in paden}
    monkeypatch.setattr(media, "exif", leeg)
    assert list(metacache.lees(bib, [p]).values()) == [{"SourceFile": p}]
    metacache.lees(bib, [p])
    assert n["n"] == 1


def test_mislukte_exiftool_wordt_niet_onthouden(bib, monkeypatch):
    """18 dec: time-out of fout = geen antwoord voor dat bestand -> niet als 'zonder datum' vastleggen."""
    p = os.path.join(bib["bibliotheek"], "2025", "IMG_20250301_120000.jpg")
    n = {"n": 0}

    def mislukt(exiftool, paden):
        n["n"] += 1
        return {}
    monkeypatch.setattr(media, "exif", mislukt)
    assert metacache.lees(bib, [p]) == {}
    metacache.lees(bib, [p])
    assert n["n"] == 2                                  # volgende keer opnieuw proberen


def test_kapotte_db_herstelt(bib, teller):
    bb.inhoud(bib, DAVAO, [])
    open(os.path.join(bib["werkmap"], metacache.NAAM), "wb").write(b"dit is geen database" * 100)
    r = bb.inhoud(bib, DAVAO, [])
    assert r["dagen"] and os.path.exists(os.path.join(bib["werkmap"], metacache.NAAM + ".kapot"))
    teller["n"] = 0
    bb.inhoud(bib, DAVAO, [])
    assert teller["n"] == 0                                      # opnieuw opgebouwd en weer bruikbaar


def test_opwarmen_vult_cache_en_stopt(bib, teller):
    n = metacache.opwarmen(bib, threading.Event())
    assert n >= 3
    teller["n"] = 0
    bb.inhoud(bib, DAVAO, [])
    assert teller["n"] == 0
    stop = threading.Event(); stop.set()
    assert metacache.opwarmen(bib, stop) == 0


def test_opwarmen_wacht_zolang_actie_loopt(bib, teller):
    stop = threading.Event()
    wacht = {"n": 0}

    def bezig():
        wacht["n"] += 1
        if wacht["n"] > 2:
            stop.set()
        return True
    assert metacache.opwarmen(bib, stop, bezig) == 0 and teller["n"] == 0
