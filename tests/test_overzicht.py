"""Taak 4: getallen voor het startscherm, op de achtergrond geteld."""
import os, time
from conftest import telbestand, zet_staat
from kern.overzicht import overzicht
from kern.telefoonstand import bewaar_stand, telefoon_nu


def wacht(ctx, t=15):
    eind = time.time() + t
    o = overzicht(ctx)
    while o["bezig"]:
        assert time.time() < eind
        time.sleep(0.1)
        o = overzicht(ctx)
    return o


def test_getallen_bij_werkende_telefoon(omgeving):
    ctx, d = omgeving
    telbestand(d, "DCIM/Camera/IMG_1.jpg"); telbestand(d, "DCIM/Camera/IMG_2.jpg")
    p = os.path.join(ctx.cfg["bibliotheek"], "2026", "a.jpg"); os.makedirs(os.path.dirname(p)); open(p, "wb").write(b"x")
    eerste = overzicht(ctx)
    assert eerste["telefoon"]["staat"] == "verbonden" and eerste["bezig"] is True and eerste["nieuw"] is None
    o = wacht(ctx)
    assert o["nieuw"] == 2 and o["naar_telefoon"] == 1 and o["telefoon_veranderd"] is None


def test_telefoon_veranderd_geteld(omgeving):
    ctx, d = omgeving
    telbestand(d, "Pictures/Fotobibliotheek/2026/a.jpg")
    bewaar_stand(ctx.cfg["werkmap"], "ABC123", telefoon_nu(ctx))
    telbestand(d, "Pictures/Fotobibliotheek/2026/b.jpg")
    assert wacht(ctx)["telefoon_veranderd"] == 1


def test_geen_toestemming_geen_getallen(omgeving):
    ctx, d = omgeving
    zet_staat(d, "unauthorized")
    o = overzicht(ctx)
    assert o["telefoon"]["staat"] == "toestaan" and o["nieuw"] is None and o["bezig"] is False
