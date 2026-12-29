"""30 dec: laptop en telefoon controleren elkaar (kern/telefoonlijst.py)."""
import os, time
import pytest
import testdata
from conftest import telbestand, zet_staat
from kern import media, telefoonlijst as tl
from kern.telefoon import TelefoonFout
from test_vangnet import proef, uitvoeren

BIB = "Pictures/Fotobibliotheek/"


@pytest.fixture(autouse=True)
def snel(monkeypatch):
    monkeypatch.setattr(tl, "TUSSEN", 0.05)


def _foto(ctx, rel, *tags):
    p = os.path.join(ctx.cfg["bibliotheek"], *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    testdata.plaatje(sum(map(ord, rel))).save(p, quality=80)
    if tags:
        testdata.exif(p, *tags)
    return p


def _wacht(tb):
    eind = time.time() + 60
    while tb.status()["fase"] in ("uitvoeren", "nacontrole"):
        assert time.time() < eind
        time.sleep(0.05)
    return tb.status()


def _vul(ctx):
    _foto(ctx, "2026/Snapchat-1.jpg", "-DateTimeOriginal=2026:11:14 10:20:30", "-GPSLatitude=25.033", "-GPSLatitudeRef=N", "-GPSLongitude=121.5654", "-GPSLongitudeRef=E")
    _foto(ctx, "2026/2026-11 Reis/مدينة 台北.jpg", "-DateTimeOriginal=2026:11:15 08:00:00")
    _foto(ctx, "2026/zonder.jpg")


def _lijst(d):
    return open(os.path.join(d, "lijst"), encoding="utf-8").read().split("\n")


def test_na_export_krijgt_de_app_een_lijst(omgeving):
    ctx, d = omgeving
    zet_staat(d, "device", ltc_galerij=True)
    _vul(ctx)
    tb, s = proef(ctx)
    uitvoeren(tb, bevestigd=True)
    s = _wacht(tb)
    assert s["fase"] == "klaar" and "Android ziet alle 3" in s["melding"] and "LTC Galerij heeft alles, met 1 op de kaart" in s["melding"]
    r = {x.split("\t")[0]: x.split("\t")[1:] for x in _lijst(d)[1:-2]}
    g = lambda rel: str(os.path.getsize(os.path.join(ctx.cfg["bibliotheek"], *rel.split("/"))))
    assert r == {"2026/Snapchat-1.jpg": [g("2026/Snapchat-1.jpg"), "2026:11:14 10:20:30", "25.033000", "121.565400"],
                 "2026/2026-11 Reis/مدينة 台北.jpg": [g("2026/2026-11 Reis/مدينة 台北.jpg"), "2026:11:15 08:00:00", "", ""],
                 "2026/zonder.jpg": [g("2026/zonder.jpg"), "", "", ""]}
    assert _lijst(d)[0].split("\t")[2:] == ["3", "Pictures/Fotobibliotheek"]
    # daarna is er niets meer te doen
    tb, s = proef(ctx)
    assert s["items"] == []


def test_al_gelijk_maar_de_app_heeft_nog_geen_lijst(omgeving):
    """Zo is het na een update: alles staat er al, alleen de lijst moet er nog naartoe. Eerst een proef, dan pas sturen."""
    ctx, d = omgeving
    _vul(ctx)
    tb, _ = proef(ctx); uitvoeren(tb, bevestigd=True)
    s = _wacht(tb)
    assert s["fase"] == "klaar" and "Android ziet alle 3" in s["melding"] and "LTC Galerij" not in s["melding"]
    assert proef(ctx)[1]["items"] == []                                       # zonder de app: niets te doen
    zet_staat(d, "device", ltc_galerij=True)
    tb, s = proef(ctx)
    assert [i["uitkomst"] for i in s["items"]] == ["lijst doorgeven"] and not os.path.exists(os.path.join(d, "lijst"))
    uitvoeren(tb, bevestigd=True)
    s = _wacht(tb)
    assert s["fase"] == "klaar" and "LTC Galerij heeft alles" in s["melding"] and len(_lijst(d)) == 6
    # de app mist plekken: dan opnieuw aanbieden
    zet_staat(d, "device", plek_mist=1)
    assert [i["uitkomst"] for i in proef(ctx)[1]["items"]] == ["lijst doorgeven"]


def test_oude_versie_van_de_app_is_geen_fout(omgeving, monkeypatch):
    ctx, d = omgeving
    monkeypatch.setattr(tl.time, "sleep", lambda s: None)
    zet_staat(d, "device", ltc_galerij="oud")
    _vul(ctx)
    tb, _ = proef(ctx); uitvoeren(tb, bevestigd=True)
    s = _wacht(tb)
    assert s["fase"] == "klaar" and "LTC Galerij" not in s["melding"]


def test_android_ziet_niet_alles(omgeving):
    ctx, d = omgeving
    _vul(ctx)
    telbestand(d, BIB + "2026/2026-11 Reis/.nomedia", b"")                      # verbergt die map voor elke galerij
    tb, _ = proef(ctx); uitvoeren(tb, bevestigd=True)
    s = _wacht(tb)
    assert s["fase"] == "fout" and "Android laat 1 van de 3" in s["melding"] and "staan wel goed op je telefoon" in s["melding"]


def test_kabel_eruit_na_de_export(omgeving, monkeypatch):
    ctx, d = omgeving
    _vul(ctx)
    monkeypatch.setattr(tl, "android_ziet", lambda *a: (_ for _ in ()).throw(TelefoonFout("Geen telefoon gevonden.")))
    tb, _ = proef(ctx); uitvoeren(tb, bevestigd=True)
    s = _wacht(tb)
    assert s["fase"] == "klaar" and "Alles staat op je telefoon" in s["melding"]


def test_datum_van_video():
    assert tl._datum("a.mp4", {"CreateDate": "2026:12:18 06:30:00"}) == "2026-12-18T06:30:00Z"
    assert tl._datum("a.mp4", {"CreateDate": "2026:12:18 06:30:00", "CreationDate": "2026:12:18 14:30:00+08:00"}) == "2026-12-18T14:30:00+08:00"
    assert tl._datum("a.mp4", {"CreateDate": "0000:00:00 00:00:00"}) == "" and tl._datum("a.jpg", {}) == ""
