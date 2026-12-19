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
    assert post(url + "/api/bib/verplaats", {"paden": [p], "doel": "2025"})[0] == 403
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
