"""Kijkstand-server: eigen startpagina, alleen kijken, Range voor video's, alleen de bibliotheek."""
import json, os, shutil, threading, urllib.error, urllib.request
import pytest
from PIL import Image
import app as appmod
from kern import kijken

HIER = os.path.dirname(os.path.abspath(__file__))


@pytest.fixture
def server(tmp_path):
    bib, werk = tmp_path / "bib", tmp_path / "werk"
    (bib / "2026").mkdir(parents=True); werk.mkdir()
    cfg = {"bibliotheek": str(bib), "werkmap": str(werk), "import": str(tmp_path / "imp"), "twijfel": str(tmp_path / "tw"),
           "quarantaine": str(tmp_path / "q"), "poort": 0, "_pad": str(tmp_path / "config.json")}
    for k in ("import", "twijfel", "quarantaine"):
        os.makedirs(cfg[k])
    kijken._OMZET.clear()
    gestart = []

    def maak(kijkstand=True):
        a, srv = appmod.start(_vul_cfg(cfg), poort=18930, browser=False, kijken=kijkstand)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        gestart.append(srv)
        return f"http://127.0.0.1:{srv.server_address[1]}", a
    yield cfg, maak
    for s in gestart:
        s.shutdown(); s.server_close()


def _vul_cfg(cfg):
    from kern.config import STANDAARD
    c = dict(STANDAARD); c.update(cfg)
    return c


def get(url, headers=None):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers or {})) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def post(url, data):
    req = urllib.request.Request(url, data=json.dumps(data).encode(), headers={"Content-Type": "application/json", "X-Fotobeheer": "1"}, method="POST")
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def q(pad):
    return urllib.request.quote(pad)


def test_kijkstand_startpagina(server):
    _, maak = server
    url, _ = maak(True)
    assert "LTC Foto's" in get(url + "/")[2].decode()
    url2, _ = maak(False)
    assert "LTC Foto's" not in get(url2 + "/")[2].decode()


def test_kijkstand_weigert_acties(server):
    _, maak = server
    url, _ = maak(True)
    code, js = post(url + "/api/uitvoeren", {"plan_id": "x"})
    assert code == 403 and js["fout"] == "alleen kijken"


def test_range_206_en_416(server):
    cfg, maak = server
    p = os.path.join(cfg["bibliotheek"], "2026", "v.mp4"); shutil.copy(os.path.join(HIER, "sjabloon.mp4"), p)
    n = os.path.getsize(p)
    url, _ = maak(True)
    u = url + "/api/kijk/bestand?pad=" + q(p)
    code, h, b = get(u)
    assert code == 200 and len(b) == n and h["Accept-Ranges"] == "bytes" and h["Content-Type"] == "video/mp4"
    code, h, b = get(u, {"Range": "bytes=0-9"})
    assert code == 206 and len(b) == 10 and h["Content-Range"] == f"bytes 0-9/{n}"
    code, h, b = get(u, {"Range": "bytes=5-"})
    assert code == 206 and len(b) == n - 5
    code, h, b = get(u, {"Range": f"bytes={n}-"})
    assert code == 416 and h["Content-Range"] == f"bytes */{n}"


def test_pad_buiten_bibliotheek_403(server, tmp_path):
    cfg, maak = server
    geheim = tmp_path / "geheim.jpg"; Image.new("RGB", (4, 4)).save(geheim)
    link = os.path.join(cfg["bibliotheek"], "2026", "link.jpg")
    os.symlink(geheim, link)
    url, _ = maak(True)
    for p in (os.path.join(cfg["bibliotheek"], "..", "geheim.jpg"), link):
        assert get(url + "/api/kijk/bestand?pad=" + q(p))[0] == 403
        assert get(url + "/api/kijk/video?pad=" + q(p))[0] == 403
        assert post(url + "/api/kijk/omzetten", {"pad": p})[0] == 403
        assert post(url + "/api/kijk/verkenner", {"pad": p})[0] == 403


def test_heic_als_jpeg(server):
    pytest.importorskip("pillow_heif")
    cfg, maak = server
    p = os.path.join(cfg["bibliotheek"], "2026", "b.heic")
    Image.new("RGB", (64, 48)).save(p, format="HEIF")
    url, _ = maak(True)
    code, h, b = get(url + "/api/kijk/bestand?pad=" + q(p))
    assert code == 200 and h["Content-Type"] == "image/jpeg" and b[:2] == b"\xff\xd8"


def test_video_status_en_omzetten(server, monkeypatch):
    cfg, maak = server
    p = os.path.join(cfg["bibliotheek"], "2026", "v.mp4"); shutil.copy(os.path.join(HIER, "sjabloon.mp4"), p)
    url, _ = maak(True)
    code, js = 200, json.loads(get(url + "/api/kijk/video?pad=" + q(p))[2])
    assert js == {"codec": "h264", "omzet": {"fase": "geen", "procent": 0}}
    monkeypatch.setattr(kijken, "start_omzetten", lambda c, pad: {"fase": "bezig", "procent": 0})
    assert post(url + "/api/kijk/omzetten", {"pad": p}) == (200, {"omzet": {"fase": "bezig", "procent": 0}})


def test_geen_opwarmen_in_kijkstand(server, monkeypatch):
    _, maak = server
    monkeypatch.delenv("LTC_GEEN_OPWARMEN", raising=False)
    tel = []
    monkeypatch.setattr(appmod, "_opwarmen", lambda app, stop: tel.append(1))
    maak(True)
    assert tel == []


def test_kijkstand_weggooien_en_terugzetten(server):
    """19 dec: in LTC Foto's mag weggooien (naar quarantaine) en Ctrl+Z; andere acties blijven dicht."""
    cfg, maak = server
    p = os.path.join(cfg["bibliotheek"], "2026", "a.jpg"); Image.new("RGB", (8, 8)).save(p)
    url, _ = maak(True)
    code, js = post(url + "/api/bib/weggooien", {"paden": [p]})
    assert code == 200 and js["gedaan"] == 1 and not os.path.exists(p)
    assert os.path.exists(os.path.join(cfg["quarantaine"], "Weggegooid", "2026", "a.jpg"))
    code, js = post(url + "/api/bib/ongedaan", {})
    assert code == 200 and js["teruggezet"] == 1 and os.path.exists(p)
    code, js = post(url + "/api/bib/verplaats", {"paden": [p], "nieuw": {"ouder": "2026", "naam": "Strand"}})      # 30 dec: in een map zetten mag ook
    assert code == 200 and js["map"] == "2026/Strand" and not os.path.exists(p)
    assert post(url + "/api/bib/ongedaan", {})[1]["teruggezet"] == 1 and os.path.exists(p)
    assert post(url + "/api/bib/hernoem", {"map": "2026", "naam": "x"})[0] == 403
    code, js = post(url + "/api/bib/map/weggooien", {"map": "2026"})              # 19 dec: map weggooien mag ook
    assert code == 200 and js["gedaan"] == 1 and not os.path.exists(os.path.dirname(p))
    assert post(url + "/api/bib/ongedaan", {})[1]["teruggezet"] == 1 and os.path.exists(p)
    assert post(url + "/api/bib/metadata/uitvoeren", {})[0] == 403


def test_miniatuur_en_bestand_mogen_in_cache(server):
    cfg, maak = server
    p = os.path.join(cfg["bibliotheek"], "2026", "a.jpg"); Image.new("RGB", (8, 8)).save(p)
    url, _ = maak(True)
    assert "max-age" in get(url + "/api/thumb?pad=" + q(p))[1].get("Cache-Control", "")
    assert "max-age" in get(url + "/api/kijk/bestand?pad=" + q(p))[1].get("Cache-Control", "")


# ---- 22 dec: bewerkmodus ----

def _bewerk_server(server):
    from kern import bewerken as bw
    cfg, maak = server
    bw._RIJ.clear(); bw._KLAAR.clear(); bw._FOUTEN.clear(); bw._HERNOEMD.clear()
    p = os.path.join(cfg["bibliotheek"], "2026", "a.jpg"); Image.new("RGB", (2400, 1200), (100, 100, 100)).save(p)
    return bw, cfg, maak(True)[0], p


def test_bewerk_opslaan_direct_en_bron_vanaf_origineel(server, monkeypatch):
    import io, time
    from kern import render
    bw, cfg, url, p = _bewerk_server(server)
    echt = render.maak
    monkeypatch.setattr(render, "maak", lambda *a: (time.sleep(1), echt(*a)))
    b = url + "/api/kijk/bewerk/"
    r = json.loads(get(b + "recept?pad=" + q(p))[2])
    assert r["soort"] == "foto" and r["kan_terug"] is False and r["recept"]["belichting"] == 0
    t = time.time()
    assert post(b + "opslaan", {"pad": p, "recept": {"belichting": 1}}) == (200, {"ok": True}) and time.time() - t < 0.3
    assert json.loads(get(b + "stand")[2])["wacht"] == 1 and json.loads(get(b + "recept?pad=" + q(p))[2])["recept"]["belichting"] == 1
    assert bw.wacht_klaar(60)
    s = json.loads(get(b + "stand")[2])
    assert s["klaar"][-1]["pad"] == p and not s["fouten"]
    with Image.open(p) as im:
        assert abs(im.getpixel((9, 9))[0] - 200) <= 2
    code, h, data = get(b + "bron?pad=" + q(p))
    im = Image.open(io.BytesIO(data))
    assert code == 200 and h["Content-Type"] == "image/jpeg" and im.size == (1600, 800) and abs(im.getpixel((9, 9))[0] - 100) <= 2
    assert post(b + "herstel", {"pad": p})[1] == {"pad": p}
    assert post(url + "/api/bib/ongedaan", {})[1]["teruggezet"] == 1 and bw.zoek(cfg, p)["recept"]


def test_bewerk_ongedaan_en_weggooien_met_wachtrij(server, monkeypatch):
    import time
    from kern import render
    bw, cfg, url, p = _bewerk_server(server)
    p2 = p.replace("a.jpg", "b.jpg"); shutil.copy(p, p2)
    echt = render.maak
    monkeypatch.setattr(render, "maak", lambda *a: (time.sleep(0.6), echt(*a)))
    for x in (p, p2):
        post(url + "/api/kijk/bewerk/opslaan", {"pad": x, "recept": {"belichting": 1}}); time.sleep(0.2)
    assert post(url + "/api/bib/ongedaan", {})[1]["geannuleerd"] == p2
    assert post(url + "/api/bib/weggooien", {"paden": [p]})[1]["gedaan"] == 1        # wacht eerst op het opslaan
    assert not os.path.exists(p) and not bw.stand()["fouten"] and bw.stand()["wacht"] == 0


def test_bewerk_weigert(server, tmp_path):
    _, cfg, url, p = _bewerk_server(server)
    geheim = tmp_path / "geheim.jpg"; Image.new("RGB", (4, 4)).save(geheim)
    for r in ("recept", "bron", "knip"):
        assert get(f"{url}/api/kijk/bewerk/{r}?pad=" + q(str(geheim)))[0] == 403
    for r in ("opslaan", "herstel", "frame"):
        assert post(f"{url}/api/kijk/bewerk/{r}", {"pad": str(geheim), "recept": {}, "t": 1})[0] == 403
    code, js = post(url + "/api/kijk/bewerk/opslaan", {"pad": p, "recept": {"raar": 1}})
    assert code == 400 and "recept" in js["fout"]
    x = os.path.join(cfg["bibliotheek"], "2026", "x.mkv"); open(x, "wb").write(b"x")
    assert get(url + "/api/kijk/bewerk/recept?pad=" + q(x))[0] == 400


def test_bewerk_video_knip_en_frame(server):
    _, cfg, url, p = _bewerk_server(server)
    v = os.path.join(cfg["bibliotheek"], "2026", "v.mp4"); shutil.copy(os.path.join(HIER, "sjabloon.mp4"), v)
    b = url + "/api/kijk/bewerk/"
    assert json.loads(get(b + "recept?pad=" + q(v))[2])["soort"] == "video"
    assert json.loads(get(b + "knip?t=0.1&pad=" + q(v))[2]) == {"t": 0.0}
    assert get(b + "bron?pad=" + q(v), {"Range": "bytes=0-9"})[0] == 206
    code, js = post(b + "frame", {"pad": v, "t": 0})
    assert code == 200 and os.path.exists(js["pad"])


def test_stream_houdt_bestand_niet_vast(server):
    """22 dec: een video die openstaat moet op Windows te vervangen zijn; tijdens het wachten staat het bestand dus niet open."""
    import socket, time
    cfg, maak = server
    p = os.path.join(cfg["bibliotheek"], "2026", "groot.mp4"); open(p, "wb").write(b"x" * 60_000_000)
    url, _ = maak(True)
    s = socket.create_connection(("127.0.0.1", int(url.rsplit(":", 1)[1])))
    s.sendall(f"GET /api/kijk/bestand?pad={q(p)} HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n".encode())
    s.recv(1000); time.sleep(0.5)                                           # speler leest niet verder: server wacht
    if os.path.isdir("/proc/self/fd"):
        assert p not in [os.path.realpath(f"/proc/self/fd/{f}") for f in os.listdir("/proc/self/fd")]
    os.replace(p, p + ".oud"); s.close()
    assert len(get(url + "/api/kijk/bestand?pad=" + q(p + ".oud"))[2]) == 60_000_000 if os.path.exists(p + ".oud") else True


def test_zonder_datum(server, tmp_path):
    """Icoontjes in de editor: alleen een datum in het bestand zelf telt, niet die uit de naam; buiten de bibliotheek komt niets terug."""
    import testdata
    cfg, maak = server
    d = os.path.join(cfg["bibliotheek"], "2026")
    met, zonder, buiten = os.path.join(d, "a.jpg"), os.path.join(d, "IMG_20260102_101500.jpg"), str(tmp_path / "buiten.jpg")
    for p in (met, zonder, buiten):
        Image.new("RGB", (40, 30)).save(p)
    testdata.exif(met, "-DateTimeOriginal=2026:01:02 10:15:00")
    basis, _ = maak()

    def vraag(body):
        r = urllib.request.Request(basis + "/api/kijk/zonder_datum", json.dumps(body).encode(), {"X-Fotobeheer": "1", "Content-Type": "application/json"})
        return json.loads(urllib.request.urlopen(r).read())["paden"]
    assert vraag({"paden": [met, zonder, buiten, os.path.join(d, "weg.jpg"), 3]}) == [zonder]
    from kern import bibliotheek                               # 31 dec: de mapinhoud zegt hetzelfde, zonder extra vraag
    assert {it["pad"]: it["datum"] for g in bibliotheek.inhoud(cfg, "2026", [])["dagen"] for it in g["items"] if it["pad"] in (met, zonder)} == {met: True, zonder: False}
    assert vraag({}) == []
