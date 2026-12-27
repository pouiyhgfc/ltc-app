"""Taak 7: eigen venster — opstartlogica (het venster zelf wordt op de laptop getest)."""
import importlib.machinery, importlib.util, json, os, socket, sys, urllib.request
from kern import venster

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def vrije_poort():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def laad_start():
    pad = os.path.join(HIER, "start.pyw")
    spec = importlib.util.spec_from_loader("start_ltc", importlib.machinery.SourceFileLoader("start_ltc", pad))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def test_al_open_vrije_poort():
    assert venster.al_open(vrije_poort()) is False


def test_breng_naar_voren_buiten_windows():
    if sys.platform != "win32":
        assert venster.breng_naar_voren("LTC-app") is False


def test_main_zonder_venster_start_server_en_herkent_zichzelf(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    start = laad_start()                                  # importeren start nog geen venster of server
    poort = vrije_poort()
    url, app, srv = start.main(["--demo", "--demo-map", str(tmp_path / "demo"), "--poort", str(poort), "--geen-venster"])
    try:
        assert url == f"http://127.0.0.1:{poort}/"
        assert "LTC-app" in urllib.request.urlopen(url, timeout=10).read().decode("utf-8")
        assert venster.al_open(poort) is True
    finally:
        srv.shutdown()


def test_icoon_bestaat():
    assert os.path.getsize(os.path.join(HIER, "static", "ltc.ico")) > 1000


def test_webview_aanwezig_op_windows():
    import pytest
    if sys.platform != "win32":
        pytest.skip("venster alleen op Windows")
    import webview                                         # pywebview uit vereisten.txt
    assert hasattr(webview, "create_window")


def test_sluiten_tijdens_actie_bevriest_niet():
    """Eindreview I6: de sluit-handler mag niet wachten (dat bevriest het venster); hij stopt en sluit later."""
    import threading, time
    start = laad_start()
    class Taken:
        fase = "uitvoeren"
        def status(self): return {"fase": self.fase}
        def stop(self): threading.Timer(0.3, lambda: setattr(self, "fase", "gestopt")).start()
    class App: taken = Taken()
    gesloten = threading.Event()
    t0 = time.time()
    assert start.bij_sluiten(App(), lambda: True, gesloten.set) is False      # nu niet sluiten ...
    assert time.time() - t0 < 0.2                                             # ... en direct terug
    assert gesloten.wait(5)                                                   # ... maar wel zodra gestopt
    App.taken.fase = "uitvoeren"
    assert start.bij_sluiten(App(), lambda: False, gesloten.set) is False     # "Nee": blijft open
    App.taken.fase = "klaar"
    assert start.bij_sluiten(App(), lambda: True, gesloten.set) is True       # niets bezig: gewoon sluiten


def test_icoon_en_taakbalk_veilig_buiten_windows(tmp_path):
    """16 dec: eigen icoon i.p.v. Python-logo. Buiten Windows (tests) doen de functies niets en gooien ze niet."""
    from kern import venster
    import os, sys
    assert os.path.exists(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "ltc.ico"))
    if sys.platform != "win32":
        assert venster.eigen_taakbalk_id() is False
        assert venster.taakbalk_op_venster(None, "x", "x", "x", "x") is None      # echte test: uitgave/installatietest.ps1


def test_taakbalk_id_overal_gelijk():
    """27 dec: venster, installer en installatietest moeten dezelfde identiteit gebruiken, anders krijg je twee knoppen."""
    import re
    from kern import venster
    lees = lambda *d: open(os.path.join(HIER, *d), encoding="utf-8-sig").read()
    fotos = re.search(r'TAAKBALK_ID = "(.+?)"', lees("kijken.pyw")).group(1)
    iss, proef = lees("uitgave", "ltc.iss"), lees("uitgave", "installatietest.ps1")
    for script, id_ in (("kijken.pyw", fotos), ("start.pyw", venster.TAAKBALK_ID)):
        regels = [r for r in iss.splitlines() if r.startswith("Name:") and script in r and "IconFilename" in r]
        assert len(regels) == 2 and all(f'AppUserModelID: "{id_}"' in r for r in regels)
        assert f'"{id_}"' in proef


def test_icoon_heeft_alle_maten():
    from PIL import Image
    import os
    ico = Image.open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "ltc.ico"))
    assert {(16, 16), (32, 32), (48, 48), (256, 256)} <= set(ico.info["sizes"])


def test_kijken_start_zonder_venster(tmp_path):
    """18 dec: kijkstand 'LTC Foto's' start met eigen startpagina."""
    import importlib.machinery, importlib.util, urllib.request
    pad = os.path.join(HIER, "kijken.pyw")
    spec = importlib.util.spec_from_loader("kijken_ltc", importlib.machinery.SourceFileLoader("kijken_ltc", pad))
    kijkstart = importlib.util.module_from_spec(spec); spec.loader.exec_module(kijkstart)
    url, app, srv = kijkstart.main(["--demo", "--demo-map", str(tmp_path / "d"), "--geen-venster", "--poort", "18910"])
    try:
        assert app.kijken is True
        assert "LTC Foto's" in urllib.request.urlopen(url).read().decode()
    finally:
        srv.shutdown(); srv.server_close()


def test_kijken_volscherm_via_venster():
    """19 dec: F/⛶ schakelt het pywebview-venster, niet de browser-fullscreen."""
    import importlib.machinery, importlib.util
    pad = os.path.join(HIER, "kijken.pyw")
    spec = importlib.util.spec_from_loader("kijken_ltc2", importlib.machinery.SourceFileLoader("kijken_ltc2", pad))
    k = importlib.util.module_from_spec(spec); spec.loader.exec_module(k)

    class Nep:
        n = 0
        def toggle_fullscreen(self):
            Nep.n += 1
    api = k.VensterApi(); api._venster = Nep()
    assert all(n.startswith("_") or callable(getattr(api, n)) for n in vars(api))   # pywebview mag geen objecten aflopen
    assert api.volscherm(True) is True and Nep.n == 1
    assert api.volscherm(True) is True and Nep.n == 1          # al aan: niet nog eens schakelen
    assert api.volscherm(False) is False and Nep.n == 2


def test_kijken_sluiten_maakt_bewerkingen_af(monkeypatch, tmp_path):
    """22 dec: het venster gaat dicht, maar de wachtrij wordt afgemaakt vóór de server stopt."""
    import importlib.machinery, importlib.util, sys, types
    import app as appmod
    from kern import bewerken, venster
    volgorde = []
    spec = importlib.util.spec_from_loader("kijken_ltc3", importlib.machinery.SourceFileLoader("kijken_ltc3", os.path.join(HIER, "kijken.pyw")))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

    class Srv:
        server_address = ("127.0.0.1", 1)
        def serve_forever(self): pass
        def shutdown(self): volgorde.append("stop")
        def server_close(self): pass
    monkeypatch.setitem(sys.modules, "webview", types.SimpleNamespace(create_window=lambda *a, **k: None, start=lambda **k: volgorde.append("dicht")))
    monkeypatch.setattr(appmod, "start", lambda *a, **k: (types.SimpleNamespace(), Srv()))
    monkeypatch.setattr("kern.config.laad_config", lambda p: {})
    monkeypatch.setattr("kern.uitvoer.kopieer_naar", lambda p: None)
    monkeypatch.setattr(venster, "al_open", lambda p: False)
    monkeypatch.setattr(venster, "eigen_taakbalk_id", lambda *a: None)
    monkeypatch.setattr(venster, "taakbalk_op_venster", lambda *a: None)
    monkeypatch.setattr(bewerken, "sluit_af", lambda s: volgorde.append("wacht") or True)
    m.main(["--log", str(tmp_path / "l.log")])
    assert volgorde == ["dicht", "wacht", "stop"]
