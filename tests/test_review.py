"""Tests uit de bug-review van 7 december. Elk nummer verwijst naar de lijst in het verslag."""
import inspect, json, os, threading, time, pytest
from conftest import telbestand, zet_staat
from testdata import TRIPS, plaatje, exif
from kern import media, datumcheck, bestanden, twijfel, trips as tripsmod, sensoren
from kern.taken import Taakbeheer, Actie
from kern.telefoon import Telefoon

KUCHING = "2026/2026-09 Maleisië (Kuching)"


def foto(p, exifdatum=None):
    import subprocess
    os.makedirs(os.path.dirname(p), exist_ok=True)
    plaatje(abs(hash(p)) % 1000).save(p, quality=80)
    if exifdatum:
        exif(p, f"-DateTimeOriginal={exifdatum}")


# 1. ExifTool krijgt bestandsnamen via een UTF-8-argumentbestand (Windows verminkt anders niet-Latijnse namen)
def test_1_exiftool_via_argumentbestand(tmp_path):
    bron = inspect.getsource(media)
    assert '"-@"' in bron, "exiftool moet namen via -@ argfile krijgen"
    p = str(tmp_path / "صورة 照片 -x.jpg")
    foto(p, "2026:09:28 14:30:00")
    m = media.meta_van(media.exif("exiftool", [p]), p)
    assert m.get("DateTimeOriginal") == "2026:09:28 14:30:00"
    assert media.schrijf_metadata("exiftool", p, locatie={"lat": 1.55, "lon": 110.33, "plaats": "Kuching", "land": "MY"})
    assert media.gps(media.meta_van(media.exif("exiftool", [p]), p))[0] == pytest.approx(1.55)


# 2. Bijwerken: verplaatste bibliotheekfoto wordt op de telefoon verplaatst (geen dubbel); weg uit bibliotheek -> verwijderd (17 dec)
def test_2_bijwerken_volgt_verplaatsingen(neptel, tmp_path):
    adb, d = neptel
    from acties.alle import Bijwerken
    bib = tmp_path / "bib"
    nieuw = bib / "2026" / "trip" / "a.jpg"; nieuw.parent.mkdir(parents=True); nieuw.write_bytes(b"A" * 300)
    telbestand(d, "Pictures/Fotobibliotheek/2026/trip/2026-09-27/a.jpg", b"A" * 300)       # oude plek (dagmap)
    telbestand(d, "Pictures/Fotobibliotheek/2025/weg.jpg", b"W" * 10)                     # niet meer in bibliotheek
    telbestand(d, "Pictures/Fotobibliotheek/2025/eigen.jpg", b"E" * 10)                   # 17 dec: alleen op telefoon
    q = tmp_path / "q" / "Weggegooid" / "2025"; q.mkdir(parents=True); (q / "weg.jpg").write_bytes(b"W" * 10)   # laptop kent weg.jpg
    cfg = {"adb": adb, "telefoon_root": "/storage/emulated/0", "telefoon_bibliotheek": "Pictures/Fotobibliotheek",
           "bibliotheek": str(bib), "werkmap": str(tmp_path), "telefoon_mappen": ["DCIM/Camera"],
           "import": str(tmp_path / "imp"), "twijfel": str(tmp_path / "tw"), "quarantaine": str(tmp_path / "q")}

    class C:
        pass
    ctx = C(); ctx.cfg = cfg; ctx.telefoon = Telefoon(cfg); ctx.log = str(tmp_path / "log.tsv")
    from kern.telefoonstand import bewaar_stand, telefoon_nu
    bewaar_stand(str(tmp_path), "ABC123", telefoon_nu(ctx))        # telefoon is vernieuwd (vangnet)
    a = Bijwerken()
    plan = a.proef(ctx, lambda *x: None)
    uit = {i["naam"]: i["uitkomst"] for i in plan["items"]}
    assert uit == {"a.jpg": "verplaatsen op telefoon", "weg.jpg": "verwijderen op telefoon", "eigen.jpg": "alleen op telefoon"}, uit
    res = a.uitvoeren(ctx, plan, lambda *x: None, threading.Event())
    assert a.nacontrole(ctx, plan, res) == []
    tel = os.path.join(d, "telefoon")
    assert os.path.exists(os.path.join(tel, "Pictures/Fotobibliotheek/2026/trip/a.jpg"))
    assert not os.path.exists(os.path.join(tel, "Pictures/Fotobibliotheek/2026/trip/2026-09-27/a.jpg"))
    assert not os.path.exists(os.path.join(tel, "Pictures/Fotobibliotheek/2025/weg.jpg"))          # 17 dec: echt weg
    assert os.path.exists(os.path.join(tel, "Pictures/Fotobibliotheek/2025/eigen.jpg"))           # onbekend: blijft
    assert [i["uitkomst"] for i in a.proef(ctx, lambda *x: None)["items"]] == ["alleen op telefoon"]


# 3. Los screenshot met datum in de naam hoort in Screenshots & app-afbeeldingen, niet in de trip.
#    2 jan: staat hij al in een map (ook een submap), dan blijft hij daar; net als elke andere foto met een andere datum.
def test_3_screenshot_naar_appmap(tmp_path):
    bib = tmp_path / "Fotobibliotheek"
    foto(str(bib / "2026" / "Screenshot_2026-09-28-10-00-00-123_com.line.jpg"))
    foto(str(bib / KUCHING / "Screenshot_2026-09-28-11-00-00-123_com.line.jpg"))
    foto(str(bib / KUCHING / "IMG_20260101_100000.jpg"), "2026:01:01 10:00:00")
    foto(str(bib / KUCHING / "Van vriend" / "IMG_20250101_100000.jpg"), "2025:01:01 10:00:00")
    foto(str(bib / "2026" / "Bergen" / "IMG_20260928_100000.jpg"), "2026:09:28 10:00:00")
    foto(str(bib / KUCHING / "IMG-20260301-WA0001.jpg"))
    r = datumcheck.controleer({"bibliotheek": str(bib), "exiftool": "exiftool"}, TRIPS)
    it = r["items"][0]
    assert len(r["items"]) == 1 and r["samenvatting"]["klopt"] == 5
    assert it["categorie"] == "auto" and it["doel"].endswith(os.path.join("Screenshots & app-afbeeldingen", "LINE"))


# 2 jan: "staat goed, alleen de datum" laat een foto in zijn submap; een eigen map in de hoofdmap blijft ook staan
def test_3b_voorstel_laat_foto_in_submap(tmp_path):
    bib = tmp_path / "Fotobibliotheek"
    p = bib / KUCHING / "Van vriend" / "IMG-20261003-WA0002.jpg"
    foto(str(p)); foto(str(bib / "Familie" / "IMG_20260928_100000.jpg"), "2026:09:28 10:00:00")
    cfg = {"bibliotheek": str(bib), "exiftool": "exiftool", "quarantaine": str(tmp_path / "q"), "werkmap": str(tmp_path)}
    (it,) = datumcheck.controleer(cfg, TRIPS)["items"]
    assert it["categorie"] == "voorstel" and it["reden"].startswith("staat goed")
    gedaan, fouten = datumcheck.toewijzen(cfg, TRIPS, [it["bestand"]], it["trip"], it["datum_modus"], None)
    assert gedaan == [str(p)] and not fouten and p.exists() and not datumcheck.controleer(cfg, TRIPS)["items"]


# 2 jan: bestand in gebruik (Windows): geen kopie ernaast, gewoon een fout en de foto blijft waar hij staat
def test_3c_bestand_in_gebruik_geeft_geen_dubbel(tmp_path, monkeypatch):
    import errno
    p = tmp_path / "a.jpg"; p.write_bytes(b"x")

    def vast(*a):
        raise PermissionError(errno.EACCES, "in gebruik")
    echt, n = os.rename, []

    def even_vast(*a):                                       # virusscanner: één keer bezet, dan vrij
        n.append(1)
        return vast() if len(n) == 1 else echt(*a)
    monkeypatch.setattr(bestanden.time, "sleep", lambda s: None)
    monkeypatch.setattr(bestanden.os, "rename", even_vast)
    dst = bestanden.veilig_verplaatsen(str(p), str(tmp_path / "eerst")); assert os.path.exists(dst) and not p.exists()
    p.write_bytes(b"x")
    monkeypatch.setattr(bestanden.os, "rename", vast)
    with pytest.raises(PermissionError):
        bestanden.veilig_verplaatsen(str(p), str(tmp_path / "doel"))
    assert p.exists() and os.listdir(tmp_path / "doel") == []


# 4. Status lezen terwijl een actie druk schrijft geeft nooit een fout
def test_4_status_threadsafe(tmp_path):
    class Druk(Actie):
        naam, titel = "druk", "Druk"
        def proef(self, ctx, vg): return {"items": [{"bestand": i} for i in range(3000)]}
        def uitvoeren(self, ctx, plan, vg, stop):
            for i in range(3000):
                vg(i, 3000, f"bestand {i}")
            return {"gedaan": []}
    class C:
        cfg = {"werkmap": str(tmp_path), "proef_geldig_min": 15}
    tb = Taakbeheer(C(), {"druk": Druk()})
    tb.start_proef("druk")
    while tb.status()["fase"] != "wacht":
        time.sleep(0.01)
    tb.start_uitvoeren(tb.status()["plan_id"])
    fouten = []
    while tb.status()["fase"] not in ("klaar", "fout"):
        try:
            json.dumps(tb.status()); tb.logboek()
        except Exception as e:
            fouten.append(repr(e))
    assert not fouten and tb.status()["fase"] == "klaar"


# 5. Twijfel: absoluut pad of ../ als doelmap wordt geweigerd
@pytest.mark.parametrize("slecht", ["/tmp/ergens", "C:\\Windows", "../buiten", "2026/../../buiten"])
def test_5_twijfel_doel_binnen_bibliotheek(tmp_path, slecht):
    cfg = {"twijfel": str(tmp_path / "tw"), "bibliotheek": str(tmp_path / "bib"), "quarantaine": str(tmp_path / "q"), "werkmap": str(tmp_path)}
    os.makedirs(cfg["twijfel"]); os.makedirs(cfg["bibliotheek"])
    open(os.path.join(cfg["twijfel"], "x.jpg"), "wb").write(b"x")
    with pytest.raises(ValueError):
        twijfel.besluit(cfg, "x.jpg", "bibliotheek", slecht)
    assert os.path.exists(os.path.join(cfg["twijfel"], "x.jpg"))


# 6. Toewijzen aan een onbekende trip is een fout, geen stille "gelukt"
def test_6_onbekende_trip(tmp_path):
    p = tmp_path / "bib" / "2026" / "a.jpg"; foto(str(p))
    with pytest.raises(ValueError):
        datumcheck.toewijzen({"bibliotheek": str(tmp_path / "bib"), "exiftool": "exiftool"}, TRIPS, [str(p)], "2026/bestaat niet", "laatste_dag", None)


# 7. Verplaatsen naar de map waar het al staat doet niets
def test_7_verplaatsen_zelfde_map(tmp_path):
    p = tmp_path / "a.jpg"; p.write_bytes(b"x")
    assert bestanden.veilig_verplaatsen(str(p), str(tmp_path)) == str(p)
    assert os.listdir(tmp_path) == ["a.jpg"]


# 8. Trips die een reisdag delen zijn toegestaan; echte gedeeltelijke overlap niet
def test_8_trips_aansluitend():
    a = {"van": "2026-09-24", "tot": "2026-10-01", "map": "2026/a"}
    b = {"van": "2026-10-01", "tot": "2026-10-05", "map": "2026/b"}
    c = {"van": "2026-09-30", "tot": "2026-10-05", "map": "2026/c"}
    assert tripsmod.valideer([a, b]) == []
    assert tripsmod.valideer([a, c])


# 9. Te weinig ruimte geeft een melding in gewone taal
def test_9_gewone_taal_bij_ruimte(tmp_path):
    from kern.taken import Gebruikersfout
    class Vol(Actie):
        naam, titel = "vol", "Vol"
        def proef(self, ctx, vg): raise Gebruikersfout("Niet genoeg ruimte: nodig 4.2 GB, vrij 1.1 GB.")
    class C:
        cfg = {"werkmap": str(tmp_path), "proef_geldig_min": 15}
    tb = Taakbeheer(C(), {"vol": Vol()})
    tb.start_proef("vol")
    while tb.status()["fase"] not in ("fout", "geweigerd"):
        time.sleep(0.01)
    assert tb.status()["fase"] == "geweigerd"          # uitleg in gewone taal, geen fout
    m = tb.status()["melding"]
    assert m.startswith("Niet genoeg ruimte") and "Gebruikersfout" not in m


# 10. Na net ophalen is "ophalen" niet meer de volgende stap
def test_10_geen_ophalen_vlak_na_ophalen():
    lamps = [{"id": "telefoon", "kleur": "groen"}, {"id": "import", "aantal": 0}, {"id": "twijfel", "aantal": 0},
             {"id": "datums", "kleur": "groen", "aantal": 0}, {"id": "backup", "kleur": "groen"}]
    assert sensoren.volgende_stap(lamps, net_opgehaald=True)["actie"] is None
    assert sensoren.volgende_stap(lamps, net_opgehaald=False)["actie"] == "ophalen"


# 16. Bestand in gebruik (Windows) geeft gewone-taalmelding
def test_16_bestand_in_gebruik(tmp_path):
    class Slot(Actie):
        naam, titel = "slot", "Slot"
        def proef(self, ctx, vg): return {"items": [1]}
        def uitvoeren(self, ctx, plan, vg, stop):
            raise PermissionError(13, "Access is denied", r"C:\Users\Jan\Fotobibliotheek\IMG_1.jpg")
    class C:
        cfg = {"werkmap": str(tmp_path), "proef_geldig_min": 15}
    tb = Taakbeheer(C(), {"slot": Slot()})
    tb.start_proef("slot")
    while tb.status()["fase"] != "wacht":
        time.sleep(0.01)
    tb.start_uitvoeren(tb.status()["plan_id"])
    while tb.status()["fase"] not in ("fout",):
        time.sleep(0.01)
    assert "in gebruik door een ander programma" in tb.status()["melding"]


# 17. Voorstel "naar jaarmap" (geen trip) verplaatst echt
def test_17_voorstel_naar_jaarmap(tmp_path):
    bib = tmp_path / "Fotobibliotheek"
    foto(str(bib / "2025" / "IMG-20260115-WA0001.jpg"))
    cfg = {"bibliotheek": str(bib), "exiftool": "exiftool"}
    it = datumcheck.controleer(cfg, TRIPS)["items"][0]
    assert it["categorie"] == "voorstel" and it["trip"] == "2026"
    datumcheck.toewijzen(cfg, TRIPS, [it["bestand"]], it["trip"], it["datum_modus"], None)
    assert (bib / "2026" / "IMG-20260115-WA0001.jpg").exists()


# 18. Windows: virusscanner houdt een net gemaakt bestand even vast -> ExifTool kan niet vervangen
#     en laat '<naam>_exiftool_tmp' achter; daarna faalde elke nieuwe poging. Nu: schrijven naar .part,
#     vervangen met herhalen, oude restjes hinderen niet.
def test_18_exiftool_restbestand_hindert_niet(tmp_path):
    p = str(tmp_path / "IMG_20260927_210000.jpg")
    foto(p)
    open(p + "_exiftool_tmp", "w").close()          # restje van een eerdere mislukte poging
    from datetime import datetime
    assert media.schrijf_metadata("exiftool", p, datum=datetime(2026, 9, 27, 21, 0))
    assert media.meta_van(media.exif("exiftool", [p]), p).get("DateTimeOriginal") == "2026:09:27 21:00:00"
    assert not [f for f in os.listdir(tmp_path) if f.endswith(".part")]


def test_18_vervangen_wordt_herhaald_bij_vergrendeling(tmp_path, monkeypatch):
    p = str(tmp_path / "a.jpg")
    foto(p)
    echt, pogingen = os.replace, []
    def zet_vast(a, b):
        pogingen.append(1)
        if len(pogingen) < 3:
            raise PermissionError(13, "Toegang geweigerd")
        return echt(a, b)
    monkeypatch.setattr(media.os, "replace", zet_vast)
    monkeypatch.setattr(media.time, "sleep", lambda s: None)
    from datetime import datetime
    assert media.schrijf_metadata("exiftool", p, datum=datetime(2026, 9, 27, 21, 0))
    assert len(pogingen) == 3


def test_18_testdata_exif_herstelt_van_restje(tmp_path):
    import testdata
    p = str(tmp_path / "b.jpg")
    plaatje(5).save(p)
    open(p + "_exiftool_tmp", "w").close()
    testdata.exif(p, "-DateTimeOriginal=2026:09:27 21:00:00")
    assert media.meta_van(media.exif("exiftool", [p]), p).get("DateTimeOriginal") == "2026:09:27 21:00:00"


# 19. Windows heeft geen tijdzone-database: zonder het pakket tzdata faalt ZoneInfo("Asia/Singapore").
#     Het lampje Hulpprogramma's moet dat melden, en tzdata moet in de vereisten staan.
def test_19_tzdata_in_vereisten_en_lampje(monkeypatch, tmp_path):
    hier = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assert "tzdata" in open(os.path.join(hier, "vereisten.txt")).read().split()
    import zoneinfo
    def geen(_):
        raise zoneinfo.ZoneInfoNotFoundError("No time zone found with key Asia/Singapore")
    monkeypatch.setattr(sensoren, "ZoneInfo", geen)
    class Ctx: cfg = {"adb": "exiftool", "exiftool": "exiftool"}
    l = sensoren._tools(Ctx())
    assert l["kleur"] == "rood" and "tzdata" in l["tekst"]


# 20. Windows-console is geen UTF-8: de nep-adb crashte bij het melden van een Arabische/Chinese
#     bestandsnaam (gevonden in de demo op de laptop). Echte adb schrijft UTF-8; de nep-adb nu ook.
def test_20_nep_adb_niet_latijnse_naam_onder_windows_codering(tmp_path):
    import subprocess, sys
    d = tmp_path / "nep"; (d / "telefoon" / "Pictures").mkdir(parents=True)
    (d / "state.json").write_text(json.dumps({"staat": "device", "model": "X", "serial": "S1"}))
    src = tmp_path / "صورة 照片.jpg"; src.write_bytes(b"x")
    nep = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nep_adb.py")
    r = subprocess.run([sys.executable, nep, "push", str(src), "/storage/emulated/0/Pictures/صورة 照片.jpg"],
                       capture_output=True, env={**os.environ, "NEP_ADB_DIR": str(d), "PYTHONIOENCODING": "cp1252"})
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    assert "照片" in r.stdout.decode("utf-8")


# 21. Trips: tijdzone hoef je niet te typen. Leeg + coördinaten -> uit de plek; leeg zonder plek -> thuis.
#     Een tikfout in de tijdzone wordt geweigerd met een duidelijke melding.
def test_21_trip_tijdzone_automatisch_en_gecontroleerd(tmp_path):
    pad = str(tmp_path / "trips.json")
    tripsmod.bewaar(pad, [
        {"van": "2026-09-24", "tot": "2026-10-01", "map": "2026/2026-09 Kuching", "tz": "",
         "locatie": {"lat": 1.55, "lon": 110.33, "plaats": "Kuching", "land": ""}},
        {"van": "2026-12-20", "tot": "2026-12-28", "map": "2026/2026-12 Thuis", "tz": "", "locatie": None}])
    t = {x["map"]: x["tz"] for x in tripsmod.laad(pad)}
    assert t == {"2026/2026-09 Kuching": "Asia/Kuching", "2026/2026-12 Thuis": "Europe/Amsterdam"}
    with pytest.raises(ValueError, match="tijdzone"):
        tripsmod.bewaar(pad, [{"van": "2026-01-01", "tot": "2026-01-02", "map": "2026/x", "tz": "Asia/Singaporei", "locatie": None}])


def test_21_mb_nooit_verwarrende_nul():
    from acties.alle import _mb
    assert (_mb(0), _mb(0.3), _mb(4.26), _mb(123.6)) == (0, "<1", 4.3, 124)


# 22. Ophalen herkent bekende foto's zoals het oude script: hoofdletters maken niet uit (Windows),
#     een oude namenlijst in opgehaald_namen.txt telt mee (15 dec: extra_namen.txt opgegaan in die lijst), en wat de app al eens ophaalde komt nooit terug
#     (ook niet als je de quarantaine later leegt).
def test_22_ophalen_bekende_namen(tmp_path, neptel):
    from kern.config import laad_config
    import app as appmod
    from acties.alle import Ophalen
    adb, d = neptel
    from testdata import cfg_voor
    cfgpad = tmp_path / "config.json"
    cfgpad.write_text(json.dumps({**cfg_voor(str(tmp_path)), "adb": adb, "telefoon_mappen": ["DCIM/Camera"]}), encoding="utf-8")
    cfg = laad_config(str(cfgpad))
    for k in ("bibliotheek", "import", "twijfel", "quarantaine", "werkmap"):
        os.makedirs(cfg[k], exist_ok=True)
    open(os.path.join(cfg["werkmap"], "opgehaald_namen.txt"), "w", encoding="utf-8").write("IMG_2.jpg\n")   # oud formaat: alleen naam
    open(os.path.join(cfg["bibliotheek"], "img_1.jpg"), "wb").write(b"x" * 1000)   # zelfde grootte: echt dezelfde (11 dec: naam+grootte)
    for n in ("IMG_1.JPG", "IMG_2.jpg", "IMG_3.jpg"):
        telbestand(d, "DCIM/Camera/" + n)
    ctx = appmod.Ctx(cfg)
    a = Ophalen()
    plan = a.proef(ctx, lambda *x: None)
    assert [i["naam"] for i in plan["items"]] == ["IMG_3.jpg"]
    a.uitvoeren(ctx, plan, lambda *x: None, threading.Event())
    # gebruiker sorteert en leegt later de quarantaine: de foto staat nergens meer op de laptop
    os.replace(os.path.join(cfg["import"], "IMG_3.jpg"), str(tmp_path / "elders.jpg"))
    assert a.proef(ctx, lambda *x: None)["items"] == []


# 23. Ophalen kijkt in dezelfde mappen als het oude script (heel DCIM, Pictures, Movies en _Opruimen),
#     maar slaat over: de bibliotheek-kopie, WhatsApp, verborgen mappen en _Opruimen/1 en /2.
def test_23_ophalen_zelfde_mappen_als_oud_script(tmp_path, neptel):
    from kern.config import laad_config
    import app as appmod
    from acties.alle import Ophalen
    from testdata import cfg_voor
    adb, d = neptel
    cfgpad = tmp_path / "config.json"
    cfgpad.write_text(json.dumps({**cfg_voor(str(tmp_path)), "adb": adb}), encoding="utf-8")
    cfg = laad_config(str(cfgpad))
    for k in ("bibliotheek", "import", "twijfel", "quarantaine"):
        os.makedirs(cfg[k], exist_ok=True)
    weg = ["Pictures/Fotobibliotheek/2026/a.jpg", "DCIM/.thumbnails/b.jpg", "Pictures/.trashed-1-c.jpg",
           "Android/media/com.whatsapp/WhatsApp/Media/WhatsApp Images/Private/d.jpg", "Pictures/WhatsApp/e.jpg",
           "_Opruimen/1 Mag weg/f.jpg", "_Opruimen/2 Bekijken/g.jpg",
           "_Opruimen/Fotobibliotheek (niet meer op laptop)/2025/h.jpg", "Download/i.jpg"]
    mee = ["DCIM/Camera/IMG_1.jpg", "Pictures/Instagram/j.jpg", "Movies/k.mp4", "_Opruimen/3 Naar fotobibliotheek/l.jpg",
           "DCIM/Snapchat/m.mp4", "Pictures/Screenshots/n.png"]
    for r in weg + mee:
        telbestand(d, r)
    telbestand(d, "Android/media/com.whatsapp/WhatsApp/Media/WhatsApp Images/Private/.nomedia", b"")   # optie A (11 dec)
    namen = sorted(i["naam"] for i in Ophalen().proef(appmod.Ctx(cfg), lambda *x: None)["items"])
    assert namen == sorted(os.path.basename(r) for r in mee)


# 24. Op de echte telefoon gaf adb alleen de typecode (GP4BC). Toon de verkoopnaam als die er is.
def test_24_telefoon_verkoopnaam(neptel):
    from kern.telefoon import Telefoon
    adb, d = neptel
    zet_staat(d, "device", model="GP4BC", marketname="Pixel 9 Pro")
    t = Telefoon({"adb": adb, "telefoon_root": "/storage/emulated/0"})
    assert t.toestel()["model"] == "Pixel 9 Pro"
    zet_staat(d, "device", marketname="")
    assert Telefoon({"adb": adb, "telefoon_root": "/storage/emulated/0"}).toestel()["model"] == "GP4BC"


def test_twijfel_lijst_met_details_en_waarom(tmp_path):
    """15 dec: Nakijken toont beide foto's met datum, formaat en map, en de reden in gewone taal."""
    from PIL import Image
    from kern.bestanden import schrijf_json_atomair
    from datetime import datetime
    bib, tw = tmp_path / "bib", tmp_path / "tw"
    (bib / "2024").mkdir(parents=True); tw.mkdir()
    Image.new("RGB", (400, 300), (90, 90, 90)).save(bib / "2024" / "IMG_20241122_162100.jpg")
    Image.new("RGB", (200, 150), (90, 90, 90)).save(tw / "IMG-20241120-WA0018.jpg")
    schrijf_json_atomair(str(tw / "IMG-20241120-WA0018.jpg.twijfel.json"),
                         {"reden": "lijkt sterk op 2024/IMG_20241122_162100.jpg, maar de datum verschilt of is onbekend",
                          "lijkt_op": str(bib / "2024" / "IMG_20241122_162100.jpg")})
    cfg = {"twijfel": str(tw), "bibliotheek": str(bib), "exiftool": "exiftool"}
    [g] = twijfel.lijst(cfg, [], [])
    assert g["waarom"] == "Lijken sterk op elkaar, maar de datum verschilt: 20-11-2024 en 22-11-2024"
    assert (g["nieuw"]["breedte"], g["nieuw"]["hoogte"], g["nieuw"]["bron"]) == (200, 150, "WhatsApp")
    assert (g["oud"]["breedte"], g["oud"]["map"], g["oud"]["bron"]) == (400, "2024", "Camera")
    assert twijfel.waarom("lijkt op x (donkere foto, moeilijk te vergelijken)", None, None).startswith("Lijken op elkaar, maar het zijn donkere")
    assert twijfel.waarom("lijkt op x (niet zeker hetzelfde)", datetime(2024, 1, 1), None) == "Lijken op elkaar, maar het is niet zeker dat het dezelfde foto is"
