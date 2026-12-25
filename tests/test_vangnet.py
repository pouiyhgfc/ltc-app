"""Taak 3: vangnet bij Naar telefoon en momentopname na export."""
import os, threading, time
from conftest import telbestand
from kern.taken import Taakbeheer
from kern.telefoonstand import bewaar_stand, is_leeg, lees_stand, telefoon_nu, vergelijk
from acties.alle import alle_acties

TB = "Pictures/Fotobibliotheek/"


def proef(ctx, naam="bijwerken"):
    tb = Taakbeheer(ctx, alle_acties())
    tb.start_proef(naam)
    eind = time.time() + 30
    while tb.status()["fase"] in ("controleren", "proef"):
        assert time.time() < eind
        time.sleep(0.05)
    return tb, tb.status()


def uitvoeren(tb, bevestigd=False):
    tb.start_uitvoeren(tb.status()["plan_id"], bevestigd=bevestigd)
    eind = time.time() + 30
    while tb.status()["fase"] in ("uitvoeren", "nacontrole"):
        assert time.time() < eind
        time.sleep(0.05)
    return tb.status()


def bib_foto(ctx, rel, b=b"x" * 10):
    p = os.path.join(ctx.cfg["bibliotheek"], *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "wb").write(b)


def test_geen_stand_mag_wel(omgeving):
    """17 dec: laptop is de baas; zonder eerdere momentopname mag Naar telefoon gewoon (niets onbekends wordt verwijderd)."""
    ctx, d = omgeving
    bib_foto(ctx, "2026/a.jpg")
    tb, s = proef(ctx)
    assert s["fase"] == "wacht" and "waarschuwing" not in s
    assert uitvoeren(tb)["fase"] == "klaar"


def test_telefoon_veranderd_waarschuwt_en_vraagt_bevestiging(omgeving):
    """17 dec: geen weigering meer, wel een waarschuwing die je eerst moet bevestigen (ook op de server)."""
    import pytest
    ctx, d = omgeving
    bib_foto(ctx, "2026/a.jpg"); telbestand(d, TB + "2026/a.jpg", b"x" * 10)
    bewaar_stand(ctx.cfg["werkmap"], "ABC123", telefoon_nu(ctx))
    os.makedirs(os.path.join(d, "telefoon", "Pictures", "Fotobibliotheek", "2026", "Trip"))
    os.replace(os.path.join(d, "telefoon", "Pictures", "Fotobibliotheek", "2026", "a.jpg"),
               os.path.join(d, "telefoon", "Pictures", "Fotobibliotheek", "2026", "Trip", "a.jpg"))
    tb, s = proef(ctx)
    assert s["fase"] == "wacht" and s["waarschuwing"]["bevestig"] is True and "1 verplaatst" in s["waarschuwing"]["tekst"]
    with pytest.raises(ValueError):
        tb.start_uitvoeren(s["plan_id"])
    assert uitvoeren(tb, bevestigd=True)["fase"] == "klaar"
    assert os.path.exists(os.path.join(d, "telefoon", *TB.split("/"), "2026", "a.jpg"))          # laptop is de baas


def test_nieuwe_fotos_waarschuwt_maar_mag(omgeving):
    ctx, d = omgeving
    bib_foto(ctx, "2026/a.jpg")
    bewaar_stand(ctx.cfg["werkmap"], "ABC123", telefoon_nu(ctx))
    telbestand(d, "DCIM/Camera/IMG_1.jpg"); telbestand(d, "DCIM/Camera/IMG_2.jpg")
    tb, s = proef(ctx)
    assert s["fase"] == "wacht" and "2 nieuwe foto's" in s["waarschuwing"]["tekst"] and s["waarschuwing"]["bevestig"]
    assert s["waarschuwing"]["knop"] == {"actie": "ophalen", "tekst": "Eerst importeren"}


def test_na_export_nieuwe_stand(omgeving):
    ctx, d = omgeving
    bib_foto(ctx, "2026/a.jpg")
    bewaar_stand(ctx.cfg["werkmap"], "ABC123", telefoon_nu(ctx))
    tb, s = proef(ctx)
    assert s["fase"] == "wacht" and "waarschuwing" not in s
    assert uitvoeren(tb)["fase"] == "klaar"
    stand = lees_stand(ctx.cfg["werkmap"], "ABC123")
    nu = telefoon_nu(ctx)
    assert set(stand) == set(nu) == {"2026/a.jpg"}
    assert stand["2026/a.jpg"]["g"] == nu["2026/a.jpg"]["g"]
    assert abs(stand["2026/a.jpg"]["t"] - nu["2026/a.jpg"]["t"]) <= 2
    assert is_leeg(vergelijk(stand, nu))


def test_na_export_secondegrens_geen_vals_alarm(omgeving, monkeypatch):
    import time as _t
    ctx, d = omgeving
    bib_foto(ctx, "2026/a.jpg")
    bewaar_stand(ctx.cfg["werkmap"], "ABC123", telefoon_nu(ctx))
    echte_time = _t.time
    # Simuleer klokverschil tussen bestand schrijven op telefoon (st_mtime) en stand['t'] = int(time.time())
    monkeypatch.setattr(_t, "time", lambda: echte_time() + 5.0)
    tb, s = proef(ctx)
    assert s["fase"] == "wacht"
    assert uitvoeren(tb)["fase"] == "klaar"
    stand = lees_stand(ctx.cfg["werkmap"], "ABC123")
    nu = telefoon_nu(ctx)
    assert stand["2026/a.jpg"]["t"] != nu["2026/a.jpg"]["t"]
    assert is_leeg(vergelijk(stand, nu))
    _, s2 = proef(ctx)
    assert "waarschuwing" not in s2


def test_export_laat_verborgen_bestanden_op_telefoon_staan(omgeving):
    """Proeftuin 10 dec: .nomedia en prullenbak (.trashed-…) van de Galerij horen niet naar _Opruimen."""
    ctx, d = omgeving
    bib_foto(ctx, "2026/a.jpg"); telbestand(d, TB + "2026/a.jpg", b"x" * 10)
    telbestand(d, TB + ".nomedia", b""); telbestand(d, TB + "2026/.trashed-1765000000-b.jpg")
    bewaar_stand(ctx.cfg["werkmap"], "ABC123", telefoon_nu(ctx))
    tb, s = proef(ctx)
    assert s["fase"] == "wacht"
    assert not [i for i in s["items"] if "_Opruimen" in i["uitkomst"]], s["items"]


def test_export_bewaart_telefoonversie_voor_overschrijven(omgeving):
    """Proeftuin 10 dec: een op de telefoon bewerkte foto werd door de laptopversie overschreven (regel: nooit overschrijven)."""
    ctx, d = omgeving
    bib_foto(ctx, "2026/a.jpg", b"L" * 10); telbestand(d, TB + "2026/a.jpg", b"T" * 12)
    bewaar_stand(ctx.cfg["werkmap"], "ABC123", telefoon_nu(ctx))
    tb, s = proef(ctx)
    assert [i["uitkomst"] for i in s["items"]] == ["gewijzigd"]
    assert uitvoeren(tb)["fase"] == "klaar"
    assert open(os.path.join(d, "telefoon", *TB.split("/"), "2026", "a.jpg"), "rb").read() == b"L" * 10
    bewaard = [os.path.join(r, f) for r, _, fs in os.walk(os.path.join(d, "telefoon", "_Opruimen", "Vervangen door laptop")) for f in fs]
    assert len(bewaard) == 1 and bewaard[0].replace("\\", "/").endswith("/2026/a.jpg") and open(bewaard[0], "rb").read() == b"T" * 12


def test_nieuwe_fotos_zelfde_naam_ander_bestand_wordt_opgehaald(omgeving):
    """11 dec (oude telefoon): WhatsApp-namen herhalen; zelfde naam maar ander bestand mag niet stil overgeslagen worden."""
    ctx, d = omgeving
    bib_foto(ctx, "2023/IMG-20230101-WA0001.jpg", b"x" * 10)
    telbestand(d, "DCIM/Camera/IMG-20230101-WA0001.jpg", b"y" * 20)       # andere foto, zelfde naam
    telbestand(d, "DCIM/Camera/IMG_20230102_120000.jpg", b"z" * 30)
    bib_foto(ctx, "2023/IMG_20230102_120000.jpg", b"z" * 30)               # echt dezelfde: overslaan
    tb, s = proef(ctx, "ophalen")
    assert sorted(i["naam"] for i in s["items"]) == ["IMG-20230101-WA0001.jpg"]


def test_nieuwe_fotos_whatsapp_alleen_wat_in_galerij_staat(omgeving):
    """11 dec, optie A: alleen WhatsApp-media die de Galerij toont (Android-medialijst); verborgen mappen (.nomedia:
    Private, Sent), prullenbak en stickers niet. Documents (foto's als bestand, met metadata) wel."""
    ctx, d = omgeving
    WA = "Android/media/com.whatsapp/WhatsApp/Media/"
    telbestand(d, WA + "WhatsApp Images/IMG-20261211-WA0055.jpg", b"a" * 11)
    telbestand(d, WA + "WhatsApp Images/.trashed-1799-IMG-20261210-WA0003.jpg", b"b" * 12)
    telbestand(d, WA + "WhatsApp Images/Private/.nomedia", b""); telbestand(d, WA + "WhatsApp Images/Private/IMG-20261210-WA0017.jpg", b"c" * 13)
    telbestand(d, WA + "WhatsApp Images/Sent/.nomedia", b""); telbestand(d, WA + "WhatsApp Images/Sent/IMG-20261211-WA0002.jpg", b"d" * 14)
    telbestand(d, WA + "WhatsApp Documents/IMG_0437.HEIC", b"e" * 15)
    telbestand(d, WA + "WhatsApp Video/VID-20261211-WA0009.mp4", b"f" * 16)
    telbestand(d, WA + "WhatsApp Stickers/.nomedia", b""); telbestand(d, WA + "WhatsApp Stickers/s.webp", b"g" * 17)
    tb, s = proef(ctx, "ophalen")
    assert sorted(i["naam"] for i in s["items"]) == ["IMG-20261211-WA0055.jpg", "IMG_0437.HEIC", "VID-20261211-WA0009.mp4"]


def test_whatsapp_uit_galerij_niet_geblokkeerd_door_oude_namenlijst(omgeving):
    """11 dec: 1820 WhatsApp-foto's uit de Galerij werden overgeslagen door extra_namen.txt (alleen namen, oude opruimronde),
    terwijl ze nergens op de laptop staan. Galerij is leidend (optie A): alleen naam+grootte op de laptop telt."""
    ctx, d = omgeving
    WA = "Android/media/com.whatsapp/WhatsApp/Media/WhatsApp Images/"
    os.makedirs(ctx.cfg["werkmap"], exist_ok=True)
    extra = os.path.join(ctx.cfg["werkmap"], "opgehaald_namen.txt")         # 15 dec: extra_namen.txt is hierin opgegaan
    open(extra, "w", encoding="utf-8").write("IMG-20250301-WA0001.jpg\nIMG_9.jpg\n")
    telbestand(d, WA + "IMG-20250301-WA0001.jpg", b"w" * 11)              # in Galerij, nergens op laptop -> ophalen
    telbestand(d, "DCIM/Camera/IMG_9.jpg", b"z" * 9)                      # camera + oude namenlijst -> blijft overgeslagen
    tb, s = proef(ctx, "ophalen")
    assert sorted(i["naam"] for i in s["items"]) == ["IMG-20250301-WA0001.jpg"]


def test_oude_telefoon_alleen_lezen(omgeving):
    """Oude telefoon (12 dec): Nieuwe foto's mag, Vernieuwen en Naar telefoon zijn geblokkeerd."""
    from acties.alle import alle_acties
    ctx, d = omgeving
    ctx.cfg["telefoon_alleen_lezen"] = True
    a = alle_acties()
    assert all(v["ok"] for v in a["ophalen"].vereisten(ctx))
    for naam in ("vernieuwen", "bijwerken"):
        ver = a[naam].vereisten(ctx)
        assert not ver[0]["ok"] and "Alleen lezen" in ver[0]["tekst"]
    import pytest
    from kern.taken import Gebruikersfout
    for naam in ("vernieuwen", "bijwerken"):
        with pytest.raises(Gebruikersfout):
            a[naam].uitvoeren(ctx, {"items": []}, lambda *x: None, None)


def test_verkeerde_telefoon_geweigerd(omgeving):
    """De gewone app hoort bij de nieuwe telefoon: met de oude erin start geen enkele telefoonactie."""
    from acties.alle import alle_acties
    ctx, d = omgeving
    a = alle_acties()
    ctx.cfg["telefoon_serie"] = "ABC123"
    assert a["vernieuwen"].vereisten(ctx)[0]["ok"]
    ctx.cfg["telefoon_serie"] = "NIEUW999"
    for naam in ("ophalen", "vernieuwen", "bijwerken"):
        ver = a[naam].vereisten(ctx)[0]
        assert not ver["ok"] and "Verkeerde telefoon" in ver["tekst"]


def test_whatsapp_in_galerij_album_niet_geblokkeerd_door_oude_namenlijst(omgeving):
    """12 dec, Galerij-check: 14 WhatsApp-foto's in een Galerij-album (Pictures/Gallery/owner/...) bleven liggen door
    de oude namenlijst. Herhalende namen (WhatsApp, Snapchat) tellen alleen op naam+grootte, waar ze ook staan."""
    ctx, d = omgeving
    ctx.cfg["telefoon_mappen"] = ["DCIM/Camera", "Pictures"]
    os.makedirs(ctx.cfg["werkmap"], exist_ok=True)
    extra = os.path.join(ctx.cfg["werkmap"], "opgehaald_namen.txt")         # 15 dec: extra_namen.txt is hierin opgegaan
    open(extra, "w", encoding="utf-8").write("IMG-20240526-WA0000.jpg\nSnapchat-700000002.jpg\nIMG_9.jpg\n")
    telbestand(d, "Pictures/Gallery/owner/kuching/IMG-20240526-WA0000.jpg", b"a" * 11)
    telbestand(d, "DCIM/Camera/Snapchat-700000002.jpg", b"s" * 12)
    telbestand(d, "DCIM/Camera/IMG_9.jpg", b"z" * 9)                      # gewone naam + oude lijst: overslaan
    bib_foto(ctx, "2024/IMG-20240601-WA0001.jpg", b"q" * 5)
    telbestand(d, "Pictures/Gallery/owner/x/IMG-20240601-WA0001.jpg", b"q" * 5)   # zelfde naam+grootte: overslaan
    tb, s = proef(ctx, "ophalen")
    assert sorted(i["naam"] for i in s["items"]) == ["IMG-20240526-WA0000.jpg", "Snapchat-700000002.jpg"]


def test_verborgen_en_prullenbak_nooit_ophalen(omgeving):
    """15 dec: .trashed-… (Galerij-prullenbak) en andere verborgen bestanden horen niet in de import."""
    ctx, d = omgeving
    telbestand(d, "DCIM/Camera/.trashed-1796204362-IMG_20261016_084602.jpg", b"t" * 10)
    telbestand(d, "DCIM/Camera/.verborgen.jpg", b"v" * 11)
    telbestand(d, "DCIM/Camera/IMG_20261016_084603.jpg", b"g" * 12)
    tb, s = proef(ctx, "ophalen")
    assert [i["naam"] for i in s["items"]] == ["IMG_20261016_084603.jpg"]


def test_kabel_even_los_tijdens_ophalen_gaat_vanzelf_verder(omgeving):
    """15 dec: een korte onderbreking (kabel wiebelt, telefoon even offline) breekt Ophalen niet meer af:
    de app wacht tot dezelfde telefoon terug is en haalt dat bestand opnieuw op."""
    from conftest import zet_staat
    from acties.alle import Ophalen
    ctx, d = omgeving
    for i in range(3):
        telbestand(d, f"DCIM/Camera/IMG_20261205_1{i}0000.jpg", bytes([i]) * 5000)
    a = Ophalen()
    plan = a.proef(ctx, lambda *x: None)
    zet_staat(d, "device", breek_eenmalig=True)
    res = a.uitvoeren(ctx, plan, lambda *x: None, threading.Event())
    assert len(res["gedaan"]) == 3
    imp = ctx.cfg["import"]
    assert sorted(os.listdir(imp)) == [f"IMG_20261205_1{i}0000.jpg" for i in range(3)]          # geen .part over
    assert all(os.path.getsize(os.path.join(imp, f)) == 5000 for f in os.listdir(imp))


def test_andere_telefoon_na_onderbreking_niet_doorgaan(omgeving):
    """Wordt na een onderbreking een ándere telefoon ingeplugd, dan niet daarop verdergaan."""
    from conftest import zet_staat
    from kern.telefoon import TelefoonFout
    import pytest
    ctx, d = omgeving
    t = ctx.telefoon
    t.toestel(); t._serial = "ABC123"
    zet_staat(d, "device", serial="ANDER999")
    assert t._wacht_op_toestel(1) is False


def test_naar_telefoon_na_bewerken(omgeving):
    """22 dec: gedraaide foto (zelfde pixels) en HEIC -> JPG komen goed op de telefoon; de oude versie gaat pas daarna weg."""
    from PIL import Image
    from kern import bewerken as bw
    ctx, d = omgeving
    for n in ("a.jpg", "b.heic"):
        p = os.path.join(ctx.cfg["bibliotheek"], "2026", n); os.makedirs(os.path.dirname(p), exist_ok=True)
        Image.new("RGB", (400, 300), "red").save(p)
        telbestand(d, TB + "2026/" + n, open(p, "rb").read())
        n2 = bw.opslaan(ctx.cfg, p, {"draai": 90}, ctx.log)["pad"]
        bw.opslaan(ctx.cfg, n2, {"draai": 180}, ctx.log)
    tb, s = proef(ctx)
    items = {i["naam"]: i for i in tb.plan["items"]} if hasattr(tb, "plan") else {i["naam"]: i for i in s["items"]}
    assert items["a.jpg"]["uitkomst"] == "gewijzigd" and items["a.jpg"]["oud_bekend"] is True
    assert items["b.jpg"]["uitkomst"] == "nieuw" and items["b.heic"]["uitkomst"] == "verwijderen op telefoon"
    assert uitvoeren(tb, bevestigd=True)["fase"] == "klaar"
    tel = os.path.join(d, "telefoon", *TB.strip("/").split("/"), "2026")
    assert sorted(os.listdir(tel)) == ["a.jpg", "b.jpg"]
    for n in ("a.jpg", "b.jpg"):
        assert open(os.path.join(tel, n), "rb").read() == open(os.path.join(ctx.cfg["bibliotheek"], "2026", n), "rb").read()
