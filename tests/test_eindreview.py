"""Fixes uit de eindreview: geen dubbele foto's na onderbreking, eerste keer, twijfel, bezig, massaal, ongedaan, overzicht."""
import os, threading, time, pytest
from conftest import telbestand, zet_staat
from kern.telefoonstand import bewaar_stand, lees_stand, telefoon_nu
from kern.telefoon import TelefoonFout
from kern.taken import Gebruikersfout
from acties.vernieuwen import Vernieuwen
from acties.alle import Bijwerken

TB = "Pictures/Fotobibliotheek/"


def bibf(ctx, rel, b):
    p = os.path.join(ctx.cfg["bibliotheek"], *rel.split("/")); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(b)
    return p


def tel(d, rel, b):
    telbestand(d, TB + rel, b, mtime=1700000000)


def telweg(d, rel):
    os.remove(os.path.join(d, "telefoon", *(TB + rel).split("/")))


def doe(actie, ctx):
    plan = actie.proef(ctx, lambda *x: None)
    res = actie.uitvoeren(ctx, plan, lambda *x: None, threading.Event())
    return plan, res


def alle_namen(ctx):
    return sorted(f for _, _, fs in os.walk(ctx.cfg["bibliotheek"]) for f in fs)


def test_c1_herhaling_na_breuk_geen_dubbelen(omgeving):
    ctx, d = omgeving
    tel(d, "2026/a.jpg", b"a"); bewaar_stand(ctx.cfg["werkmap"], "ABC123", telefoon_nu(ctx))
    tel(d, "2026/n1.jpg", b"1"); tel(d, "2026/n2.jpg", b"22")
    a = Vernieuwen(); plan = a.proef(ctx, lambda *x: None)
    zet_staat(d, "device", breek_na=1)
    with pytest.raises(TelefoonFout):
        a.uitvoeren(ctx, plan, lambda *x: None, threading.Event())
    zet_staat(d, "device", breek_na=None)
    doe(Vernieuwen(), ctx)
    assert [n for n in alle_namen(ctx) if not n.endswith(".part")] == ["n1.jpg", "n2.jpg"]


def test_c1_gestopte_export_dan_vernieuwen_geen_dubbelen(omgeving, monkeypatch):
    monkeypatch.setattr("kern.telefoon.BUNDEL_N", 1)              # stoppen gaat sinds 27 dec per bundel
    ctx, d = omgeving
    bewaar_stand(ctx.cfg["werkmap"], "ABC123", {})
    for i in range(3):
        bibf(ctx, f"2026/x{i}.jpg", b"x" * (i + 1))
    b = Bijwerken(); plan = b.proef(ctx, lambda *x: None)
    stop = threading.Event()
    b.uitvoeren(ctx, plan, lambda n, t, s="": stop.set() if n == 1 else None, stop)   # stopt na één bestand
    v = Vernieuwen().proef(ctx, lambda *x: None)
    assert v["items"] == [], v["items"]                                                # eigen export is geen telefoonwijziging
    b2 = Bijwerken().proef(ctx, lambda *x: None)                                       # vangnet laat export door
    assert b2["samenvatting"]["erop zetten"] == 2


def test_c2_eerste_keer_verplaatst_op_laptop_niet_opnieuw(omgeving):
    ctx, d = omgeving
    bibf(ctx, "2026/Trip/a.jpg", b"aaa"); tel(d, "2026/a.jpg", b"aaa"); tel(d, "2026/nieuw.jpg", b"n")
    plan, _ = doe(Vernieuwen(), ctx)
    assert [i["naam"] for i in plan["items"] if i["uitkomst"] == "ophalen"] == ["nieuw.jpg"]    # niet dubbel ophalen
    # 11 dec, bewuste keuze: bij de eerste keer is de telefoon leidend -> de laptop volgt de plek op de telefoon
    assert os.path.exists(os.path.join(ctx.cfg["bibliotheek"], "2026", "a.jpg"))
    assert not os.path.exists(os.path.join(ctx.cfg["bibliotheek"], "2026", "Trip", "a.jpg"))


def test_i1_twijfel_blijft_openstaan_en_export_draait_niets_terug(omgeving):
    ctx, d = omgeving
    for r in ("x/a.jpg", "y/a.jpg"):
        bibf(ctx, r, b"aaaaa"); tel(d, r, b"aaaaa")
    bewaar_stand(ctx.cfg["werkmap"], "ABC123", telefoon_nu(ctx))
    for r in ("x/a.jpg", "y/a.jpg"):
        telweg(d, r)
    tel(d, "z/a.jpg", b"aaaaa"); tel(d, "w/a.jpg", b"aaaaa")
    doe(Vernieuwen(), ctx)
    w = Bijwerken().proef(ctx, lambda *x: None)["waarschuwing"]  # 17 dec: niet stil terugdraaien: eerst zien en bevestigen
    assert w["bevestig"] and "om na te kijken" in w["tekst"]
    for oud, nieuw in (("x/a.jpg", "z"), ("y/a.jpg", "w")):     # je legt het zelf goed in de Bibliotheek
        p = os.path.join(ctx.cfg["bibliotheek"], *oud.split("/"))
        os.makedirs(os.path.join(ctx.cfg["bibliotheek"], nieuw)); os.replace(p, os.path.join(ctx.cfg["bibliotheek"], nieuw, "a.jpg"))
    assert Bijwerken().proef(ctx, lambda *x: None)["items"] == []


def test_c1_half_gepusht_bestand_is_botsing_geen_import(omgeving):
    ctx, d = omgeving
    bibf(ctx, "2026/v.jpg", b"heel" * 10); bewaar_stand(ctx.cfg["werkmap"], "ABC123", {})
    tel(d, "2026/v.jpg", b"half")
    plan, _ = doe(Vernieuwen(), ctx)
    assert plan["samenvatting"]["botsing"] == 1 and alle_namen(ctx) == ["v.jpg"]


def test_i3_lege_telefoonmap_weigert(omgeving):
    ctx, d = omgeving
    bibf(ctx, "2026/a.jpg", b"a"); bewaar_stand(ctx.cfg["werkmap"], "ABC123", {"2026/a.jpg": {"g": 1, "t": 1}})
    with pytest.raises(Gebruikersfout, match="leeg of onleesbaar"):
        Vernieuwen().proef(ctx, lambda *x: None)


def test_i3_veel_weggegooid_geeft_waarschuwing(omgeving):
    ctx, d = omgeving
    for i in range(8):
        bibf(ctx, f"2026/f{i}.jpg", b"f"); tel(d, f"2026/f{i}.jpg", b"f")
    bewaar_stand(ctx.cfg["werkmap"], "ABC123", telefoon_nu(ctx))
    for i in range(1, 8):
        telweg(d, f"2026/f{i}.jpg")
    plan = Vernieuwen().proef(ctx, lambda *x: None)
    assert plan["samenvatting"]["weggegooid"] == 7 and "7 foto's" in plan["waarschuwing"]["tekst"]


def test_i4_stand_na_export_uit_proef_niet_opnieuw_gelezen(omgeving):
    ctx, d = omgeving
    bewaar_stand(ctx.cfg["werkmap"], "ABC123", {})
    bibf(ctx, "2026/a.jpg", b"a")
    b = Bijwerken(); plan = b.proef(ctx, lambda *x: None)
    tel(d, "2026/tijdens.jpg", b"t")                            # je maakt iets tijdens de export
    b.uitvoeren(ctx, plan, lambda *x: None, threading.Event())
    assert set(lees_stand(ctx.cfg["werkmap"], "ABC123")) == {"2026/a.jpg"}
    assert [i["naam"] for i in Vernieuwen().proef(ctx, lambda *x: None)["items"]] == ["tijdens.jpg"]


def test_i5_ongedaan_na_gedeeltelijk_mislukte_verplaatsing(tmp_path, monkeypatch):
    from kern import bibliotheek as bb
    import kern.bibliotheek
    cfg = {"bibliotheek": str(tmp_path / "bib"), "werkmap": str(tmp_path / "w"), "exiftool": "exiftool"}
    os.makedirs(cfg["werkmap"])
    a = tmp_path / "bib" / "2026" / "a.jpg"; b = tmp_path / "bib" / "2026" / "b.jpg"; c = tmp_path / "bib" / "2026" / "c.jpg"
    os.makedirs(a.parent); os.makedirs(tmp_path / "bib" / "2025"); os.makedirs(tmp_path / "bib" / "2024")
    for p in (a, b, c): p.write_bytes(b"x")
    bb.verplaats(cfg, [str(c)], "2024", None)                   # eerdere, losse verplaatsing
    echt, n = kern.bibliotheek.veilig_verplaatsen, []
    def soms(src, doel, log=None, naam=None):
        n.append(1)
        if len(n) == 2: raise PermissionError(13, "in gebruik")
        return echt(src, doel, log, naam)
    monkeypatch.setattr(kern.bibliotheek, "veilig_verplaatsen", soms)
    with pytest.raises(PermissionError):
        bb.verplaats(cfg, [str(a), str(b)], "2025", None)
    monkeypatch.setattr(kern.bibliotheek, "veilig_verplaatsen", echt)
    assert bb.ongedaan(cfg, None) == {"teruggezet": 1, "overgeslagen": 0}
    assert a.exists() and (tmp_path / "bib" / "2024" / "c.jpg").exists()


def test_overzicht_ververst_na_actie(omgeving):
    from kern.overzicht import overzicht
    ctx, d = omgeving
    telbestand(d, "DCIM/Camera/IMG_1.jpg")
    def wacht(versie):
        eind = time.time() + 15
        while True:
            o = overzicht(ctx, versie)
            if not o["bezig"] and o["nieuw"] is not None: return o
            assert time.time() < eind; time.sleep(0.05)
    assert wacht("taak1:klaar")["nieuw"] == 1
    telbestand(d, "DCIM/Camera/IMG_2.jpg")
    assert wacht("taak2:klaar")["nieuw"] == 2                   # andere taak klaar: opnieuw tellen
