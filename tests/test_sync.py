"""17 dec: vast ritme ophalen -> sorteren -> naar telefoon: logboek, waarschuwingen, alleen verschillen."""
import os
from conftest import telbestand
from kern import synclog
from kern.telefoonstand import bewaar_stand, telefoon_nu
from test_vangnet import TB, bib_foto, proef, uitvoeren


def test_gewijzigd_oude_versie_bekend_wordt_vervangen_zonder_opruimen(omgeving):
    ctx, d = omgeving
    bib_foto(ctx, "2026/a.jpg", b"N" * 12)                                   # nieuwe versie (bv. na Gegevens aanpassen)
    oud = os.path.join(ctx.cfg["quarantaine"], "Voor metadata", "2026", "a.jpg")
    os.makedirs(os.path.dirname(oud)); open(oud, "wb").write(b"O" * 10)      # laptop kent de oude versie
    telbestand(d, TB + "2026/a.jpg", b"O" * 10)
    tb, s = proef(ctx)
    assert [i["uitkomst"] for i in s["items"]] == ["gewijzigd"]
    assert uitvoeren(tb)["fase"] == "klaar"
    tel = os.path.join(d, "telefoon")
    assert open(os.path.join(tel, *TB.split("/"), "2026", "a.jpg"), "rb").read() == b"N" * 12
    assert not os.path.exists(os.path.join(tel, "_Opruimen"))
    assert not [f for r, _, fs in os.walk(tel) for f in fs if f.endswith(".ltcnieuw")]


def test_synclog_na_ophalen_en_naar_telefoon(omgeving):
    ctx, d = omgeving
    assert synclog.laatste(ctx.cfg["werkmap"]) == {"ophalen": None, "naar_telefoon": None}
    telbestand(d, "DCIM/Camera/IMG_1.jpg")
    tb, s = proef(ctx, "ophalen")
    assert uitvoeren(tb, bevestigd=bool(s.get("waarschuwing")))["fase"] == "klaar"
    l = synclog.laatste(ctx.cfg["werkmap"])
    assert l["ophalen"]["aantal"] == 1 and l["ophalen"]["wanneer"] and l["naar_telefoon"] is None
    bib_foto(ctx, "2026/a.jpg")
    tb, s = proef(ctx)
    assert uitvoeren(tb, bevestigd=bool(s.get("waarschuwing")))["fase"] == "klaar"
    assert synclog.laatste(ctx.cfg["werkmap"])["naar_telefoon"]["erop"] == 1


def test_alleen_verschillen_tweede_keer_niets(omgeving):
    ctx, d = omgeving
    telbestand(d, "DCIM/Camera/IMG_1.jpg")
    tb, s = proef(ctx, "ophalen"); uitvoeren(tb, bevestigd=bool(s.get("waarschuwing")))
    _, s = proef(ctx, "ophalen")
    assert s["items"] == []                                                   # niet opnieuw downloaden
    bib_foto(ctx, "2026/a.jpg")
    tb, s = proef(ctx); uitvoeren(tb, bevestigd=bool(s.get("waarschuwing")))
    _, s = proef(ctx)
    assert s["items"] == []                                                   # niet opnieuw naar de telefoon


def test_ophalen_waarschuwt_als_laptop_nog_niet_naar_telefoon_is(omgeving):
    ctx, d = omgeving
    bib_foto(ctx, "2026/a.jpg")                                               # gesorteerd, nog niet naar telefoon
    telbestand(d, "DCIM/Camera/IMG_1.jpg")
    _, s = proef(ctx, "ophalen")
    assert s["waarschuwing"]["bevestig"] and "nog niet op je telefoon" in s["waarschuwing"]["tekst"]


def test_ophalen_zonder_openstaande_laptopwijzigingen_geen_waarschuwing(omgeving):
    ctx, d = omgeving
    telbestand(d, "DCIM/Camera/IMG_1.jpg")
    _, s = proef(ctx, "ophalen")
    assert "waarschuwing" not in s
