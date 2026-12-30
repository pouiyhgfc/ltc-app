import json, os, time, threading, urllib.request, urllib.error, pytest
import demo
from kern.config import laad_config


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    root = str(tmp_path_factory.mktemp("api"))
    cfgpad = demo.maak_demo(os.path.join(root, "d"), opnieuw=True)
    import app as appmod
    a, srv = appmod.start(laad_config(cfgpad), poort=18765, browser=False)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", a
    srv.shutdown()


def get(base, pad):
    return json.load(urllib.request.urlopen(base + pad, timeout=30))


def post(base, pad, data=None, kop=True):
    req = urllib.request.Request(base + pad, data=json.dumps(data or {}).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **({"X-Fotobeheer": "1"} if kop else {})})
    try:
        return json.load(urllib.request.urlopen(req, timeout=30))
    except urllib.error.HTTPError as e:
        return {"_code": e.code, **json.load(e)}


def doorloop(base, actie, t=120):
    r = post(base, f"/api/proef/{actie}")
    assert "id" in r, r
    eind = time.time() + t
    while True:
        s = get(base, "/api/taak")
        if s["fase"] in ("wacht", "fout", "geweigerd"):
            break
        assert time.time() < eind
        time.sleep(0.1)
    assert s["fase"] == "wacht", s.get("melding")
    bevestig = bool((s.get("waarschuwing") or {}).get("bevestig"))       # 17 dec: waarschuwing eerst bevestigen
    if bevestig:
        assert post(base, "/api/uitvoeren", {"plan_id": s["plan_id"]})["_code"] == 400
    assert post(base, "/api/uitvoeren", {"plan_id": s["plan_id"], "bevestigd": bevestig}).get("ok")
    while True:
        s = get(base, "/api/taak")
        if s["fase"] in ("klaar", "fout", "gestopt"):
            return s
        assert time.time() < eind
        time.sleep(0.1)


def test_volledige_ronde(server):
    base, a = server
    st = get(base, "/api/status")
    lamp = {l["id"]: l for l in st["lampjes"]}
    assert lamp["telefoon"]["kleur"] == "groen" and lamp["import"]["aantal"] > 0
    assert st["volgende"]["actie"] == "sorteren"
    s = doorloop(base, "sorteren"); assert s["fase"] == "klaar", s["melding"]
    s = doorloop(base, "ophalen"); assert s["fase"] == "klaar" and s["samenvatting"]["nieuw"] == 6, s
    s = doorloop(base, "sorteren"); assert s["fase"] == "klaar"
    s = doorloop(base, "dagmappen"); assert s["fase"] == "klaar" and s["samenvatting"]["dagmappen"] == 1
    s = doorloop(base, "datums"); assert s["fase"] == "klaar", s["melding"]
    d = get(base, "/api/datums")
    assert d["samenvatting"]["voorstel"] >= 1 and d["samenvatting"]["handmatig"] >= 1
    hand = [i for i in d["items"] if i["categorie"] == "handmatig"][0]
    r = post(base, "/api/toewijzen", {"bestanden": [hand["bestand"]], "trip": "2026/2026-09 Maleisië (Kuching)", "datum_modus": "laatste_dag"})
    assert r["gedaan"] == 1
    tw = get(base, "/api/twijfel"); assert tw
    r = post(base, "/api/twijfel", {"naam": tw[0]["naam"], "keuze": "dubbel"}); assert "naar" in r
    s = doorloop(base, "vernieuwen"); assert s["fase"] == "klaar", s["melding"]     # vangnet: eerst vernieuwen
    s = doorloop(base, "bijwerken"); assert s["fase"] == "klaar", s["melding"]
    s = doorloop(base, "backup"); assert s["fase"] == "klaar", s["melding"]
    lamp = {l["id"]: l for l in get(base, "/api/status")["lampjes"]}
    assert lamp["backup"]["kleur"] == "groen" and lamp["import"]["aantal"] == 0
    assert len(get(base, "/api/logboek")) >= 7


def test_beveiliging(server):
    base, a = server
    assert post(base, "/api/proef/sorteren", kop=False)["_code"] == 403
    try:
        urllib.request.urlopen(base + "/api/thumb?pad=" + urllib.request.quote("/etc/passwd"))
        assert False
    except urllib.error.HTTPError as e:
        assert e.code == 403
    r = post(base, "/api/toewijzen", {"bestanden": ["/etc/passwd"], "trip": None})
    assert r["_code"] == 400
    r = post(base, "/api/twijfel", {"naam": "../../etc/passwd", "keuze": "bibliotheek", "map": "2026"})
    assert r["_code"] == 400
    r = post(base, "/api/trips", [{"van": "2026-01-05", "tot": "2026-01-01", "map": "2026/x"}])
    assert r["_code"] == 400 and "na" in r["fout"]


def test_telefoon_eruit_tijdens_ophalen(server):
    base, a = server
    nd = os.environ["NEP_ADB_DIR"]
    tel = os.path.join(nd, "telefoon", "DCIM", "Camera")
    for i in range(3):
        open(os.path.join(tel, f"IMG_20261205_1{i}0000.jpg"), "wb").write(os.urandom(5000))
    st = json.load(open(os.path.join(nd, "state.json")))
    st.update(breek_na=st.get("pulls", 0) + 1)
    json.dump(st, open(os.path.join(nd, "state.json"), "w"))
    s = doorloop(base, "ophalen")
    assert s["fase"] == "fout" and "Verbinding" in s["melding"] and "niets gewist" in s["melding"]
    imp = a.ctx.cfg["import"]
    assert len([f for f in os.listdir(imp) if f.endswith(".jpg")]) == 1      # alleen het eerste, compleet
    st = json.load(open(os.path.join(nd, "state.json"))); st["breek_na"] = None
    json.dump(st, open(os.path.join(nd, "state.json"), "w"))
    s = doorloop(base, "ophalen")
    assert s["fase"] == "klaar" and s["samenvatting"]["nieuw"] == 2


def test_overzicht_route(server):
    base, a = server
    o = get(base, "/api/overzicht")
    assert {"telefoon", "nieuw", "naar_telefoon", "telefoon_veranderd", "bezig"} <= set(o)


def test_bibliotheek_routes(server):
    base, a = server
    boom = get(base, "/api/bib/boom")
    kuching = [x for x in boom if x["rel"].endswith("Maleisië (Kuching)")][0]["rel"]
    m = get(base, "/api/bib/map?rel=" + urllib.request.quote(kuching))
    eerste = m["dagen"][0]["items"][0]["pad"]
    assert post(base, "/api/bib/verplaats", {"paden": [eerste], "doel": "2025"}) == {"gedaan": 1, "overgeslagen": 0, "map": "2025"}
    assert post(base, "/api/bib/ongedaan")["teruggezet"] == 1
    assert post(base, "/api/bib/verplaats", {"paden": [eerste], "doel": "../x"})["_code"] == 400
    r = urllib.request.urlopen(base + "/api/thumb?pad=" + urllib.request.quote(eerste), timeout=30)
    assert r.headers["Content-Type"] == "image/jpeg"


def test_bib_metadata_proef_uitvoeren_ongedaan(server):
    base, a = server
    boom = get(base, "/api/bib/boom")
    kuching = [x for x in boom if x["rel"].endswith("Maleisië (Kuching)")][0]["rel"]
    m = get(base, "/api/bib/map?rel=" + urllib.request.quote(kuching))
    pad = m["dagen"][0]["items"][0]["pad"]
    assert post(base, "/api/bib/metadata/uitvoeren")["_code"] == 400            # zonder proef
    r = post(base, "/api/bib/metadata/proef", {"paden": [pad]})
    assert r["_code"] == 400 and r["fout"]                                      # zonder datum of plek
    plan = post(base, "/api/bib/metadata/proef", {"paden": [pad], "datum": "2024-05-06", "tijd": "10:30"})
    assert len(plan["items"]) == 1 and plan["items"][0]["nieuw"] == "2024-05-06 10:30" and plan["melding"]
    r = post(base, "/api/bib/metadata/uitvoeren")
    assert r["gedaan"] == 1 and not r["fouten"]
    assert post(base, "/api/bib/metadata/uitvoeren")["_code"] == 400            # plan is verbruikt
    assert post(base, "/api/bib/ongedaan")["teruggezet"] == 1


def test_bibliotheek_wacht_op_lopende_actie(server, monkeypatch):
    base, a = server
    monkeypatch.setattr(a.taken, "status", lambda: {"fase": "uitvoeren", "titel": "Sorteren"})
    r = post(base, "/api/bib/verplaats", {"paden": [], "doel": "2025"})
    assert r["_code"] == 409 and "Sorteren" in r["fout"]


def test_trips_api_naam_van_tot(server):
    """16 dec: het Trips-scherm stuurt alleen naam, van, tot; de map volgt; foto_s = aantal in die map."""
    base, a = server
    from kern import trips as tripsmod
    oud = tripsmod.laad(a.ctx.trips_pad)
    try:
        assert post(base, "/api/trips", [{"naam": "a/b", "van": "2026-11-14", "tot": "2026-11-22"}])["_code"] == 400
        r = post(base, "/api/trips", [{"naam": "Noorwegen", "van": "2026-11-14", "tot": "2026-11-22"}])
        assert r.get("ok"), r
        assert get(base, "/api/trips") == [{"naam": "Noorwegen", "van": "2026-11-14", "tot": "2026-11-22", "map": "2026/2026-11 Noorwegen", "foto_s": 0}]
    finally:
        tripsmod.bewaar(a.ctx.trips_pad, oud)                      # demo-trips (ook geneste mappen) exact terug


def test_bib_hernoem_en_samenvoegen_routes(server, monkeypatch):
    base, a = server
    bib = a.ctx.cfg["bibliotheek"]
    os.makedirs(os.path.join(bib, "Albums"), exist_ok=True)
    m_a = os.path.join(bib, "2026", "_TestMapA")
    m_b = os.path.join(bib, "2026", "_TestMapB")
    os.makedirs(m_a, exist_ok=True)
    os.makedirs(m_b, exist_ok=True)
    open(os.path.join(m_a, "f1.jpg"), "wb").write(b"data-a")
    open(os.path.join(m_b, "f1.jpg"), "wb").write(b"data-b")
    open(os.path.join(m_b, "f2.jpg"), "wb").write(b"data-b2")
    try:
        r1 = post(base, "/api/bib/hernoem", {"map": "2026/_TestMapA", "nieuw": "_TestMapA2"})
        assert r1["van"] == "2026/_TestMapA" and r1["naar"] == "2026/_TestMapA2" and r1["gedaan"] == 1
        r2 = post(base, "/api/bib/samenvoegen", {"bron": "2026/_TestMapA2", "doel": "2026/_TestMapB"})
        assert r2["van"] == "2026/_TestMapA2" and r2["naar"] == "2026/_TestMapB" and r2["gedaan"] == 1
        assert post(base, "/api/bib/ongedaan")["teruggezet"] == 1
        assert post(base, "/api/bib/ongedaan")["teruggezet"] == 1
        assert os.path.exists(os.path.join(m_a, "f1.jpg"))

        assert post(base, "/api/bib/hernoem", {"map": "Albums", "nieuw": "Anders"})["_code"] == 400
        assert post(base, "/api/bib/samenvoegen", {"bron": "../x", "doel": "2025"})["_code"] == 400

        monkeypatch.setattr(a.taken, "status", lambda: {"fase": "uitvoeren", "titel": "Sorteren"})
        assert post(base, "/api/bib/hernoem", {"map": "2026/_TestMapA", "nieuw": "_TestX"})["_code"] == 409
        assert post(base, "/api/bib/samenvoegen", {"bron": "2026/_TestMapA", "doel": "2026/_TestMapB"})["_code"] == 409
    finally:
        import shutil
        for m in (m_a, m_b, os.path.join(bib, "2026", "_TestMapA2")):
            shutil.rmtree(m, ignore_errors=True)


def test_quarantaine_routes(server, monkeypatch):
    import subprocess
    base, a = server
    d = get(base, "/api/quarantaine")
    assert {"map", "bestaat", "totaal_bestanden", "totaal_bytes", "mappen"} <= set(d)
    assert post(base, "/api/quarantaine/open", {"rel": "../buiten"})["_code"] == 400

    geopend = []
    monkeypatch.setattr(subprocess, "Popen", lambda args, **kw: geopend.append(args))
    monkeypatch.setattr(os, "startfile", lambda pad: geopend.append([pad]), raising=False)
    r = post(base, "/api/quarantaine/open", {"rel": ""})
    assert r.get("ok") is True and len(geopend) == 1


