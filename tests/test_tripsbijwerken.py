"""Trips bijwerken (16 dec): foto's van datum tot datum in JJJJ/JJJJ-MM Naam, en weer terug."""
import os, subprocess, threading
import pytest
from PIL import Image
import testdata
from kern import trips, tripsbijwerken as tb


def _foto(pad, datum=None, kleur=(200, 30, 30)):
    os.makedirs(os.path.dirname(pad), exist_ok=True)
    Image.new("RGB", (8, 8), kleur).save(pad)
    if datum:
        subprocess.run(["exiftool", "-q", "-overwrite_original", f"-DateTimeOriginal={datum.replace('-', ':')} 12:00:00", pad], check=True)
    return pad


@pytest.fixture
def cfg(tmp_path):
    c = testdata.cfg_voor(str(tmp_path))
    os.makedirs(c["bibliotheek"]); os.makedirs(c["werkmap"])
    return c


def _trip(naam, van, tot):
    return {"naam": naam, "van": van, "tot": tot}


def _uitvoeren(cfg, plan):
    return tb.voer_uit(plan, lambda *a: None, threading.Event(), os.path.join(cfg["werkmap"], "log.tsv"))


NOORWEGEN = _trip("Noorwegen", "2026-11-14", "2026-11-22")


def test_foto_in_periode_gaat_in_trip(cfg):
    bib = cfg["bibliotheek"]
    _foto(f"{bib}/2026/a.jpg", "2026-11-15")
    _foto(f"{bib}/2026/b.jpg", "2026-10-01", (10, 200, 10))
    p = tb.maak_plan(cfg, [NOORWEGEN], [])
    assert [(i["naam"], i["naar_map"], i["uitkomst"]) for i in p["items"]] == [("a.jpg", "2026/2026-11 Noorwegen", "in trip")]
    _uitvoeren(cfg, p)
    assert os.path.exists(f"{bib}/2026/2026-11 Noorwegen/a.jpg") and os.path.exists(f"{bib}/2026/b.jpg")


def test_overlap_kortste_wint(cfg):
    bib = cfg["bibliotheek"]
    _foto(f"{bib}/2026/a.jpg", "2026-11-15")
    _foto(f"{bib}/2026/b.jpg", "2026-10-01", (10, 200, 10))
    p = tb.maak_plan(cfg, [_trip("Singapore verblijf", "2026-08-05", "2027-02-20"), NOORWEGEN], [])
    assert {i["naam"]: i["naar_map"] for i in p["items"]} == {"a.jpg": "2026/2026-11 Noorwegen", "b.jpg": "2026/2026-08 Singapore verblijf"}


def test_jaargrens(cfg):
    bib = cfg["bibliotheek"]
    _foto(f"{bib}/2027/b.jpg", "2027-01-02")
    p = tb.maak_plan(cfg, [_trip("Winter", "2026-12-28", "2027-01-03")], [])
    assert [i["naar_map"] for i in p["items"]] == ["2026/2026-12 Winter"]


def test_tweede_keer_niets(cfg):
    bib = cfg["bibliotheek"]
    _foto(f"{bib}/2026/a.jpg", "2026-11-15")
    _foto(f"{bib}/2026/b.jpg", "2026-11-20", (10, 200, 10))
    trips = [_trip("Singapore verblijf", "2026-08-05", "2027-02-20"), NOORWEGEN]
    _uitvoeren(cfg, tb.maak_plan(cfg, trips, []))
    assert tb.maak_plan(cfg, trips, [])["items"] == []


def test_wat_in_een_map_staat_blijft_daar(cfg):
    """2 jan: ook met een andere datum, ook als die datum in een andere (nieuwe) trip valt, ook in een eigen map."""
    bib = cfg["bibliotheek"]
    _foto(f"{bib}/2026/2026-11 Noorwegen/andere_dag.jpg", "2026-10-01")
    _foto(f"{bib}/2026/2026-11 Noorwegen/dag_van_nieuwe_trip.jpg", "2026-12-02", (10, 200, 10))
    _foto(f"{bib}/2026/2026-11 Zelf gemaakt/d.jpg", "2026-11-16", (10, 10, 200))
    _foto(f"{bib}/2026/Bergen/e.jpg", "2026-11-17", (90, 10, 200))
    _foto(f"{bib}/2026/los.jpg", "2026-12-02", (90, 90, 20))
    p = tb.maak_plan(cfg, [NOORWEGEN, _trip("Zweden", "2026-12-01", "2026-12-03")], [])
    assert [(i["naam"], i["naar_map"]) for i in p["items"]] == [("los.jpg", "2026/2026-12 Zweden")]


def _bewaar(cfg, tmp_path, *rijen):
    return trips.bewaar_lijst(str(tmp_path / "trips.json"), list(rijen), cfg["bibliotheek"])


def _hernoem(trip, nieuw, **extra):
    return {**trip, "naam": nieuw, "was": trips.map_voor(trip["naam"], trip["van"]), **extra}


def _verhuis(cfg, tmp_path, lijst):
    r = _uitvoeren(cfg, tb.maak_plan(cfg, lijst, []))
    trips.verhuisd(str(tmp_path / "trips.json"), cfg["bibliotheek"])
    return r


def _alles(map_):
    return sorted(os.path.relpath(os.path.join(d, f), map_).replace(os.sep, "/") for d, _, fs in os.walk(map_) for f in fs)


def test_trip_weghalen_laat_de_map_staan(cfg, tmp_path):
    bib = cfg["bibliotheek"]
    _foto(f"{bib}/2026/2026-11 Noorwegen/a.jpg", "2026-11-15")
    _bewaar(cfg, tmp_path, NOORWEGEN)
    assert tb.maak_plan(cfg, _bewaar(cfg, tmp_path), [])["items"] == []


def test_hernoemen_neemt_de_hele_map_mee(cfg, tmp_path):
    bib, oud = cfg["bibliotheek"], "2026/2026-11 Noorwegen"
    _foto(f"{bib}/{oud}/a.jpg", "2026-11-15")
    _foto(f"{bib}/{oud}/andere_dag.jpg", "2026-10-01", (10, 200, 10))
    _foto(f"{bib}/{oud}/geen_datum.jpg", None, (10, 10, 200))
    _foto(f"{bib}/{oud}/Van vriend/a.jpg", "2025-01-01", (90, 10, 200))
    for n in ("raw.dng", "oud.avi", "Desktop.ini"):
        open(f"{bib}/{oud}/{n}", "wb").write(b"x")                                                   # ook wat de app niet als foto kent
    alles = _alles(f"{bib}/{oud}"); assert len(alles) == 7
    _bewaar(cfg, tmp_path, NOORWEGEN)
    _bewaar(cfg, tmp_path, _hernoem(NOORWEGEN, "Noorwegen twee"))                                     # twee keer hernoemd vóór het bijwerken
    lofoten = _trip("Lofoten", "2026-10-30", "2026-11-22")
    lijst = _bewaar(cfg, tmp_path, {**lofoten, "was": "2026/2026-11 Noorwegen twee"})
    assert lijst[0]["was"] == oud and len(tb.kandidaten(bib, lijst)) == 7                             # vingerafdruk ziet ze ook
    assert _bewaar(cfg, tmp_path, {**lofoten, "was": lijst[0]["map"]})[0]["was"] == oud               # gewoon opslaan vergeet niets
    r = _verhuis(cfg, tmp_path, lijst)
    assert _alles(f"{bib}/2026/2026-10 Lofoten") == alles and not os.path.exists(f"{bib}/{oud}") and not r["mappen_over"]
    assert "was" not in trips.laad(str(tmp_path / "trips.json"))[0]


def test_oude_mapnaam_telt_na_de_verhuizing_niet_meer(cfg, tmp_path):
    """Verse controle 2 jan: een latere eigen map of trip met de oude naam werd leeggehaald."""
    bib, pad = cfg["bibliotheek"], str(tmp_path / "trips.json")
    _foto(f"{bib}/2026/2026-11 Noorwegen/a.jpg", "2026-11-15")
    _bewaar(cfg, tmp_path, NOORWEGEN)
    _verhuis(cfg, tmp_path, _bewaar(cfg, tmp_path, _hernoem(NOORWEGEN, "Lofoten")))
    _foto(f"{bib}/2026/2026-11 Noorwegen/zelf.jpg", "2026-11-16", (10, 200, 10))                      # zelf weer een map met die naam
    assert tb.maak_plan(cfg, trips.laad(pad), [])["items"] == []
    lofoten = {**_trip("Lofoten", "2026-11-14", "2026-11-22"), "was": "2026/2026-11 Lofoten"}
    opnieuw = _trip("Noorwegen", "2026-11-25", "2026-11-28")
    _bewaar(cfg, tmp_path, lofoten, opnieuw)
    assert tb.maak_plan(cfg, _bewaar(cfg, tmp_path, lofoten), [])["items"] == []                      # trip weer weg: map blijft
    _bewaar(cfg, tmp_path, lofoten, opnieuw)
    _verhuis(cfg, tmp_path, _bewaar(cfg, tmp_path, lofoten, _hernoem(opnieuw, "Bergen")))
    assert _alles(f"{bib}/2026/2026-11 Bergen") == ["zelf.jpg"] and _alles(f"{bib}/2026/2026-11 Lofoten") == ["a.jpg"]


def test_namen_doorschuiven_of_wisselen_mengt_geen_trips(cfg, tmp_path):
    bib, pad = cfg["bibliotheek"], str(tmp_path / "trips.json")
    een, twee = _trip("Japan", "2026-11-01", "2026-11-05"), _trip("Japan 2", "2026-11-10", "2026-11-15")
    _foto(f"{bib}/2026/2026-11 Japan/a.jpg", "2026-11-02")
    _foto(f"{bib}/2026/2026-11 Japan 2/b.jpg", "2026-11-11", (10, 200, 10))
    _bewaar(cfg, tmp_path, een, twee); voor = open(pad).read()
    for rijen in ([_hernoem(een, "Japan 2"), _hernoem(twee, "Japan 3")],                              # doorschuiven
                  [_hernoem(een, "Japan 2"), _hernoem(twee, "Japan")],                                # wisselen
                  [een, _hernoem(twee, "Japan 3"), _trip("JAPAN 2", "2026-11-20", "2026-11-21")]):    # nieuwe trip op een map die nog moet verhuizen
        with pytest.raises(ValueError, match="staan nu nog de foto's van"):
            _bewaar(cfg, tmp_path, *rijen)
        assert open(pad).read() == voor
    _verhuis(cfg, tmp_path, _bewaar(cfg, tmp_path, een, _hernoem(twee, "Japan 3")))                   # zoals de uitleg zegt: één voor één
    _verhuis(cfg, tmp_path, _bewaar(cfg, tmp_path, _hernoem(een, "Japan 2"), {**twee, "naam": "Japan 3", "was": "2026/2026-11 Japan 3"}))
    assert _alles(f"{bib}/2026") == ["2026-11 Japan 2/a.jpg", "2026-11 Japan 3/b.jpg"]


def test_hernoemen_randgevallen(cfg, tmp_path):
    bib = cfg["bibliotheek"]
    _foto(f"{bib}/2026/2026-11 Noorwegen/a.jpg", "2026-11-15")
    _foto(f"{bib}/Albums/b.jpg", "2026-11-15", (10, 200, 10))
    assert "was" not in _bewaar(cfg, tmp_path, {**NOORWEGEN, "was": "Albums"})[0]                     # alleen mappen uit je eigen lijst
    assert "was" not in _bewaar(cfg, tmp_path, _hernoem(NOORWEGEN, "NOORWEGEN"))[0]                   # op Windows dezelfde map
    _bewaar(cfg, tmp_path, NOORWEGEN); _bewaar(cfg, tmp_path, _hernoem(NOORWEGEN, "Lofoten"))
    assert "was" not in _bewaar(cfg, tmp_path, {**NOORWEGEN, "was": "2026/2026-11 Lofoten"})[0]       # bedacht: weer de oude naam
    _bewaar(cfg, tmp_path, _hernoem(NOORWEGEN, "Lofoten"))
    _foto(f"{bib}/2026/2026-11 Lofoten/nieuw.jpg", "2026-11-17", (10, 10, 200))                       # er kwam al iets in de nieuwe map
    with pytest.raises(ValueError, match="Klik eerst op Starten"):
        _bewaar(cfg, tmp_path, {**_trip("Bergen", "2026-11-14", "2026-11-22"), "was": "2026/2026-11 Lofoten"})
    with pytest.raises(ValueError, match="Klik eerst op Starten"):                                    # ook niet terug naar de oude naam: dan blijft nieuw.jpg alleen achter
        _bewaar(cfg, tmp_path, {**NOORWEGEN, "was": "2026/2026-11 Lofoten"})
    lijst = _bewaar(cfg, tmp_path, {**_trip("Lofoten", "2026-11-14", "2026-11-22"), "was": "2026/2026-11 Lofoten"})
    _verhuis(cfg, tmp_path, lijst)
    assert _alles(f"{bib}/2026") == ["2026-11 Lofoten/a.jpg", "2026-11 Lofoten/nieuw.jpg"]


def test_bibliotheek_even_niet_bereikbaar_vergeet_niets(cfg, tmp_path):
    bib, pad = cfg["bibliotheek"], str(tmp_path / "trips.json")
    _foto(f"{bib}/2026/2026-11 Noorwegen/a.jpg", "2026-11-15")
    _bewaar(cfg, tmp_path, NOORWEGEN)
    os.rename(bib, bib + "_weg")
    with pytest.raises(ValueError, match="niet bereikbaar"):
        _bewaar(cfg, tmp_path, _hernoem(NOORWEGEN, "Lofoten"))
    os.rename(bib + "_weg", bib); _bewaar(cfg, tmp_path, _hernoem(NOORWEGEN, "Lofoten")); os.rename(bib, bib + "_weg")
    trips.verhuisd(pad, bib)
    assert trips.laad(pad)[0]["was"] == "2026/2026-11 Noorwegen"


def test_albums_geen_datum_blijven(cfg):
    bib = cfg["bibliotheek"]
    _foto(f"{bib}/Albums/OG/c.jpg", "2026-11-15")
    _foto(f"{bib}/Screenshots & app-afbeeldingen/s.jpg", "2026-11-15", (1, 2, 3))
    _foto(f"{bib}/_Dubbel/q.jpg", "2026-11-15", (4, 5, 6))
    _foto(f"{bib}/2026/x.jpg", None, (10, 10, 200))
    open(f"{bib}/2026/desktop.ini", "w").write("[x]")
    p = tb.maak_plan(cfg, [NOORWEGEN], [])
    assert p["items"] == [] and p["blijft"] == {"geen datum": 1}
    assert [os.path.basename(k) for k in tb.kandidaten(bib)] == ["x.jpg"]


def test_nooit_overschrijven(cfg):
    bib = cfg["bibliotheek"]
    _foto(f"{bib}/2026/a.jpg", "2026-11-15")
    bestaand = _foto(f"{bib}/2026/2026-11 Noorwegen/a.jpg", "2026-11-16", (10, 200, 10))
    voor = open(bestaand, "rb").read()
    _uitvoeren(cfg, tb.maak_plan(cfg, [NOORWEGEN], []))
    namen = sorted(os.listdir(f"{bib}/2026/2026-11 Noorwegen"))
    assert len(namen) == 2 and open(bestaand, "rb").read() == voor


def test_actie_trips(cfg, tmp_path):
    """Actie 'trips' via de vaste stappen: proef -> uitvoeren -> nacontrole leeg; vingerafdruk verandert na Opslaan."""
    import json
    from acties.alle import TripsBijwerken, alle_acties
    from kern.config import STANDAARD
    import app
    assert "trips" in alle_acties()
    c = {**STANDAARD, **cfg, "_pad": str(tmp_path / "config.json")}
    c.pop("trips", None)
    (tmp_path / "trips.json").write_text(json.dumps([{**NOORWEGEN, "map": "2026/2026-11 Noorwegen"}]))
    ctx = app.Ctx(c)
    _foto(f"{cfg['bibliotheek']}/2026/a.jpg", "2026-11-15")
    a = TripsBijwerken()
    v1 = a.vingerafdruk(ctx)
    plan = a.proef(ctx, lambda *x: None)
    assert plan["vingerafdruk"] == v1 and plan["samenvatting"]["in trip"] == 1
    res = a.uitvoeren(ctx, plan, lambda *x: None, threading.Event())
    assert a.nacontrole(ctx, plan, res) == []
    (tmp_path / "trips.json").write_text("[]")
    assert a.vingerafdruk(ctx) != v1


def test_losse_foto_in_verkeerde_jaarmap_blijft_staan(cfg):
    """Eindcontrole 16 dec: Trips bijwerken gooit jaarmappen niet om; zonder trip blijft een losse foto waar hij staat."""
    bib = cfg["bibliotheek"]
    _foto(f"{bib}/2026/a.jpg", "2027-01-02")
    assert tb.maak_plan(cfg, [], [])["items"] == []


def test_sorteren_zet_whatsapp_plat_in_tripmap(tmp_path):
    """Eindcontrole 16 dec: geen submap 'Gedeeld via WhatsApp' meer; Trips bijwerken laat submappen staan."""
    from kern import sorteren
    bib = str(tmp_path)
    t = {"map": "2026/2026-11 Noorwegen", "van": "2026-11-14", "tot": "2026-11-22"}
    from datetime import datetime
    assert sorteren.doelmap(bib, t, "IMG-20261115-WA0001.jpg", datetime(2026, 11, 15)) == os.path.normpath(os.path.join(bib, "2026/2026-11 Noorwegen"))
