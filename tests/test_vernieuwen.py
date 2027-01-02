"""Taak 2: Vernieuwen — wijzigingen in de bibliotheek-kopie op de telefoon naar de laptop."""
import os, threading, pytest
from conftest import telbestand, zet_staat
from kern.telefoonstand import bewaar_stand, lees_stand, telefoon_nu
from kern.telefoon import TelefoonFout
from acties.alle import Bijwerken
from acties.vernieuwen import Vernieuwen

TB = "Pictures/Fotobibliotheek/"


def opzet(omgeving, laptop, telefoon, stand=True):
    """laptop/telefoon: {rel: inhoud(bytes)}; stand=True: momentopname = telefoon zoals nu (vóór wijzigingen)."""
    ctx, d = omgeving
    bib = ctx.cfg["bibliotheek"]
    for rel, b in laptop.items():
        p = os.path.join(bib, *rel.split("/")); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(b)
    for rel, b in telefoon.items():
        telbestand(d, TB + rel, b, mtime=1700000000)
    if stand:
        bewaar_stand(ctx.cfg["werkmap"], "ABC123", telefoon_nu(ctx))
    return ctx, d, bib


def telzet(d, rel, b):
    telbestand(d, TB + rel, b, mtime=1700000100)


def telweg(d, rel):
    os.remove(os.path.join(d, "telefoon", *(TB + rel).split("/")))


def doe(ctx):
    a = Vernieuwen()
    plan = a.proef(ctx, lambda *x: None)
    a.uitvoeren(ctx, plan, lambda *x: None, threading.Event())
    return plan


def test_vernieuwen_neemt_wijzigingen_over(omgeving):
    alles = {"2026/a.jpg": b"a" * 10, "2026/b.jpg": b"b" * 20, "2026/c.jpg": b"c" * 30}
    ctx, d, bib = opzet(omgeving, alles, alles)
    telweg(d, "2026/b.jpg"); telzet(d, "2026/Trip/b.jpg", b"b" * 20)      # verplaatst op telefoon
    telweg(d, "2026/c.jpg")                                                # weggegooid
    telzet(d, "2026/d.jpg", b"d" * 40)                                     # nieuw
    plan = Vernieuwen().proef(ctx, lambda *x: None)
    assert plan["samenvatting"] == {"nieuw": 1, "verplaatst": 1, "weggegooid": 1, "nakijken": 0, "botsing": 0, "bewerkt": 0, "elders op telefoon": 0}
    doe(ctx)
    assert os.path.exists(os.path.join(bib, "2026", "Trip", "b.jpg")) and not os.path.exists(os.path.join(bib, "2026", "b.jpg"))
    assert os.path.exists(os.path.join(ctx.cfg["quarantaine"], "Verwijderd op telefoon", "2026", "c.jpg"))
    assert open(os.path.join(bib, "2026", "d.jpg"), "rb").read() == b"d" * 40
    assert lees_stand(ctx.cfg["werkmap"], "ABC123") == telefoon_nu(ctx)


def test_eerste_keer_alleen_ophalen(omgeving):
    ctx, d, bib = opzet(omgeving, {"2026/a.jpg": b"a"}, {"2026/a.jpg": b"a", "2026/e.jpg": b"e"}, stand=False)
    plan = Vernieuwen().proef(ctx, lambda *x: None)
    assert [i["naam"] for i in plan["items"]] == ["e.jpg"] and "Eerste keer" in plan["melding"]
    doe(ctx)
    assert os.path.exists(os.path.join(bib, "2026", "e.jpg")) and lees_stand(ctx.cfg["werkmap"], "ABC123") is not None


def test_botsing_laptop_houdt_versie(omgeving):
    ctx, d, bib = opzet(omgeving, {"2026/b.jpg": b"b" * 20}, {"2026/b.jpg": b"b" * 20})
    os.makedirs(os.path.join(bib, "2026", "Laptop")); os.replace(os.path.join(bib, "2026", "b.jpg"), os.path.join(bib, "2026", "Laptop", "b.jpg"))
    telweg(d, "2026/b.jpg"); telzet(d, "2026/Tel/b.jpg", b"b" * 20)
    plan = doe(ctx)
    assert plan["samenvatting"]["botsing"] == 1
    assert os.path.exists(os.path.join(bib, "2026", "Laptop", "b.jpg")) and not os.path.exists(os.path.join(bib, "2026", "Tel"))


def test_twijfel_wordt_niet_uitgevoerd(omgeving):
    alles = {"x/a.jpg": b"a" * 5, "y/a.jpg": b"a" * 5}
    ctx, d, bib = opzet(omgeving, alles, alles)
    for r in alles: telweg(d, r)
    telzet(d, "z/a.jpg", b"a" * 5); telzet(d, "w/a.jpg", b"a" * 5)
    plan = doe(ctx)
    assert plan["samenvatting"]["nakijken"] == 4 and os.path.exists(os.path.join(bib, "x", "a.jpg"))


def test_map_hernoemd_lege_map_weg(omgeving):          # Review Focus 2
    alles = {"2026/Oud/x.jpg": b"x" * 3, "2026/Oud/y.jpg": b"y" * 4}
    ctx, d, bib = opzet(omgeving, alles, alles)
    for r, b in alles.items():
        telweg(d, r); telzet(d, r.replace("Oud", "Nieuw"), b)
    doe(ctx)
    assert not os.path.exists(os.path.join(bib, "2026", "Oud")) and os.path.exists(os.path.join(bib, "2026", "Nieuw", "x.jpg"))


def test_niet_latijnse_namen(omgeving):                 # Review Focus 3
    n = "صورة 照片.jpg"
    ctx, d, bib = opzet(omgeving, {f"2026/{n}": b"q" * 7}, {f"2026/{n}": b"q" * 7})
    telweg(d, f"2026/{n}"); telzet(d, f"2026/Reis/{n}", b"q" * 7); telzet(d, "2026/新 nieuw.jpg", b"n" * 3)
    doe(ctx)
    assert os.path.exists(os.path.join(bib, "2026", "Reis", n)) and os.path.exists(os.path.join(bib, "2026", "新 nieuw.jpg"))


def test_nooit_overschrijven(omgeving):                 # Review Focus 4 (+ eindreview: botsing, geen dubbel)
    ctx, d, bib = opzet(omgeving, {"2026/d.jpg": b"laptop"}, {})
    telzet(d, "2026/d.jpg", b"telefoon!")
    plan = doe(ctx)
    assert plan["samenvatting"]["botsing"] == 1
    assert open(os.path.join(bib, "2026", "d.jpg"), "rb").read() == b"laptop"
    assert not os.path.exists(os.path.join(bib, "2026", "d (2).jpg"))


def test_telefoon_eruit_geen_nieuwe_stand(omgeving):    # Review Focus 1
    ctx, d, bib = opzet(omgeving, {}, {"2026/a.jpg": b"a"})
    oud = lees_stand(ctx.cfg["werkmap"], "ABC123")
    telzet(d, "2026/n1.jpg", b"1"); telzet(d, "2026/n2.jpg", b"2")
    a = Vernieuwen(); plan = a.proef(ctx, lambda *x: None)
    zet_staat(d, "device", breek_na=1)
    with pytest.raises(TelefoonFout):
        a.uitvoeren(ctx, plan, lambda *x: None, threading.Event())
    assert lees_stand(ctx.cfg["werkmap"], "ABC123") == oud
    zet_staat(d, "device", breek_na=None)
    assert Vernieuwen().proef(ctx, lambda *x: None)["samenvatting"]["nieuw"] >= 1


# --- 11 dec: bewerkt op telefoon wint (A1) en telefoon leidend bij de eerste keer (A2) ---

def test_bewerkt_op_telefoon_wint(omgeving):
    ctx, d, bib = opzet(omgeving, {"2026/a.jpg": b"a" * 10}, {"2026/a.jpg": b"a" * 10})
    telzet(d, "2026/a.jpg", b"A" * 12)                                   # alleen op de telefoon bewerkt
    plan = doe(ctx)
    assert plan["samenvatting"]["bewerkt"] == 1 and plan["samenvatting"]["botsing"] == 0
    assert open(os.path.join(bib, "2026", "a.jpg"), "rb").read() == b"A" * 12
    assert open(os.path.join(ctx.cfg["quarantaine"], "Vervangen door telefoon", "2026", "a.jpg"), "rb").read() == b"a" * 10


def test_bewerkt_op_beide_blijft_botsing(omgeving):
    ctx, d, bib = opzet(omgeving, {"2026/a.jpg": b"a" * 10}, {"2026/a.jpg": b"a" * 10})
    open(os.path.join(bib, "2026", "a.jpg"), "wb").write(b"L" * 11)      # ook op de laptop veranderd
    telzet(d, "2026/a.jpg", b"A" * 12)
    plan = doe(ctx)
    assert plan["samenvatting"]["botsing"] == 1 and plan["samenvatting"]["bewerkt"] == 0
    assert open(os.path.join(bib, "2026", "a.jpg"), "rb").read() == b"L" * 11


def test_eerste_keer_telefoon_leidend_verplaatst(omgeving):
    ctx, d, bib = opzet(omgeving, {"2026/x.jpg": b"x" * 10, "2026/oud.jpg": b"o" * 5},
                        {"2026/Trip/x.jpg": b"x" * 10}, stand=False)
    plan = Vernieuwen().proef(ctx, lambda *x: None)
    assert [(i["uitkomst"], i.get("van")) for i in plan["items"] if i["uitkomst"] == "verplaatsen"] == [("verplaatsen", "2026/x.jpg")]
    assert plan["samenvatting"]["weggegooid"] == 1 and "leidend" in plan["melding"]
    doe(ctx)
    assert os.path.exists(os.path.join(bib, "2026", "Trip", "x.jpg")) and not os.path.exists(os.path.join(bib, "2026", "x.jpg"))
    # 11 dec, bewuste keuze: wat niet (meer) op de telefoon staat gaat naar de quarantaine (niets gewist)
    assert not os.path.exists(os.path.join(bib, "2026", "oud.jpg"))
    assert os.path.exists(os.path.join(ctx.cfg["quarantaine"], "Verwijderd op telefoon", "2026", "oud.jpg"))


def test_eerste_keer_twijfel_bij_meerdere_kopieen(omgeving):
    ctx, d, bib = opzet(omgeving, {"2026/A/x.jpg": b"x" * 10, "2026/B/x.jpg": b"x" * 10},
                        {"2026/Trip/x.jpg": b"x" * 10}, stand=False)
    plan = doe(ctx)
    assert plan["samenvatting"]["nakijken"] == 1 and plan["samenvatting"]["verplaatst"] == 0
    assert os.path.exists(os.path.join(bib, "2026", "A", "x.jpg")) and os.path.exists(os.path.join(bib, "2026", "B", "x.jpg"))


def test_eerste_keer_lege_telefoonkopie_verandert_niets(omgeving):
    """Telefoon zonder bibliotheek-kopie (nieuwe telefoon of map onleesbaar): nooit de hele bibliotheek naar quarantaine."""
    ctx, d, bib = opzet(omgeving, {"2026/a.jpg": b"a" * 10, "2026/b.jpg": b"b" * 10}, {}, stand=False)
    plan = doe(ctx)
    assert plan["items"] == [] and "nog geen kopie" in plan["melding"]
    assert os.path.exists(os.path.join(bib, "2026", "a.jpg")) and os.path.exists(os.path.join(bib, "2026", "b.jpg"))


# --- 11 dec: foto die elders op de telefoon staat (Galerij-album) nooit naar quarantaine, nooit dubbel exporteren ---
ALBUM = "Pictures/Gallery/owner/vogel/"


def met_albums(ctx):
    ctx.cfg["telefoon_mappen"] = ["DCIM/Camera", "Pictures"]
    return ctx


def test_eerste_keer_foto_in_album_blijft_staan(omgeving):
    ctx, d, bib = opzet(omgeving, {"2026/a.jpg": b"a" * 10, "2026/b.jpg": b"b" * 10}, {"2026/b.jpg": b"b" * 10}, stand=False)
    telbestand(d, ALBUM + "a.jpg", b"a" * 10)
    plan = doe(met_albums(ctx))
    assert plan["samenvatting"]["weggegooid"] == 0 and plan["samenvatting"]["elders op telefoon"] == 1
    assert os.path.exists(os.path.join(bib, "2026", "a.jpg"))


def test_later_naar_album_verplaatst_niet_naar_quarantaine(omgeving):
    alles = {"2026/a.jpg": b"a" * 10, "2026/b.jpg": b"b" * 10}
    ctx, d, bib = opzet(omgeving, alles, alles)
    telweg(d, "2026/a.jpg"); telbestand(d, ALBUM + "a.jpg", b"a" * 10)
    plan = doe(met_albums(ctx))
    assert plan["samenvatting"]["weggegooid"] == 0 and plan["samenvatting"]["elders op telefoon"] == 1
    assert os.path.exists(os.path.join(bib, "2026", "a.jpg"))


def test_export_zet_foto_uit_album_niet_dubbel_terug(omgeving):
    from acties.alle import Bijwerken
    alles = {"2026/a.jpg": b"a" * 10, "2026/b.jpg": b"b" * 10}
    ctx, d, bib = opzet(omgeving, alles, {"2026/b.jpg": b"b" * 10})
    telbestand(d, ALBUM + "a.jpg", b"a" * 10)
    plan = Bijwerken().proef(met_albums(ctx), lambda *x: None)
    assert [i["naam"] for i in plan["items"] if i["uitkomst"] in ("nieuw", "gewijzigd")] == []


@pytest.mark.parametrize("bundel", [1, 80])
def test_kabel_eruit_tijdens_export_en_morgen_verder(omgeving, monkeypatch, bundel):
    """23 dec: midden in een bestand afgebroken, daarna foto's op de laptop aangepast, dan verder: nergens een halve foto,
    niets kwijt, en alleen de rest gaat nog over."""
    import pytest, threading
    from conftest import zet_staat
    from acties.alle import Bijwerken
    from kern import telefoon as t
    foto = {f"2026/{n}.jpg": n.encode() * 1000 for n in "abcde"}
    ctx, d, bib = opzet(omgeving, foto, {})
    telbestand(d, "DCIM/Camera/nieuw.jpg", b"n" * 77)               # nieuwe foto, nog niet opgehaald
    monkeypatch.setattr(t.Telefoon, "_wacht_op_toestel", lambda self, w: False)
    monkeypatch.setattr(t, "BUNDEL_N", bundel)
    a = Bijwerken()
    plan = a.proef(ctx, lambda *x: None)
    zet_staat(d, "device", breek_push_na=2)
    with pytest.raises(t.TelefoonFout):
        a.uitvoeren(ctx, plan, lambda *x: None, threading.Event())
    tel = os.path.join(d, "telefoon", "Pictures", "Fotobibliotheek", "2026")
    al = ["a.jpg", "b.jpg"] if bundel == 1 else []                      # c is half; een hele bundel krijgt pas namen als de kabel er nog in zit
    assert sorted(os.listdir(tel) if os.path.isdir(tel) else []) == al
    # morgen: op de laptop verplaatst, aangepast en weggehaald
    os.makedirs(os.path.join(bib, "2026", "2026-12 Trip"))
    os.replace(os.path.join(bib, "2026", "a.jpg"), os.path.join(bib, "2026", "2026-12 Trip", "a.jpg"))
    open(os.path.join(bib, "2026", "d.jpg"), "wb").write(b"D" * 1234)
    os.remove(os.path.join(bib, "2026", "e.jpg"))
    zet_staat(d, "device", breek_push_na=None)
    a = Bijwerken()
    plan = a.proef(ctx, lambda *x: None)
    s = plan["samenvatting"]
    assert (s["verplaatsen"], s["erop zetten"], s["verwijderen"], s["alleen op telefoon"]) == ((1, 2, 0, 0) if al else (0, 4, 0, 0))
    res = a.uitvoeren(ctx, plan, lambda *x: None, threading.Event())
    assert a.nacontrole(ctx, plan, res) == []
    alles = {os.path.relpath(os.path.join(r, f), tel).replace(os.sep, "/"): os.path.getsize(os.path.join(r, f)) for r, _, ff in os.walk(tel) for f in ff}
    assert alles == {"2026-12 Trip/a.jpg": 1000, "b.jpg": 1000, "c.jpg": 1000, "d.jpg": 1234}      # restje is weg
    assert os.path.exists(os.path.join(d, "telefoon", "DCIM", "Camera", "nieuw.jpg"))


# --- Vernieuwen: foto die al op de laptop staat verplaatsen i.p.v. dubbel ophalen ---

BEELD = bytes(i % 251 for i in range(12_000))
ANDERS = bytes((i * 7 + 13) % 251 for i in range(12_000))


def _vind(bib, naam):
    return sorted(os.path.relpath(os.path.join(r, f), bib).replace(os.sep, "/")
                  for r, _, ff in os.walk(bib) for f in ff if f == naam)


def test_nieuw_al_op_laptop_verplaatst(omgeving):
    ctx, d, bib = opzet(omgeving, {"2026/cam.jpg": BEELD}, {})
    telzet(d, "2026/Barbecue/cam.jpg", BEELD)
    plan = doe(ctx)
    assert plan["samenvatting"]["verplaatst"] == 1 and plan["samenvatting"]["nieuw"] == 0
    assert [(i["uitkomst"], i.get("van")) for i in plan["items"]] == [("verplaatsen", "2026/cam.jpg")]
    assert _vind(bib, "cam.jpg") == ["2026/Barbecue/cam.jpg"]
    assert Vernieuwen().proef(ctx, lambda *x: None)["items"] == []


def test_nieuw_al_op_laptop_oude_plek_nog_op_telefoon(omgeving):
    """Staat de foto op de telefoon ook nog op de oude plek, dan is het een kopie: de laptop krijgt er ook twee."""
    ctx, d, bib = opzet(omgeving, {"2026/cam.jpg": BEELD}, {"2026/cam.jpg": BEELD})
    telzet(d, "2026/Barbecue/cam.jpg", BEELD)
    assert [(i["uitkomst"], i["rel"]) for i in doe(ctx)["items"]] == [("ophalen", "2026/Barbecue/cam.jpg")]
    assert _vind(bib, "cam.jpg") == ["2026/Barbecue/cam.jpg", "2026/cam.jpg"]
    assert Vernieuwen().proef(ctx, lambda *x: None)["items"] == []


def test_nieuw_al_op_laptop_met_extra_gegevens_vooraan(omgeving):
    lap_bytes = b"EXIF_DATUM_PLEK_EXTRA" + BEELD
    ctx, d, bib = opzet(omgeving, {"2026/cam.jpg": lap_bytes}, {})
    telzet(d, "2026/Barbecue/cam.jpg", BEELD)
    plan = doe(ctx)
    assert plan["samenvatting"]["verplaatst"] == 1 and plan["samenvatting"]["nieuw"] == 0
    assert [(i["uitkomst"], i.get("van")) for i in plan["items"]] == [("verplaatsen", "2026/cam.jpg")]
    assert _vind(bib, "cam.jpg") == ["2026/Barbecue/cam.jpg"]
    assert open(os.path.join(bib, "2026", "Barbecue", "cam.jpg"), "rb").read() == lap_bytes
    assert Vernieuwen().proef(ctx, lambda *x: None)["items"] == []


def test_nieuw_zelfde_naam_andere_inhoud_ophalen(omgeving):
    ctx, d, bib = opzet(omgeving, {"2026/cam.jpg": BEELD}, {})
    telzet(d, "2026/Barbecue/cam.jpg", ANDERS)
    plan = doe(ctx)
    assert plan["samenvatting"]["nieuw"] == 1 and plan["samenvatting"]["verplaatst"] == 0
    assert _vind(bib, "cam.jpg") == ["2026/Barbecue/cam.jpg", "2026/cam.jpg"]
    assert open(os.path.join(bib, "2026", "cam.jpg"), "rb").read() == BEELD
    assert open(os.path.join(bib, "2026", "Barbecue", "cam.jpg"), "rb").read() == ANDERS


def test_nieuw_twee_gelijke_laptopbestanden_nakijken(omgeving):
    ctx, d, bib = opzet(omgeving, {"2026/A/cam.jpg": BEELD, "2026/B/cam.jpg": BEELD}, {})
    telzet(d, "2026/Barbecue/cam.jpg", BEELD)
    plan = doe(ctx)
    assert plan["samenvatting"]["nakijken"] == 1
    assert plan["samenvatting"]["verplaatst"] == 0 and plan["samenvatting"]["nieuw"] == 0
    assert _vind(bib, "cam.jpg") == ["2026/A/cam.jpg", "2026/B/cam.jpg"]
    assert Vernieuwen().proef(ctx, lambda *x: None)["samenvatting"]["nakijken"] == 1


def test_nieuw_een_laptopbestand_hooguit_een_keer_gebruikt(omgeving):
    ctx, d, bib = opzet(omgeving, {"2026/cam.jpg": BEELD}, {})
    telzet(d, "2026/Barbecue/cam.jpg", BEELD)
    telzet(d, "2026/Picknick/cam.jpg", BEELD)
    plan = doe(ctx)
    assert plan["samenvatting"]["verplaatst"] == 1 and plan["samenvatting"]["nieuw"] == 1
    assert _vind(bib, "cam.jpg") == ["2026/Barbecue/cam.jpg", "2026/Picknick/cam.jpg"]
    assert Vernieuwen().proef(ctx, lambda *x: None)["items"] == []


def _verhuis(bib, van, naar):
    doel = os.path.join(bib, *naar.split("/")); os.makedirs(os.path.dirname(doel), exist_ok=True)
    os.replace(os.path.join(bib, *van.split("/")), doel)


def _plan(plan):
    return sorted((i["uitkomst"], i.get("van"), i["rel"]) for i in plan["items"])


@pytest.mark.parametrize("kopie", ["Fav/cam.jpg", "2026/cam (1).jpg", "Fav/CAM.jpg"])
def test_kopie_gemaakt_en_weer_weggegooid_houdt_de_foto(omgeving, kopie):
    """Kopie op de telefoon, vernieuwen, kopie weer weg: het origineel blijft op laptop en telefoon staan."""
    ctx, d, bib = opzet(omgeving, {"2026/cam.jpg": BEELD}, {"2026/cam.jpg": BEELD})
    telzet(d, kopie, BEELD); doe(ctx)
    telweg(d, kopie)
    assert _plan(doe(ctx)) == [("naar quarantaine", None, kopie)]
    assert open(os.path.join(bib, "2026", "cam.jpg"), "rb").read() == BEELD
    assert Bijwerken()._verschil(ctx) == []


@pytest.mark.parametrize("tussendoor", [False, True])
def test_laptop_verplaatst_en_kopie_op_telefoon_verliest_niets(omgeving, tussendoor):
    """Trip hernoemd op de laptop, daarna op de telefoon een kopie gemaakt en weer weggegooid: de tripfoto blijft."""
    ctx, d, bib = opzet(omgeving, {"2026/Oud/cam.jpg": BEELD}, {"2026/Oud/cam.jpg": BEELD})
    def naar_telefoon():
        a = Bijwerken(); a.uitvoeren(ctx, a.proef(ctx, lambda *x: None), lambda *x: None, threading.Event())
    _verhuis(bib, "2026/Oud/cam.jpg", "2026/Nieuw/cam.jpg"); telzet(d, "Fav/cam.jpg", BEELD)
    assert _plan(doe(ctx)) == [("ophalen", None, "Fav/cam.jpg")]
    if tussendoor:
        naar_telefoon()
    telweg(d, "Fav/cam.jpg"); doe(ctx); naar_telefoon()
    assert _vind(bib, "cam.jpg") == ["2026/Nieuw/cam.jpg"] == _vind(os.path.join(d, "telefoon", *TB.strip("/").split("/")), "cam.jpg")


def test_bewerkt_op_telefoon_met_kopie_blijft_botsing(omgeving):
    ctx, d, bib = opzet(omgeving, {"2026/Oud/cam.jpg": BEELD}, {"2026/Oud/cam.jpg": BEELD})
    _verhuis(bib, "2026/Oud/cam.jpg", "2026/Nieuw/cam.jpg")
    telzet(d, "2026/Oud/cam.jpg", b"PLEK" * 5 + BEELD); telzet(d, "2026/Fav/cam.jpg", BEELD)
    assert _plan(doe(ctx)) == [("botsing", None, "2026/Oud/cam.jpg"), ("ophalen", None, "2026/Fav/cam.jpg")]
    assert _vind(bib, "cam.jpg") == ["2026/Fav/cam.jpg", "2026/Nieuw/cam.jpg"]


def test_hele_ronde_camerafoto_naar_map_blijft_een_foto(omgeving):
    """Foto staat in Camera en op de laptop; op de telefoon in een map gezet: overal precies één keer, in die map."""
    ctx, d, bib = opzet(omgeving, {"2026/cam.jpg": BEELD}, {})
    telbestand(d, "DCIM/Camera/cam.jpg", BEELD, mtime=1700000000)
    def naar_telefoon():
        a = Bijwerken(); a.uitvoeren(ctx, a.proef(ctx, lambda *x: None), lambda *x: None, threading.Event())
    naar_telefoon()
    os.remove(os.path.join(d, "telefoon", "DCIM", "Camera", "cam.jpg")); telzet(d, "2026/Barbecue/cam.jpg", BEELD)
    assert _plan(doe(ctx)) == [("verplaatsen", "2026/cam.jpg", "2026/Barbecue/cam.jpg")]
    naar_telefoon()
    assert _vind(bib, "cam.jpg") == ["2026/Barbecue/cam.jpg"] == _vind(os.path.join(d, "telefoon", *TB.strip("/").split("/")), "cam.jpg")


def test_onderbroken_na_verplaatsen_geeft_daarna_hetzelfde(omgeving):
    ctx, d, bib = opzet(omgeving, {"2026/cam.jpg": BEELD}, {})
    telzet(d, "2026/Barbecue/cam.jpg", BEELD); telzet(d, "2026/Picknick/cam.jpg", BEELD)
    a, stop = Vernieuwen(), threading.Event()
    a.uitvoeren(ctx, a.proef(ctx, lambda *x: None), lambda *x: stop.set(), stop)      # stop na de eerste stap
    assert _vind(bib, "cam.jpg") == ["2026/Barbecue/cam.jpg"]
    assert _plan(doe(ctx)) == [("ophalen", None, "2026/Picknick/cam.jpg")]
    assert _vind(bib, "cam.jpg") == ["2026/Barbecue/cam.jpg", "2026/Picknick/cam.jpg"]


def test_onderbroken_gewone_verplaatsing_blijft_staan(omgeving):
    ctx, d, bib = opzet(omgeving, {"A/cam.jpg": BEELD}, {"A/cam.jpg": BEELD})
    telweg(d, "A/cam.jpg"); telzet(d, "B/cam.jpg", BEELD); telzet(d, "C/cam.jpg", b"PLEK" * 5 + BEELD)
    assert _plan(Vernieuwen().proef(ctx, lambda *x: None)) == [("ophalen", None, "C/cam.jpg"), ("verplaatsen", "A/cam.jpg", "B/cam.jpg")]
    _verhuis(bib, "A/cam.jpg", "B/cam.jpg")                                           # alsof het daarna werd onderbroken
    assert _plan(doe(ctx)) == [("ophalen", None, "C/cam.jpg")]
    assert _vind(bib, "cam.jpg") == ["B/cam.jpg", "C/cam.jpg"]


def test_laptop_verplaatst_en_telefoon_bewerkt_laat_laptop_staan(omgeving):
    ctx, d, bib = opzet(omgeving, {"2026/cam.jpg": BEELD}, {"2026/cam.jpg": BEELD})
    _verhuis(bib, "2026/cam.jpg", "2026 Trip/cam.jpg"); telzet(d, "2026/cam.jpg", b"PLEK" * 5 + BEELD)
    assert _plan(doe(ctx)) == [("botsing", None, "2026/cam.jpg")]
    assert _vind(bib, "cam.jpg") == ["2026 Trip/cam.jpg"]


def test_weggegooide_foto_wordt_niet_ook_verplaatst(omgeving):
    ctx, d, bib = opzet(omgeving, {"A/cam.jpg": BEELD}, {"A/cam.jpg": BEELD})
    telweg(d, "A/cam.jpg"); telzet(d, "B/cam.jpg", b"PLEK" * 5 + BEELD)
    assert _plan(doe(ctx)) == [("naar quarantaine", None, "A/cam.jpg"), ("ophalen", None, "B/cam.jpg")]
    assert _vind(bib, "cam.jpg") == ["B/cam.jpg"]


def test_bewerkte_of_botsende_foto_wordt_niet_ook_verplaatst(omgeving):
    for laptop, uitkomst in ((BEELD, "vervangen door telefoon"), (b"LAPTOP" * 5 + BEELD, "botsing")):
        ctx, d, bib = opzet(omgeving, {"A/cam.jpg": laptop}, {"A/cam.jpg": BEELD})
        telzet(d, "A/cam.jpg", b"PLEK" * 5 + BEELD); telzet(d, "B/cam.jpg", BEELD)
        assert _plan(Vernieuwen().proef(ctx, lambda *x: None)) == sorted([("ophalen", None, "B/cam.jpg"), (uitkomst, None, "A/cam.jpg")])
        telweg(d, "B/cam.jpg")


def test_twijfel_foto_wordt_niet_ook_verplaatst(omgeving):
    alles = {"x/cam.jpg": BEELD, "y/cam.jpg": BEELD}
    ctx, d, bib = opzet(omgeving, alles, alles)
    for r in alles: telweg(d, r)
    telzet(d, "z/cam.jpg", BEELD); telzet(d, "w/cam.jpg", b"PLEK" * 5 + BEELD)
    assert ("ophalen", None, "w/cam.jpg") in _plan(doe(ctx))
    assert _vind(bib, "cam.jpg") == ["w/cam.jpg", "x/cam.jpg", "y/cam.jpg"]
