"""Sneller laden, taak 1: metadata-cache."""
import json, os, threading, pytest
import testdata
from kern import bibliotheek as bb, media, metacache

KUCHING = "2026/2026-09 Maleisië (Kuching)"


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
    eerste = bb.inhoud(bib, KUCHING, [])
    assert teller["n"] == 1
    tweede = bb.inhoud(bib, KUCHING, [])
    assert teller["n"] == 1 and tweede == eerste


def test_veranderd_bestand_wordt_opnieuw_gelezen(bib, teller):
    bb.inhoud(bib, KUCHING, [])
    p = os.path.join(bib["bibliotheek"], *KUCHING.split("/"), "IMG_20260926_101500.jpg")
    testdata.exif(p, "-DateTimeOriginal=2026:09:29 08:00:00")   # grootte én mtime veranderen
    teller["paden"].clear()
    r = bb.inhoud(bib, KUCHING, [])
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
    bb.inhoud(bib, KUCHING, [])
    open(os.path.join(bib["werkmap"], metacache.NAAM), "wb").write(b"dit is geen database" * 100)
    bb._MAPCACHE.clear()                                         # 19 dec: anders komt de map uit het geheugen
    r = bb.inhoud(bib, KUCHING, [])
    assert r["dagen"] and os.path.exists(os.path.join(bib["werkmap"], metacache.NAAM + ".kapot"))
    teller["n"] = 0
    bb._MAPCACHE.clear()
    bb.inhoud(bib, KUCHING, [])
    assert teller["n"] == 0                                      # opnieuw opgebouwd en weer bruikbaar


def test_opwarmen_vult_cache_en_stopt(bib, teller):
    n = metacache.opwarmen(bib, threading.Event())
    assert n >= 3
    teller["n"] = 0
    bb.inhoud(bib, KUCHING, [])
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


def test_map_laden_zonder_stat_per_bestand(bib, monkeypatch):
    """19 dec: op Windows kost elke losse stat/isfile tijd (virusscanner); scandir geeft het al."""
    bb.inhoud(bib, KUCHING, [])
    bb._MAPCACHE.clear()
    echt_stat, echt_isfile = os.stat, os.path.isfile

    def geen_media(echt, wat):
        def f(p, *a, **k):
            if media.is_media(str(p)):
                raise AssertionError(f"losse {wat}: {p}")
            return echt(p, *a, **k)
        return f
    monkeypatch.setattr(os, "stat", geen_media(echt_stat, "stat"))
    monkeypatch.setattr(os.path, "isfile", geen_media(echt_isfile, "isfile"))
    assert bb.inhoud(bib, KUCHING, [])["dagen"]


def test_map_uit_geheugen_tot_er_iets_verandert(bib, monkeypatch):
    eerste = bb.inhoud(bib, KUCHING, [])
    tel = {"n": 0}
    echt = metacache.lees
    monkeypatch.setattr(metacache, "lees", lambda *a, **k: (tel.__setitem__("n", tel["n"] + 1), echt(*a, **k))[1])
    assert bb.inhoud(bib, KUCHING, []) == eerste and tel["n"] == 0             # niets veranderd: direct uit het geheugen
    assert bb.inhoud(bib, KUCHING, [{"naam": "x", "van": "2026-01-01", "tot": "2026-01-02", "tz": "Asia/Tokyo"}]) and tel["n"] == 1
    d = os.path.join(bib["bibliotheek"], *KUCHING.split("/"))
    p = os.path.join(d, sorted(f for f in os.listdir(d) if f.endswith(".jpg"))[0])
    os.rename(p, p + ".weg")                                                  # bestand weg: opnieuw opbouwen
    na = bb.inhoud(bib, KUCHING, [])
    assert sum(len(x["items"]) for x in na["dagen"]) == sum(len(x["items"]) for x in eerste["dagen"]) - 1
