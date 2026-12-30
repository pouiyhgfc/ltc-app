"""25 dec: geïnstalleerde app (instellingen apart), eerste keer, en bijwerken vanuit de app."""
import hashlib, io, json, os, time
import pytest
from kern import plek, nieuwe_versie as nv, bibliotheek
from kern.config import laad_config


@pytest.fixture
def geinstalleerd(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("HOME", str(tmp_path / "thuis")); monkeypatch.setenv("USERPROFILE", str(tmp_path / "thuis"))
    monkeypatch.setenv("PATH", os.environ["PATH"])
    hier = tmp_path / "programma"; hier.mkdir(); (hier / "VERSIE").write_text("1.2.0")
    nv._STAND.update(bezig=False, deel=0, fout=None)
    return str(hier)


def test_uit_git_blijft_alles_naast_de_code(tmp_path):
    assert plek.versie(str(tmp_path)) is None and plek.voorbereiden(str(tmp_path)) == str(tmp_path)
    assert os.listdir(tmp_path) == []


def test_eerste_keer_en_bijwerken_houdt_instellingen(geinstalleerd, tmp_path):
    fotos = tmp_path / "Foto's"; fotos.mkdir()
    pad = plek.maak_config(geinstalleerd, str(fotos))
    c = laad_config(pad)
    assert c["bibliotheek"] == str(fotos) and geinstalleerd not in c["werkmap"]
    assert all(os.path.isdir(c[k]) for k in ("import", "twijfel", "quarantaine", "werkmap"))
    voor = open(pad).read()
    plek.maak_config(geinstalleerd, "ergens anders"); plek.voorbereiden(geinstalleerd)
    assert open(pad).read() == voor


def _uitgave(v, data=b"x"):
    return {"versie": v, "tekst": "", "url": "https://github.com/pouiyhgfc/ltc-app/releases/download/v/LTC-Setup.exe",
            "som": hashlib.sha256(data).hexdigest(), "mb": 90}


def test_nieuwere_versie_hooguit_een_keer_per_dag(geinstalleerd, tmp_path, monkeypatch):
    n = []
    monkeypatch.setattr(nv, "_haal", lambda: n.append(1) or _uitgave("1.10.0"))
    t = time.time()
    assert nv.kijk(geinstalleerd, str(tmp_path), t)["nieuw"]["versie"] == "1.10.0"      # 1.10 is nieuwer dan 1.2
    nv.kijk(geinstalleerd, str(tmp_path), t + 3600); assert len(n) == 1
    nv.kijk(geinstalleerd, str(tmp_path), t + 90000); assert len(n) == 2


@pytest.mark.parametrize("v", ["1.2.0", "1.1.9"])
def test_zelfde_of_ouder_meldt_niets(geinstalleerd, tmp_path, monkeypatch, v):
    monkeypatch.setattr(nv, "_haal", lambda: _uitgave(v))
    assert nv.kijk(geinstalleerd, str(tmp_path))["nieuw"] is None
    with pytest.raises(ValueError): nv.installeer(geinstalleerd, str(tmp_path), "app", lambda: None)


def test_geen_internet_en_uit_git_geven_geen_fout(geinstalleerd, tmp_path, monkeypatch):
    def stuk(): raise OSError("geen internet")
    monkeypatch.setattr(nv, "_haal", stuk)
    assert nv.kijk(geinstalleerd, str(tmp_path))["nieuw"] is None
    assert nv.kijk(str(tmp_path), str(tmp_path)) ["versie"] is None


@pytest.mark.parametrize("goed", [True, False])
def test_installeert_alleen_met_kloppende_controlesom(geinstalleerd, tmp_path, monkeypatch, goed):
    data, gestart, dicht = b"installer", [], []
    monkeypatch.setattr(nv, "_haal", lambda: _uitgave("2.0.0", data if goed else b"anders"))
    nv.kijk(geinstalleerd, str(tmp_path))
    class R(io.BytesIO): headers = {"Content-Length": str(len(data))}
    monkeypatch.setattr(nv.urllib.request, "urlopen", lambda *a, **k: R(data))
    monkeypatch.setattr(nv.subprocess, "Popen", lambda a, **k: gestart.append(a))
    nv.installeer(geinstalleerd, str(tmp_path), "fotos", lambda: dicht.append(1))
    for _ in range(100):
        if not nv._STAND["bezig"]: break
        time.sleep(0.05)
    assert bool(gestart) == bool(dicht) == goed
    assert ("/START=fotos" in gestart[0]) if goed else "Er is niets veranderd" in nv._STAND["fout"]


def test_losse_fotos_in_de_hoofdmap(tmp_path):
    (tmp_path / "a.jpg").write_bytes(b"x"); (tmp_path / "2025").mkdir()
    assert {"rel": ".", "n": 1} in bibliotheek.boom(str(tmp_path))
    for f in (lambda: bibliotheek.map_weggooien({"bibliotheek": str(tmp_path), "quarantaine": str(tmp_path / "q"), "werkmap": str(tmp_path / "data")}, ".", None),):
        with pytest.raises(ValueError): f()
    assert (tmp_path / "a.jpg").exists()
