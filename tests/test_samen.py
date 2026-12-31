"""30 dec: LTC-app en LTC Foto's staan tegelijk open op dezelfde foto's. Ze mogen elkaar niet in de weg zitten en moeten hetzelfde antwoord geven."""
import json, os, subprocess, sys, threading, time
import pytest
import testdata
import app as appmod
from kern import bewerken, bibliotheek, datumcheck, media, render, sorteren, tripsbijwerken, zoeken
from kern.bestanden import ACTIE, SLOT, Bezet, lees_json, schrijf_json_atomair, veilig_verplaatsen, waar_naartoe
from kern.config import STANDAARD
from kern.taken import Actie
from test_kijk_api import get, post, q

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REIS = {"naam": "Eiland", "van": "2026-11-06", "tot": "2026-11-12", "map": "2026/2026-11 Eiland"}


@pytest.fixture
def cfg(tmp_path):
    c = {**STANDAARD, **testdata.cfg_voor(str(tmp_path)), "_pad": str(tmp_path / "config.json")}
    for k in ("bibliotheek", "import", "twijfel", "quarantaine", "werkmap"):
        os.makedirs(c[k], exist_ok=True)
    return c


@pytest.fixture
def apps(cfg):
    """Beide apps op dezelfde mappen, elk met een eigen server."""
    servers = []

    def start(kijken):
        a, srv = appmod.start(dict(cfg), poort=18950, browser=False, kijken=kijken)
        threading.Thread(target=srv.serve_forever, daemon=True).start(); servers.append(srv)
        return f"http://127.0.0.1:{srv.server_address[1]}", a
    yield start
    for s in servers:
        s.shutdown(); s.server_close()


def foto(cfg, rel, nr=1, tags=()):
    p = os.path.join(cfg["bibliotheek"], *rel.split("/")); os.makedirs(os.path.dirname(p), exist_ok=True)
    testdata.plaatje(nr).save(p, quality=85)
    if tags:
        testdata.exif(p, *tags)
    return p


def ander_programma(cfg, code):
    """Echt een tweede proces, zoals de twee apps op de laptop."""
    script = ("import json, sys, time; sys.path.insert(0, %r)\nfrom kern.bestanden import ACTIE, SLOT\nfrom kern import bibliotheek\ncfg = json.loads(%r)\n" % (HIER, json.dumps(cfg))) + code
    return subprocess.Popen([sys.executable, "-c", script], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)


def houd_vast(cfg, naam):
    p = ander_programma(cfg, f"with {naam}(cfg):\n    print('vast', flush=True); time.sleep(60)\n")
    assert p.stdout.readline().strip() == "vast"
    return p


def test_slot_geldt_tussen_twee_programmas_en_komt_vrij_na_een_crash(cfg):
    p = houd_vast(cfg, "ACTIE")
    try:
        assert not ACTIE.vrij(cfg) and SLOT.vrij(cfg)
        with pytest.raises(Bezet):
            with ACTIE(cfg, 0.2):
                pass
    finally:
        p.kill(); p.wait()
    assert ACTIE.vrij(cfg)                                     # omgevallen app: niets blijft hangen
    with SLOT(cfg), SLOT(cfg):                                 # in elkaar mag, en daarna is hij echt vrij
        assert SLOT.vrij(cfg)
    k = ander_programma(cfg, "print(SLOT.vrij(cfg))"); assert k.communicate(timeout=20)[0].strip() == "True"


def test_foto_s_weggooien_wacht_op_een_actie_in_de_andere_app(cfg, apps):
    p = foto(cfg, "2026/a.jpg"); url, _ = apps(True)
    ander = houd_vast(cfg, "ACTIE")
    try:
        for adres, body in (("/api/bib/weggooien", {"paden": [p]}), ("/api/bib/ongedaan", {}), ("/api/kijk/auto/start", {"werk": []})):
            code, r = post(url + adres, body)
            assert code == 409 and "LTC-app is nog bezig" in r["fout"], (adres, code, r)
        assert os.path.exists(p)
    finally:
        ander.kill(); ander.wait()
    assert post(url + "/api/bib/weggooien", {"paden": [p]})[0] == 200 and not os.path.exists(p)


def test_nieuwe_actieknoppen_wachten_ook(cfg, apps):
    """Toewijzen aan een trip en een nieuwe versie installeren: nooit terwijl het andere venster bezig is."""
    p = foto(cfg, "2026/a.jpg"); url, _ = apps(False)
    ander = houd_vast(cfg, "ACTIE")
    try:
        for adres, body in (("/api/toewijzen", {"bestanden": [p], "trip": "2026"}), ("/api/versie/installeer", {})):
            code, r = post(url + adres, body); assert code == 409, (adres, code, r)
    finally:
        ander.kill(); ander.wait()


def test_actie_begint_pas_als_terugzetten_in_het_andere_venster_klaar_is(cfg, apps):
    _, a = apps(False); gezien = {}

    class Proef(Actie):
        naam, titel = "x", "X"

        def uitvoeren(self, ctx, plan, vg, stop):
            gezien.update(slot=SLOT.vrij(cfg), actie=ander_programma(cfg, "print(ACTIE.vrij(cfg))").communicate(timeout=20)[0].strip())
            return {"gedaan": []}

        def nacontrole(self, ctx, plan, res):
            return []
    p = ander_programma(cfg, "with SLOT(cfg):\n    print('vast', flush=True); time.sleep(1.2)\n"); p.stdout.readline()
    t0 = time.monotonic(); a.taken.taak = a.taken._nieuw(Proef(), "uitvoeren"); a.taken._uitvoeren(Proef(), {"items": []})
    assert time.monotonic() - t0 > 0.9 and a.taken.taak["fase"] == "klaar"
    assert gezien == {"slot": True, "actie": "False"}                                                              # bewerkingen opslaan kan tijdens een actie


@pytest.mark.parametrize("wat", ["bewerken", "gegevens", "toewijzen"])
def test_wacht_op_het_andere_programma(cfg, apps, wat):
    from kern import metadata
    p = foto(cfg, "2026/a.jpg", 1, ["-DateTimeOriginal=2026:05:01 10:00:00"]); url, a = apps(False)
    plan = metadata.proef(a.ctx.cfg, [], [p], "2026-05-02", None, None, "", "") if wat == "gegevens" else None
    doe = {"bewerken": lambda: bewerken.opslaan(cfg, p, {"contrast": 0.3}, a.ctx.log), "gegevens": lambda: metadata.uitvoeren(a.ctx.cfg, plan, a.ctx.log),
           "toewijzen": lambda: post(url + "/api/toewijzen", {"bestanden": [p], "trip": "2027"})}[wat]
    klaar, voor = [], media.sha(p)
    ander = houd_vast(cfg, "SLOT")
    try:
        t = threading.Thread(target=lambda: (doe(), klaar.append(1))); t.start(); t.join(2.5)
        assert not klaar and os.path.exists(p) and media.sha(p) == voor, "schreef terwijl het andere programma met de bibliotheek bezig was"
    finally:
        ander.kill(); ander.wait()
    t.join(30); assert klaar


@pytest.mark.parametrize("wanneer", ["in_de_rij", "tijdens", "vlak_ervoor"])
@pytest.mark.parametrize("ext", ["jpg", "heic"])
def test_bewerking_volgt_een_foto_die_net_verplaatst_wordt(cfg, monkeypatch, wanneer, ext):
    if ext == "heic":
        import pillow_heif; pillow_heif.register_heif_opener()
    p = os.path.join(cfg["bibliotheek"], "2026", "a." + ext); os.makedirs(os.path.dirname(p)); testdata.plaatje(1).save(p); voor = media.sha(p)
    log, doel = os.path.join(cfg["werkmap"], "verplaatsingen.tsv"), os.path.join(cfg["bibliotheek"], "2026", "2026-11 Eiland")
    over = [1]

    def verplaats_eerst(module, naam):                         # de andere app is net op dit moment aan deze foto toe
        echt = getattr(module, naam)

        def nu(*a, **k):
            if over:
                over.pop(); veilig_verplaatsen(p, doel, log)
            return echt(*a, **k)
        monkeypatch.setattr(module, naam, nu)
    verplaats_eerst(*{"in_de_rij": (bewerken, "volg"), "tijdens": (render, "maak"), "vlak_ervoor": (bewerken, "voeg_versie_toe")}[wanneer])
    bewerken.zet_in_rij(cfg, p, {"contrast": 0.3}, log); assert bewerken.wacht_klaar(60)
    stand = bewerken.stand(); nieuw = os.path.join(doel, "a.jpg")
    assert os.path.normpath(stand["klaar"][-1]["oud"]) == os.path.normpath(p) and os.path.samefile(stand["klaar"][-1]["pad"], nieuw), stand
    assert [f for f in os.listdir(os.path.dirname(p)) if f.startswith("a")] == [] and os.listdir(doel) == ["a.jpg"]    # geen tweede versie
    assert media.sha(nieuw) != voor and bewerken.zoek(cfg, nieuw)["recept"]["contrast"] == 0.3
    assert bibliotheek.ongedaan(cfg, None)["teruggezet"] == 1 and media.sha(os.path.join(doel, "a." + ext)) == voor     # en Ctrl+Z werkt daar ook


def test_oude_verplaatsing_telt_niet(cfg):
    log = os.path.join(cfg["werkmap"], "verplaatsingen.tsv"); p = foto(cfg, "2026/a.jpg")
    b = veilig_verplaatsen(p, os.path.join(cfg["bibliotheek"], "2025"), log)
    c = veilig_verplaatsen(b, os.path.join(cfg["bibliotheek"], "2024"), log)
    assert waar_naartoe(log, p, time.time() - 60) == c and waar_naartoe(log, p, time.time() + 60) is None and waar_naartoe(None, p, 0) is None


def test_wachtende_bewerking_annuleren_kan_ook_tijdens_een_actie(cfg, apps, monkeypatch):
    p = foto(cfg, "2026/a.jpg"); url, a = apps(True)
    monkeypatch.setattr(bewerken, "_start_draad", lambda: None)
    draad, bewerken._DRAAD[0] = bewerken._DRAAD[0], None
    monkeypatch.setattr(bewerken, "_werk_een", lambda: time.sleep(0.05) or False)                                   # een draad van een eerdere test pakt hem niet
    bewerken.zet_in_rij(a.ctx.cfg, p, {"contrast": 0.3}, a.ctx.log)
    ander = houd_vast(cfg, "ACTIE")
    try:
        assert os.path.normpath(post(url + "/api/bib/ongedaan", {})[1].get("geannuleerd") or "") == os.path.normpath(p)
    finally:
        ander.kill(); ander.wait(); bewerken._DRAAD[0] = draad


def test_ongedaan_lijst_verliest_niets_met_twee_programmas(cfg):
    code = "print('klaar', flush=True); sys.stdin.readline()\nfor i in range(20): bibliotheek._bewaar_batch(cfg, [{'van': '%s' + str(i), 'naar': 'x'}])\n"
    ps = [ander_programma(cfg, code % n) for n in "ab"]
    for p in ps:
        p.stdout.readline()
    for p in ps:
        p.stdin.write("start\n"); p.stdin.flush()                                                                  # echt tegelijk
    assert [p.wait(timeout=60) for p in ps] == [0, 0]
    alle = lees_json(os.path.join(cfg["werkmap"], bibliotheek.BATCHES))
    assert sorted(b[0]["van"] for b in alle) == sorted(n + str(i) for n in "ab" for i in range(20))


def test_ctrl_z_vraagt_eerst_als_de_stap_uit_de_andere_app_komt(cfg, apps):
    p = foto(cfg, "2026/a.jpg"); app_url, _ = apps(False); foto_url, _ = apps(True); assert app_url != foto_url      # Windows: nooit samen op één adres
    assert post(app_url + "/api/bib/weggooien", {"paden": [p]})[1]["gedaan"] == 1
    r = post(foto_url + "/api/bib/ongedaan", {})[1]
    assert r["teruggezet"] == 0 and "de LTC-app (1 bestand," in r["vraag"] and not os.path.exists(p)
    assert "vraag" in post(foto_url + "/api/bib/ongedaan", {"stap": r["stap"] - 5})[1] and not os.path.exists(p)     # antwoord op een andere vraag telt niet
    assert post(foto_url + "/api/bib/ongedaan", {"stap": r["stap"]})[1]["teruggezet"] == 1 and os.path.exists(p)
    assert post(app_url + "/api/bib/weggooien", {"paden": [p]})[1]["gedaan"] == 1
    assert post(app_url + "/api/bib/ongedaan", {})[1]["teruggezet"] == 1                                               # eigen stap: gewoon terug


def test_ltc_fotos_openen_zet_een_lopende_actie_niet_op_onderbroken(cfg, apps):
    pad = os.path.join(cfg["werkmap"], "taken", "20261230-1.json"); os.makedirs(os.path.dirname(pad))
    schrijf_json_atomair(pad, {"id": "20261230-1", "fase": "nacontrole", "titel": "Naar telefoon"})
    apps(True); assert lees_json(pad)["fase"] == "nacontrole"
    apps(False); assert lees_json(pad)["fase"] == "onderbroken"


def test_zelfde_dag_in_elk_scherm(cfg, apps, tmp_path):
    """Video zonder plek, 's avonds laat in wereldtijd: ter plekke is dat al de volgende dag, de eerste dag van de reis."""
    (tmp_path / "trips.json").write_text(json.dumps([{**REIS, "tz": "Europe/Amsterdam"}]), encoding="utf-8")
    (tmp_path / "trips_voorstel_2026-12-11.json").write_text(json.dumps([{**REIS, "van": "2026-11-01", "tz": "Asia/Tokyo"}]), encoding="utf-8")
    p = os.path.join(cfg["bibliotheek"], "2026", "2026-11 Eiland", "Snapchat-1.mp4"); os.makedirs(os.path.dirname(p))
    testdata.video(p, utc="2026-11-05T18:30:00Z")
    url, a = apps(False); ctx = a.ctx
    assert not tripsbijwerken.maak_plan(ctx.cfg, ctx.trips(), ctx.tijdzone_trips())["items"]                         # Trips bijwerken: staat goed
    assert not a.acties["datums"].proef(ctx, lambda *x: None)["items"]                                              # Datums controleren: ook
    assert [d["dag"] for d in json.loads(get(url + "/api/bib/map?rel=" + q("2026/2026-11 Eiland"))[2])["dagen"]] == ["2026-11-06"]
    r = json.loads(get(url + "/api/zoek?q=" + q("6 november 2026"))[2]); assert "Snapchat-1.mp4" in json.dumps(r), r    # Zoeken
    foto(cfg, "2026/nieuw.jpg", 3, ["-DateTimeOriginal=2026:12:24 10:00:00"])
    assert sorted(json.loads(get(url + "/api/bib/dagen")[2])) == ["2026-11-06", "2026-12-24"]                        # kalender, ook wat er net bij kwam
    for m in ("import", "twijfel"):
        testdata.video(os.path.join(cfg[m], "Snapchat-2.mp4"), utc="2026-11-05T18:40:00Z")
    assert sorteren.maak_plan(ctx.cfg, ctx.trips(), tz_trips=ctx.tijdzone_trips())["items"][0]["trip"] == REIS["map"]    # Sorteren
    assert json.loads(get(url + "/api/twijfel")[2])[0]["voorstel"] == REIS["map"]                                   # Nakijken


def test_toewijzen_bewaart_het_origineel_en_zegt_het_als_iets_niet_lukt(cfg, tmp_path):
    trips = [{**REIS, "tz": "Asia/Tokyo"}]
    v = os.path.join(cfg["bibliotheek"], "2026", "clip.mp4"); os.makedirs(os.path.dirname(v)); testdata.video(v)
    avi = os.path.join(cfg["bibliotheek"], "2026", "oud.avi"); open(avi, "wb").write(b"x" * 100)
    los = os.path.join(cfg["import"], "los.jpg"); testdata.plaatje(5).save(los)
    gedaan, fouten = datumcheck.toewijzen(cfg, trips, [v, avi, los], REIS["map"], "laatste_dag", None)
    assert len(gedaan) == 1 and set(fouten) == {avi, los} and os.path.exists(avi) and os.path.exists(los)           # niet half: blijft staan
    d, _ = media.datum(gedaan[0], media.meta_van(media.exif(cfg["exiftool"], gedaan), gedaan[0]), trips)
    assert d.strftime("%Y-%m-%d %H:%M") == "2026-11-12 12:00"
    assert any("clip.mp4" in fs for _, _, fs in os.walk(cfg["quarantaine"]))                                        # origineel is terug te halen


def test_webp_krijgt_een_datum(cfg):
    p = os.path.join(cfg["bibliotheek"], "2026", "IMG_20260929_120000.webp"); os.makedirs(os.path.dirname(p)); testdata.plaatje(3).save(p)
    plan = datumcheck.controleer(cfg, []); assert plan["items"][0]["categorie"] == "auto_meta"
    r = datumcheck.voer_auto_uit(cfg, plan, lambda *a: None, threading.Event(), None)
    assert len(r["gedaan"]) == 1 and not r["fouten"] and not datumcheck.controleer(cfg, [])["items"]


def test_kapot_zoekbestand_houdt_miniaturen_niet_tegen(cfg, apps, monkeypatch):
    foto(cfg, "2026/a.jpg"); _, a = apps(False)
    with open(os.path.join(cfg["werkmap"], "zoek.sqlite"), "wb") as f:
        f.write(b"kapot" * 999)
    monkeypatch.setattr(appmod, "MIN_PAUZE", 0); appmod._LAATST_GEVRAAGD[0] = 0
    appmod._opwarmen(a, threading.Event()); assert len(os.listdir(os.path.join(cfg["werkmap"], "thumbs"))) == 1


def test_albums_en_whatsapp_overal_hetzelfde(cfg):
    foto(cfg, "albums/Mooi/IMG_20250301_120000.jpg")
    assert not datumcheck.controleer(cfg, [])["items"]
    assert media.is_whatsapp("img-20260101-wa0001.jpg") and not media.is_whatsapp("2026-wandeling.jpg")


def test_sorteren_onthoudt_geen_oude_datum(cfg):
    a = foto(cfg, "2025/een.jpg", 7, ["-DateTimeOriginal=2020:01:01 10:00:00"])
    b = os.path.join(cfg["import"], "twee.jpg"); testdata.plaatje(7).resize((640, 480)).save(b, quality=80); testdata.exif(b, "-DateTimeOriginal=2025:06:01 10:00:00")
    assert sorteren.maak_plan(cfg, [])["items"][0]["uitkomst"] == "twijfel"
    testdata.exif(a, "-DateTimeOriginal=2025:06:01 10:00:00")
    assert sorteren.maak_plan(cfg, [])["items"][0]["uitkomst"] == "quarantaine"


def test_miniatuur_blijft_na_verplaatsen_en_klopt_na_bewerken(cfg, apps):
    p = foto(cfg, "2026/a.jpg"); url, _ = apps(False)
    code, kop, _ = get(url + "/api/thumb?pad=" + q(p)); assert code == 200
    assert get(url + "/api/thumb?pad=" + q(p), {"If-None-Match": kop["ETag"]})[0] == 304
    n = len(os.listdir(os.path.join(cfg["werkmap"], "thumbs")))
    nieuw = veilig_verplaatsen(p, os.path.join(cfg["bibliotheek"], "2026", "Reis"))
    assert get(url + "/api/thumb?pad=" + q(nieuw), {"If-None-Match": kop["ETag"]})[0] == 304
    assert len(os.listdir(os.path.join(cfg["werkmap"], "thumbs"))) == n                                             # niet opnieuw gemaakt
    testdata.plaatje(9).save(nieuw, quality=70)                                                                     # bewerkt in de andere app
    assert get(url + "/api/thumb?pad=" + q(nieuw), {"If-None-Match": kop["ETag"]})[0] == 200


def test_oude_miniatuur_wordt_hergebruikt(cfg):
    import hashlib
    p = foto(cfg, "2026/a.jpg"); st = os.stat(p); d = os.path.join(cfg["werkmap"], "thumbs"); os.makedirs(d)
    oud = os.path.join(d, hashlib.sha1(f"{p}|{st.st_size}|{st.st_mtime}|320".encode()).hexdigest() + ".jpg"); open(oud, "wb").write(b"oud")
    t = appmod._thumb_pad(cfg, p)[2]
    assert t != oud and open(t, "rb").read() == b"oud" and not os.path.exists(oud)


def test_andere_trips_betekent_niet_alles_opnieuw_lezen(cfg):
    foto(cfg, "2026/a.jpg", 1, ["-DateTimeOriginal=2026:05:01 10:00:00", "-Make=Merk", "-Model=Een"])
    zoeken.bijwerken(cfg, []); assert zoeken.extra(cfg, rust=False) == 1
    zoeken.bijwerken(cfg, [{**REIS, "tz": "Asia/Tokyo"}])
    assert zoeken.extra(cfg, rust=False) == 0                                                                       # toestel en plaats zijn er nog
