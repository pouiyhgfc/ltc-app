"""Taak 5: Bibliotheek — mappen per dag bekijken, verplaatsen, ongedaan maken, nieuwe trip."""
import json, os, pytest
import testdata
from testdata import TRIPS, plaatje, exif
from kern import bibliotheek as bb
from kern import trips as tripsmod

DAVAO = "2026/2026-09 Filipijnen (Davao)"


@pytest.fixture(scope="module")
def bib(tmp_path_factory):
    root = tmp_path_factory.mktemp("bib")                 # één keer bouwen (traag); tests laten de map heel
    testdata.maak(str(root))
    cfg = testdata.cfg_voor(str(root))
    os.makedirs(cfg["werkmap"], exist_ok=True)
    return cfg, str(root / "log.tsv")


def pad(cfg, rel):
    return os.path.join(cfg["bibliotheek"], *rel.split("/"))


def test_boom_telt_mappen(bib):
    cfg, log = bib
    b = {x["rel"]: x["n"] for x in bb.boom(cfg["bibliotheek"])}
    assert b[DAVAO] == len([f for f in os.listdir(pad(cfg, DAVAO)) if f.endswith(".jpg")]) >= 2 and b["2025"] >= 1 and "2026/2026-08 Taiwan exchange/2026-10-15 Taipei" not in b


def test_inhoud_per_dag(bib):
    cfg, log = bib
    d = bb.inhoud(cfg, DAVAO, TRIPS)
    assert [x["dag"] for x in d["dagen"]][:2] == ["2026-09-26", "2026-09-27"]
    assert d["dagen"][0]["items"][0]["naam"] == "IMG_20260926_101500.jpg" and d["dagen"][0]["items"][0]["video"] is False


def test_verplaats_en_ongedaan(bib):
    cfg, log = bib
    a, b = pad(cfg, DAVAO + "/IMG_20260926_101500.jpg"), pad(cfg, DAVAO + "/IMG_20260927_210000.jpg")
    assert bb.verplaats(cfg, [a, b], "2025", log) == {"gedaan": 2, "overgeslagen": 0}
    assert os.path.exists(pad(cfg, "2025/IMG_20260926_101500.jpg")) and not os.path.exists(a)
    assert bb.ongedaan(cfg, log) == {"teruggezet": 2, "overgeslagen": 0}
    assert os.path.exists(a) and os.path.exists(b)
    assert bb.ongedaan(cfg, log) == {"teruggezet": 0, "overgeslagen": 0}


def test_zelfde_map_en_buiten_bib(bib, tmp_path):        # Review Focus 5
    cfg, log = bib
    a = pad(cfg, "2025/IMG_20250301_120000.jpg")
    assert bb.verplaats(cfg, [a], "2025", log) == {"gedaan": 0, "overgeslagen": 1}
    with pytest.raises(ValueError):
        bb.verplaats(cfg, [a], "../buiten", log)
    elders = tmp_path / "elders.jpg"; plaatje(9).save(elders)
    with pytest.raises(ValueError):
        bb.verplaats(cfg, [str(elders)], "2025", log)
    assert os.path.exists(a) and os.path.exists(elders)


def test_nieuwe_trip(bib, tmp_path):
    cfg, log = bib
    tp = str(tmp_path / "trips.json"); tripsmod.bewaar(tp, [])
    d = pad(cfg, "2026"); f1, f2 = os.path.join(d, "IMG_20261210_100000.jpg"), os.path.join(d, "IMG_20261212_180000.jpg")
    plaatje(11).save(f1); plaatje(12).save(f2)
    r = bb.nieuwe_trip(cfg, tp, "Tainan", [f1, f2], log)
    assert r == {"map": "2026/2026-12 Tainan", "gedaan": 2}
    t = [x for x in tripsmod.laad(tp) if x["map"] == "2026/2026-12 Tainan"][0]
    assert (t["van"], t["tot"]) == ("2026-12-10", "2026-12-12") and t["tz"] == "Europe/Amsterdam"
    assert os.path.exists(pad(cfg, "2026/2026-12 Tainan/IMG_20261210_100000.jpg"))
