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


def _bewaar(tmp_path, *rijen):
    return trips.bewaar_lijst(str(tmp_path / "trips.json"), list(rijen))


def test_trip_weghalen_laat_de_map_staan(cfg, tmp_path):
    bib = cfg["bibliotheek"]
    _foto(f"{bib}/2026/2026-11 Noorwegen/a.jpg", "2026-11-15")
    _bewaar(tmp_path, NOORWEGEN)
    assert tb.maak_plan(cfg, _bewaar(tmp_path), [])["items"] == []


def test_hernoemen_neemt_de_hele_map_mee(cfg, tmp_path):
    bib, oud = cfg["bibliotheek"], "2026/2026-11 Noorwegen"
    _foto(f"{bib}/{oud}/a.jpg", "2026-11-15")
    _foto(f"{bib}/{oud}/andere_dag.jpg", "2026-10-01", (10, 200, 10))
    _foto(f"{bib}/{oud}/geen_datum.jpg", None, (10, 10, 200))
    _foto(f"{bib}/{oud}/Van vriend/a.jpg", "2025-01-01", (90, 10, 200))
    _bewaar(tmp_path, NOORWEGEN)
    _bewaar(tmp_path, {**_trip("Noorwegen twee", "2026-11-14", "2026-11-22"), "was": oud})          # twee keer hernoemd vóór het bijwerken
    lijst = _bewaar(tmp_path, {**_trip("Lofoten", "2026-10-30", "2026-11-22"), "was": "2026/2026-11 Noorwegen twee"})
    assert lijst[0]["was"] == ["2026/2026-11 Noorwegen twee", oud]
    assert len(tb.kandidaten(bib, lijst)) == 4                                                       # vingerafdruk ziet ze ook
    r = _uitvoeren(cfg, tb.maak_plan(cfg, lijst, []))
    nieuw = f"{bib}/2026/2026-10 Lofoten"
    assert sorted(os.listdir(nieuw)) == ["Van vriend", "a.jpg", "andere_dag.jpg", "geen_datum.jpg"] and os.listdir(f"{nieuw}/Van vriend") == ["a.jpg"]
    assert not os.path.exists(f"{bib}/{oud}") and not r["mappen_over"]
    assert tb.maak_plan(cfg, lijst, [])["items"] == []
    assert "was" in _bewaar(tmp_path, {**_trip("Lofoten", "2026-10-30", "2026-11-22"), "was": lijst[0]["map"]})[0]     # gewoon opslaan vergeet niets


def test_was_alleen_uit_eigen_lijst_en_naam_opnieuw_gebruikt(cfg, tmp_path):
    bib = cfg["bibliotheek"]
    _foto(f"{bib}/2026/2026-11 Noorwegen/a.jpg", "2026-11-15")
    _foto(f"{bib}/Albums/b.jpg", "2026-11-15", (10, 200, 10))
    assert "was" not in _bewaar(tmp_path, {**NOORWEGEN, "was": "Albums"})[0]                         # onbekende map telt niet
    lijst = _bewaar(tmp_path, {**_trip("Zweden", "2026-11-23", "2026-11-25"), "was": "2026/2026-11 Noorwegen"}, NOORWEGEN)
    assert tb.maak_plan(cfg, lijst, [])["items"] == []                                               # de oude naam is nu van een andere trip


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
