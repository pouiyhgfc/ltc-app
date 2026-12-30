"""Taak 5: Bibliotheek — mappen per dag bekijken, verplaatsen, ongedaan maken, nieuwe trip."""
import json, os, pytest
import testdata
from testdata import TRIPS, plaatje, exif
from kern import bibliotheek as bb
from kern import trips as tripsmod

KUCHING = "2026/2026-09 Maleisië (Kuching)"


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
    assert b[KUCHING] == len([f for f in os.listdir(pad(cfg, KUCHING)) if f.endswith(".jpg")]) >= 2 and b["2025"] >= 1 and b["2026/2026-08 Singapore verblijf/2026-10-15 Centrum"] == 0   # 19 dec: lege map zichtbaar (om weg te gooien)


def test_inhoud_per_dag(bib):
    cfg, log = bib
    d = bb.inhoud(cfg, KUCHING, TRIPS)
    assert [x["dag"] for x in d["dagen"]][:2] == ["2026-09-26", "2026-09-27"]
    assert d["dagen"][0]["items"][0]["naam"] == "IMG_20260926_101500.jpg" and d["dagen"][0]["items"][0]["video"] is False


def test_verplaats_en_ongedaan(bib):
    cfg, log = bib
    a, b = pad(cfg, KUCHING + "/IMG_20260926_101500.jpg"), pad(cfg, KUCHING + "/IMG_20260927_210000.jpg")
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


def test_weggooien_naar_quarantaine_en_terug(bib):
    """17 dec: Delete in Bibliotheek -> quarantaine/Weggegooid/<zelfde mappen>; Ctrl+Z (ongedaan) zet terug."""
    cfg, log = bib
    a = pad(cfg, KUCHING + "/IMG_20260926_101500.jpg")
    assert bb.weggooien(cfg, [a], log) == {"gedaan": 1}
    weg = os.path.join(cfg["quarantaine"], "Weggegooid", *KUCHING.split("/"), "IMG_20260926_101500.jpg")
    assert os.path.exists(weg) and not os.path.exists(a)
    assert bb.ongedaan(cfg, log)["teruggezet"] == 1
    assert os.path.exists(a) and not os.path.exists(weg)


def test_weggooien_alleen_uit_bibliotheek(bib, tmp_path):
    cfg, log = bib
    buiten = tmp_path / "x.jpg"; buiten.write_bytes(b"x")
    with pytest.raises(ValueError):
        bb.weggooien(cfg, [str(buiten)], log)
    assert buiten.exists()


def test_weggooien_overschrijft_niet(bib):
    """Twee keer een foto met dezelfde naam weggooien: beide blijven bestaan in de quarantaine."""
    cfg, log = bib
    a = pad(cfg, KUCHING + "/IMG_20260927_210000.jpg")
    inhoud = open(a, "rb").read()
    bb.weggooien(cfg, [a], log)
    open(a, "wb").write(b"andere inhoud")
    bb.weggooien(cfg, [a], log)
    map_ = os.path.join(cfg["quarantaine"], "Weggegooid", *KUCHING.split("/"))
    namen = [n for n in os.listdir(map_) if n.startswith("IMG_20260927_210000")]
    assert len(namen) == 2 and any(open(os.path.join(map_, n), "rb").read() == inhoud for n in namen)
    bb.ongedaan(cfg, log); bb.ongedaan(cfg, log)            # map heel laten voor de volgende tests
    open(a, "wb").write(inhoud)


def _cfg(tmp_path):
    cfg = testdata.cfg_voor(str(tmp_path))
    for k in ("bibliotheek", "import", "twijfel", "quarantaine", "werkmap"):
        os.makedirs(cfg[k], exist_ok=True)
    return cfg, str(tmp_path / "log.tsv")


def _schrijf(p, data):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)


def test_hernoem_map_en_ongedaan(tmp_path):
    cfg, log = _cfg(tmp_path)
    _schrijf(pad(cfg, "2026/Oud/a.jpg"), b"foto-a")
    _schrijf(pad(cfg, "2026/Oud/sub/b.jpg"), b"foto-b")
    _schrijf(pad(cfg, "2026/GewoneMap/c.jpg"), b"foto-c")
    trips = [{"naam": "Oud", "van": "2026-09-01", "tot": "2026-09-05", "map": "2026/Oud"}]

    r1 = bb.hernoem_map(cfg, "2026/Oud", "Nieuw", log, trips=trips)
    assert r1 == {"van": "2026/Oud", "naar": "2026/Nieuw", "gedaan": 2, "tripmap": True}
    assert not os.path.exists(pad(cfg, "2026/Oud"))
    assert open(pad(cfg, "2026/Nieuw/a.jpg"), "rb").read() == b"foto-a"
    assert open(pad(cfg, "2026/Nieuw/sub/b.jpg"), "rb").read() == b"foto-b"

    r2 = bb.hernoem_map(cfg, "2026/GewoneMap", "AndereMap", log, trips=trips)
    assert r2["tripmap"] is False
    assert os.path.exists(pad(cfg, "2026/AndereMap/c.jpg"))

    assert bb.ongedaan(cfg, log) == {"teruggezet": 1, "overgeslagen": 0}
    assert os.path.exists(pad(cfg, "2026/GewoneMap/c.jpg"))
    assert not os.path.exists(pad(cfg, "2026/AndereMap"))

    assert bb.ongedaan(cfg, log) == {"teruggezet": 2, "overgeslagen": 0}
    assert open(pad(cfg, "2026/Oud/a.jpg"), "rb").read() == b"foto-a"
    assert open(pad(cfg, "2026/Oud/sub/b.jpg"), "rb").read() == b"foto-b"
    assert not os.path.exists(pad(cfg, "2026/Nieuw"))


def test_voeg_samen_met_dubbele_naam_en_ongedaan(tmp_path):
    cfg, log = _cfg(tmp_path)
    _schrijf(pad(cfg, "2026/A/IMG_1.jpg"), b"inhoud-A")
    _schrijf(pad(cfg, "2026/A/alleen_A.jpg"), b"extra-A")
    _schrijf(pad(cfg, "2026/A/sub/x.jpg"), b"sub-A")
    _schrijf(pad(cfg, "2026/B/IMG_1.jpg"), b"inhoud-B")

    r = bb.voeg_samen(cfg, "2026/A", "2026/B", log)
    assert r == {"van": "2026/A", "naar": "2026/B", "gedaan": 3, "tripmap": False}
    assert not os.path.exists(pad(cfg, "2026/A"))
    assert open(pad(cfg, "2026/B/IMG_1.jpg"), "rb").read() == b"inhoud-B"
    dubbelen = [n for n in os.listdir(pad(cfg, "2026/B")) if n.startswith("IMG_1") and n.endswith(".jpg")]
    assert len(dubbelen) == 2
    assert {open(pad(cfg, f"2026/B/{n}"), "rb").read() for n in dubbelen} == {b"inhoud-A", b"inhoud-B"}
    assert open(pad(cfg, "2026/B/alleen_A.jpg"), "rb").read() == b"extra-A"
    assert open(pad(cfg, "2026/B/sub/x.jpg"), "rb").read() == b"sub-A"

    assert bb.ongedaan(cfg, log) == {"teruggezet": 3, "overgeslagen": 0}
    assert open(pad(cfg, "2026/A/IMG_1.jpg"), "rb").read() == b"inhoud-A"
    assert open(pad(cfg, "2026/A/alleen_A.jpg"), "rb").read() == b"extra-A"
    assert open(pad(cfg, "2026/A/sub/x.jpg"), "rb").read() == b"sub-A"
    assert open(pad(cfg, "2026/B/IMG_1.jpg"), "rb").read() == b"inhoud-B"
    assert len([n for n in os.listdir(pad(cfg, "2026/B")) if n.startswith("IMG_1")]) == 1
    assert not os.path.exists(pad(cfg, "2026/B/sub"))


def test_hernoem_en_samenvoegen_geweigerd(tmp_path):
    cfg, log = _cfg(tmp_path)
    _schrijf(pad(cfg, "Albums/Vakantie/a.jpg"), b"1")
    _schrijf(pad(cfg, "Screenshots & app-afbeeldingen/LINE/b.png"), b"2")
    _schrijf(pad(cfg, "2026/Map1/c.jpg"), b"3")
    _schrijf(pad(cfg, "2026/Map1/Sub/d.jpg"), b"4")
    _schrijf(pad(cfg, "2026/Map2/e.jpg"), b"5")
    _schrijf(pad(cfg, "LosseMap/f.jpg"), b"6")

    for fout in ("../buiten", "/etc", "C:/x"):
        with pytest.raises(ValueError):
            bb.hernoem_map(cfg, fout, "Nieuw", log)
        with pytest.raises(ValueError):
            bb.voeg_samen(cfg, fout, "2026/Map2", log)
        with pytest.raises(ValueError):
            bb.voeg_samen(cfg, "2026/Map1", fout, log)

    for prot in ("Albums", "Albums/Vakantie", "Screenshots & app-afbeeldingen", "Screenshots & app-afbeeldingen/LINE"):
        with pytest.raises(ValueError):
            bb.hernoem_map(cfg, prot, "Iets", log)
        with pytest.raises(ValueError):
            bb.voeg_samen(cfg, prot, "2026/Map2", log)
        with pytest.raises(ValueError):
            bb.voeg_samen(cfg, "2026/Map1", prot, log)

    for prot_doel in ("Albums", "albums", "Screenshots & app-afbeeldingen"):
        with pytest.raises(ValueError):
            bb.hernoem_map(cfg, "LosseMap", prot_doel, log)

    for slechte_naam in ("", "   ", ".", "..", "a/b", "a\\b", "a:b", "map.", "map "):
        with pytest.raises(ValueError):
            bb.hernoem_map(cfg, "2026/Map1", slechte_naam, log)

    with pytest.raises(ValueError):
        bb.hernoem_map(cfg, "2026/Map1", "Map2", log)
    with pytest.raises(ValueError):
        bb.voeg_samen(cfg, "2026/Map1", "2026/Map1", log)
    with pytest.raises(ValueError):
        bb.voeg_samen(cfg, "2026/Map1", "2026/Map1/Sub", log)

    assert os.path.exists(pad(cfg, "Albums/Vakantie/a.jpg"))
    assert os.path.exists(pad(cfg, "2026/Map1/Sub/d.jpg"))



def test_map_weggooien_en_ongedaan(tmp_path):
    """19 dec: map weggooien -> alles naar <quarantaine>/Weggegooid/<map>, map weg; Ctrl+Z zet alles terug."""
    cfg, log = _cfg(tmp_path)
    _schrijf(pad(cfg, "2026/Oud/a.jpg"), b"foto-a")
    _schrijf(pad(cfg, "2026/Oud/sub/b.mp4"), b"video-b")
    _schrijf(pad(cfg, "2026/Oud/desktop.ini"), b"x")
    _schrijf(pad(cfg, "2026/Blijft/c.jpg"), b"foto-c")
    r = bb.map_weggooien(cfg, "2026/Oud", log, trips=[{"map": "2026/Oud"}])
    assert r == {"map": "2026/Oud", "gedaan": 3, "tripmap": True}
    assert not os.path.exists(pad(cfg, "2026/Oud")) and os.path.exists(pad(cfg, "2026/Blijft/c.jpg"))
    q = os.path.join(cfg["quarantaine"], bb.WEGGEGOOID, "2026", "Oud")
    assert open(os.path.join(q, "sub", "b.mp4"), "rb").read() == b"video-b"
    assert bb.ongedaan(cfg, log)["teruggezet"] == 3
    assert open(pad(cfg, "2026/Oud/sub/b.mp4"), "rb").read() == b"video-b"


def test_lege_map_weggooien_en_geweigerd(tmp_path):
    cfg, log = _cfg(tmp_path)
    os.makedirs(pad(cfg, "2026/Leeg/ook leeg"))
    _schrijf(pad(cfg, "Albums/Vakantie/a.jpg"), b"1")
    assert bb.map_weggooien(cfg, "2026/Leeg", log)["gedaan"] == 0
    assert not os.path.exists(pad(cfg, "2026/Leeg")) and os.path.isdir(pad(cfg, "2026"))
    for fout in ("", ".", "../buiten", "Albums/Vakantie", "2026/BestaatNiet"):
        with pytest.raises(ValueError):
            bb.map_weggooien(cfg, fout, log)


def test_binnen_een_dag_op_tijd(tmp_path):
    """23 dec: camera, video en Snapchat door elkaar op tijdstip; WhatsApp (alleen een dag bekend) achteraan."""
    from datetime import datetime
    from PIL import Image
    from zoneinfo import ZoneInfo
    cfg, _ = _cfg(tmp_path)
    d = os.path.join(cfg["bibliotheek"], "2026"); os.makedirs(d)
    for i, n in enumerate(["IMG_20260914_180000.jpg", "VID_20260914_090000.mp4", "IMG-20260914-WA0001.jpg", "Snapchat-123.jpg",
                           "IMG_20260914_080000.jpg", "Screenshot_2026-09-14-12-30-00.png"]):
        Image.new("RGB", (20, 20), (i, 0, 0)).save(os.path.join(d, n), format="PNG" if n.endswith("png") else "JPEG")
    t = datetime(2026, 9, 14, 15, 0, tzinfo=ZoneInfo("Europe/Amsterdam")).timestamp()
    os.utime(os.path.join(d, "Snapchat-123.jpg"), (t, t))
    dagen = bb.inhoud(cfg, "2026", [])["dagen"]
    assert [x["dag"] for x in dagen] == ["2026-09-14"]
    assert [x["naam"] for x in dagen[0]["items"]] == ["IMG_20260914_080000.jpg", "VID_20260914_090000.mp4", "Screenshot_2026-09-14-12-30-00.png",
                                                     "Snapchat-123.jpg", "IMG_20260914_180000.jpg", "IMG-20260914-WA0001.jpg"]
    assert all("_klok" not in x for x in dagen[0]["items"])


def test_nieuwe_map_uit_ltc_fotos(tmp_path):
    """30 dec: alleen een naam in een jaarmap; een map die er al is (andere hoofdletters) wordt gewoon gebruikt."""
    cfg, log = _cfg(tmp_path)
    a = pad(cfg, "2026/a.jpg"); _schrijf(a, b"1"); os.makedirs(pad(cfg, "2026/Strand"))
    assert bb.nieuwe_map(cfg, "2026", " Bergen ") == "2026/Bergen" and not os.path.exists(pad(cfg, "2026/Bergen"))
    assert bb.nieuwe_map(cfg, "2026", "strand") == "2026/Strand"
    assert bb.nieuwe_map(cfg, "2024", "Bergen") == "2024/Bergen"
    for ouder, naam in (("2026", "a/b"), ("2026", ".."), ("2026", ""), ("2026", "x."), ("2026", None), ("Albums", "x"), ("..", "x"), (None, "x")):
        with pytest.raises(ValueError):
            bb.nieuwe_map(cfg, ouder, naam)
    assert bb.verplaats(cfg, [a], "2026/Bergen", log)["gedaan"] == 1 and os.path.exists(pad(cfg, "2026/Bergen/a.jpg"))
    assert bb.ongedaan(cfg, log)["teruggezet"] == 1 and os.path.exists(a) and not os.path.exists(pad(cfg, "2026/Bergen"))
