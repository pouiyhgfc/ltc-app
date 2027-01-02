"""31 dec: Sorteren en Trips bijwerken gaan in één klik; Terugdraaien zet precies die ronde terug zoals het was."""
import json, os, threading, time
import pytest
import testdata
import app as appmod
from kern import bibliotheek as bb, datumherstel, media
from kern.bestanden import lees_json, veilig_verplaatsen
from kern.config import STANDAARD
from test_kijk_api import get, post

REIS = {"naam": "Eiland", "van": "2026-11-06", "tot": "2026-11-12", "map": "2026/2026-11 Eiland", "tz": "Europe/Amsterdam"}


@pytest.fixture
def omg(tmp_path):
    c = {**STANDAARD, **testdata.cfg_voor(str(tmp_path)), "_pad": str(tmp_path / "config.json")}
    for k in ("bibliotheek", "import", "twijfel", "quarantaine", "werkmap"):
        os.makedirs(c[k], exist_ok=True)
    (tmp_path / "trips.json").write_text(json.dumps([REIS]), encoding="utf-8")
    a, srv = appmod.start(c, poort=18970, browser=False)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield a, f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown(); srv.server_close()


def foto(map_, naam, nr, *tags):
    p = os.path.join(map_, naam); os.makedirs(map_, exist_ok=True); testdata.plaatje(nr).save(p, quality=85)
    if tags:
        testdata.exif(p, *tags)
    os.utime(p, (1.7e9 + nr, 1.7e9 + nr))
    return p


def beeld(*mappen):
    """Alles wat er staat: pad -> (inhoud, tijd). Terugdraaien moet dit exact herstellen."""
    return {os.path.join(d, f): (media.sha(os.path.join(d, f)), int(os.path.getmtime(os.path.join(d, f)))) for m in mappen for d, _, fs in os.walk(m) for f in fs}


def draai(url, naam):
    r = post(url + f"/api/proef/{naam}", {"door": True}); assert r[0] == 200, r
    eind = time.time() + 60
    while time.time() < eind:
        t = json.loads(get(url + "/api/taak")[2])
        if t["fase"] in ("klaar", "fout", "gestopt", "geweigerd", "wacht"):
            return t
        time.sleep(0.05)
    raise AssertionError(t)


def import_vullen(c):
    foto(c["import"], "IMG_20261107_100000.jpg", 1, "-DateTimeOriginal=2026:11:07 10:00:00")
    foto(c["import"], "IMG-20261108-WA0001.jpg", 2)                                                      # krijgt een datum erin
    foto(os.path.join(c["import"], "map"), "IMG_20250301_120000.jpg", 3, "-DateTimeOriginal=2025:03:01 12:00:00")
    foto(os.path.join(c["bibliotheek"], "2026"), "IMG_20261107_100000.jpg", 9, "-DateTimeOriginal=2026:05:07 10:00:00")
    foto(os.path.join(c["bibliotheek"], "2025"), "dubbel.jpg", 4, "-DateTimeOriginal=2025:06:01 10:00:00"); foto(c["import"], "zelfde.jpg", 4, "-DateTimeOriginal=2025:06:01 10:00:00")
    foto(os.path.join(c["bibliotheek"], "2020"), "lijkt.jpg", 7, "-DateTimeOriginal=2020:01:01 10:00:00"); foto(c["import"], "twijfel.jpg", 7, "-DateTimeOriginal=2025:06:01 10:00:00")


def test_sorteren_in_een_klik_en_exact_terug(omg):
    a, url = omg; c = a.ctx.cfg; import_vullen(c)
    voor = beeld(c["import"], c["bibliotheek"], c["twijfel"])
    t = draai(url, "sorteren"); assert t["fase"] == "klaar", t
    assert {i["uitkomst"] for i in t["items"]} == {"sorteer", "quarantaine", "twijfel"} and t["samenvatting"]["datum erin zetten"] == 1      # alle soorten komen voor
    assert not [f for _, _, fs in os.walk(c["import"]) for f in fs]
    k = json.loads(get(url + "/api/terug/sorteren")[2]); assert k["n"] == 5
    r = post(url + "/api/bib/ongedaan", {"groep": k["groep"]})[1]; assert (r["teruggezet"], r["overgeslagen"]) == (5, 0)
    assert beeld(c["import"], c["bibliotheek"], c["twijfel"]) == voor                                    # inhoud, plek én tijd; geen briefjes of lege mappen over
    assert not os.path.isdir(os.path.join(c["bibliotheek"], "2026", "2026-11 Eiland")) and os.path.isdir(c["twijfel"])
    assert json.loads(get(url + "/api/terug/sorteren")[2]) is None
    assert draai(url, "sorteren")["fase"] == "klaar"                                                     # en opnieuw beginnen kan gewoon
    assert json.loads(get(url + "/api/terug/sorteren")[2])["n"] == 5


def test_trips_in_een_klik_en_exact_terug(omg):
    a, url = omg; c = a.ctx.cfg
    for i in range(120):                                                                                 # meer dan één keer tussendoor opslaan
        foto(os.path.join(c["bibliotheek"], "2026"), f"IMG_202611{6 + i % 7:02d}_10{i // 60:02d}{i % 60:02d}.jpg", i)
    foto(os.path.join(c["bibliotheek"], "2026", "2026-10 Zelf gemaakt"), "IMG_20261107_090000.jpg", 200)   # 2 jan: wat in een map staat, blijft daar
    voor = beeld(c["bibliotheek"])
    assert draai(url, "trips")["fase"] == "klaar" and os.listdir(os.path.join(c["bibliotheek"], "2026", "2026-10 Zelf gemaakt")) == ["IMG_20261107_090000.jpg"]
    alle = lees_json(os.path.join(c["werkmap"], bb.BATCHES)); assert len(alle) == 1 and len(alle[0]) == 120
    k = json.loads(get(url + "/api/terug/trips")[2])
    assert post(url + "/api/bib/ongedaan", {"groep": k["groep"]})[1]["teruggezet"] == 120 and beeld(c["bibliotheek"]) == voor
    assert draai(url, "trips")["fase"] == "klaar" and draai(url, "trips")["fase"] == "wacht"             # tweede keer: niets te doen, dus ook niets uitgevoerd


def test_trip_hernoemen_verhuist_de_map_en_kan_terug(omg):
    a, url = omg; c = a.ctx.cfg; bib = c["bibliotheek"]
    rij = lambda t, naam: {"naam": naam, "van": t["van"], "tot": t["tot"], "was": t["map"]}
    t = json.loads(get(url + "/api/trips")[2])[0]; anders = [rij(x, x["naam"]) for x in json.loads(get(url + "/api/trips")[2])[1:]]
    foto(os.path.join(bib, *t["map"].split("/"), "Van vriend"), "IMG_20250101_090000.jpg", 7)
    voor = beeld(bib)
    assert post(url + "/api/trips", [rij(t, "Andere naam"), *anders])[0] == 200 and beeld(bib) == voor       # opslaan verplaatst nog niets
    assert draai(url, "trips")["fase"] == "klaar"
    nieuw = next(x for x in json.loads(get(url + "/api/trips")[2]) if x["naam"] == "Andere naam")
    assert os.listdir(os.path.join(bib, *nieuw["map"].split("/"), "Van vriend")) == ["IMG_20250101_090000.jpg"]
    assert not os.path.exists(os.path.join(bib, *t["map"].split("/"))) and not any("was" in x for x in a.ctx.trips())
    k = json.loads(get(url + "/api/terug/trips")[2])
    assert post(url + "/api/bib/ongedaan", {"groep": k["groep"]})[1]["teruggezet"] == 1 and beeld(bib) == voor


def test_map_zelf_hernoemd_na_hernoemen_in_trips(omg):
    """Verse controle 2 jan: dan valt er niets te verhuizen, en een latere map met de oude naam blijft met rust."""
    a, url = omg; c = a.ctx.cfg; bib = c["bibliotheek"]
    lijst = json.loads(get(url + "/api/trips")[2]); t = lijst[0]
    foto(os.path.join(bib, *t["map"].split("/")), "IMG_20250101_090000.jpg", 7)
    assert post(url + "/api/trips", [{"naam": "Andere naam" if x is t else x["naam"], "van": x["van"], "tot": x["tot"], "was": x["map"]} for x in lijst])[0] == 200
    assert any("was" in x for x in a.ctx.trips())
    nieuw = next(x for x in json.loads(get(url + "/api/trips")[2]) if x["naam"] == "Andere naam")["map"]
    assert post(url + "/api/bib/hernoem", {"map": t["map"], "nieuw": nieuw.rsplit("/", 1)[1]})[0] == 200
    draai(url, "trips"); assert not any("was" in x for x in a.ctx.trips())
    foto(os.path.join(bib, *t["map"].split("/")), "IMG_20250102_090000.jpg", 8); voor = beeld(bib)
    draai(url, "trips"); assert beeld(bib) == voor


def test_ctrl_z_draait_niet_zomaar_een_hele_actie_terug(omg):
    a, url = omg; c = a.ctx.cfg; import_vullen(c); draai(url, "sorteren")
    r = post(url + "/api/bib/ongedaan", {})[1]
    assert r["teruggezet"] == 0 and r["vraag"].startswith("De laatste stap was Sorteren (5 bestanden,")
    assert post(url + "/api/bib/ongedaan", {"stap": r["stap"]})[1]["teruggezet"] == 5


def test_wat_je_later_veranderde_blijft_staan(omg):
    a, url = omg; c = a.ctx.cfg; import_vullen(c); draai(url, "sorteren")
    trip = os.path.join(c["bibliotheek"], "2026", "2026-11 Eiland")
    testdata.exif(os.path.join(trip, "IMG-20261108-WA0001.jpg"), "-XMP:City=Dorp"); nu = media.sha(os.path.join(trip, "IMG-20261108-WA0001.jpg"))      # zelf iets ingevuld
    veilig_verplaatsen(os.path.join(trip, "IMG_20261107_100000.jpg"), os.path.join(c["bibliotheek"], "Albums", "Mooi"))                                 # zelf verplaatst
    k = json.loads(get(url + "/api/terug/sorteren")[2]); assert k["n"] == 3
    r = post(url + "/api/bib/ongedaan", {"groep": k["groep"]})[1]; assert (r["teruggezet"], r["overgeslagen"]) == (3, 2)
    assert media.sha(os.path.join(trip, "IMG-20261108-WA0001.jpg")) == nu and os.path.exists(os.path.join(c["bibliotheek"], "Albums", "Mooi", "IMG_20261107_100000.jpg"))


def test_ook_na_een_fout_halverwege(omg, monkeypatch):
    a, url = omg; c = a.ctx.cfg; import_vullen(c); voor = beeld(c["import"], c["bibliotheek"], c["twijfel"])
    from kern import sorteren
    echt, n = sorteren.veilig_verplaatsen, []

    def stuk(*x, **k):
        n.append(1)
        if len(n) == 4:
            raise OSError("schijf vol")
        return echt(*x, **k)
    monkeypatch.setattr(sorteren, "veilig_verplaatsen", stuk)
    assert draai(url, "sorteren")["fase"] == "fout"
    k = json.loads(get(url + "/api/terug/sorteren")[2]); assert k["n"] == 3
    assert post(url + "/api/bib/ongedaan", {"groep": k["groep"]})[1]["teruggezet"] == 3 and beeld(c["import"], c["bibliotheek"], c["twijfel"]) == voor


def test_bestand_in_gebruik_houdt_de_rest_niet_tegen(omg, monkeypatch):
    a, url = omg; c = a.ctx.cfg; import_vullen(c); voor = beeld(c["import"], c["bibliotheek"], c["twijfel"]); draai(url, "sorteren")
    k = json.loads(get(url + "/api/terug/sorteren")[2]); echt = bb.veilig_verplaatsen
    for vast in ("Eiland", "Voor datumherstel", datumherstel.BACKUP):                                    # de foto zelf, en het bewaarde origineel
        with monkeypatch.context() as m:
            m.setattr(bb, "veilig_verplaatsen", lambda src, *x, **y: (_ for _ in ()).throw(PermissionError(src)) if vast in src and "WA0001" in src else echt(src, *x, **y))
            r = post(url + "/api/bib/ongedaan", {"groep": k["groep"]})[1]
        nog = json.loads(get(url + "/api/terug/sorteren")[2]); assert r.get("in_gebruik") == 1 and nog["n"] == 1 and nog["groep"] == k["groep"], (vast, r, nog)
        assert os.path.exists(os.path.join(c["bibliotheek"], "2026", "2026-11 Eiland", "IMG-20261108-WA0001.jpg"))
    assert post(url + "/api/bib/ongedaan", {"groep": k["groep"]})[1]["teruggezet"] == 1 and beeld(c["import"], c["bibliotheek"], c["twijfel"]) == voor


def test_zelfde_naam_andere_foto_krijgt_eigen_kopie(tmp_path):
    """WhatsApp-namen herhalen zich: het origineel van de tweede foto werd niet bewaard."""
    c = {**testdata.cfg_voor(str(tmp_path))}; bib = c["bibliotheek"]; shas = []
    for nr in (1, 2):
        p = foto(os.path.join(bib, "2026"), "IMG-20261108-WA0001.jpg", nr); shas.append(media.sha(p))
        assert datumherstel.zet_een(c, p, "2026-11-08 12:00:00", "Europe/Amsterdam")[0]
        os.rename(p, os.path.join(tmp_path, f"{nr}.jpg"))
    bewaard = {media.sha(os.path.join(d, f)) for d, _, fs in os.walk(c["quarantaine"]) for f in fs}
    assert set(shas) <= bewaard
