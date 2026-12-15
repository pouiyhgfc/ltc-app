"""Knop 'App herstarten': bewaker + kindproces met afsluitcode 3 (patroon van de Werkzeug-reloader)."""
import os, sys, threading
from kern import herstart
from test_api import server, post  # noqa: F401  (fixture hergebruiken)


def test_bewaker_start_opnieuw_bij_code_3(tmp_path):
    teller = tmp_path / "n.txt"
    script = tmp_path / "kind.py"
    script.write_text(
        "import os, sys\n"
        f"p = r'{teller}'\n"
        "n = int(open(p).read()) if os.path.exists(p) else 0\n"
        "open(p, 'w').write(str(n + 1))\n"
        "assert os.environ.get('LTC_KIND') == '1'\n"
        "sys.exit(3 if n == 0 else 0)\n")
    assert herstart.bewaak(str(script), []) == 0
    assert teller.read_text() == "2"                     # 1x herstart, daarna normaal gestopt


def test_bewaker_stopt_bij_andere_code(tmp_path):
    script = tmp_path / "kind.py"
    script.write_text("import sys; sys.exit(1)\n")
    assert herstart.bewaak(str(script), []) == 1


def test_herstart_zonder_bewaker_geweigerd(server, monkeypatch):
    base, app = server
    monkeypatch.delenv("LTC_KIND", raising=False)
    r = post(base, "/api/herstart")
    assert r["_code"] == 400 and "start" in r["fout"]


def test_herstart_met_bewaker(server, monkeypatch):
    base, app = server
    monkeypatch.setenv("LTC_KIND", "1")
    gesloten = threading.Event()
    monkeypatch.setattr(app, "sluit", gesloten.set)
    assert post(base, "/api/herstart").get("ok")
    assert gesloten.wait(3) and app.herstart is True
    app.herstart = False


def test_herstart_niet_tijdens_actie(server, monkeypatch):
    base, app = server
    monkeypatch.setenv("LTC_KIND", "1")
    monkeypatch.setattr(app.taken, "status", lambda: {"fase": "uitvoeren", "titel": "Datums herstellen"})
    r = post(base, "/api/herstart")
    assert r["_code"] == 409 and "Datums herstellen" in r["fout"]


def test_afgebroken_verbinding_geeft_geen_foutmelding(server, monkeypatch, capsys):
    """Browser laadt opnieuw terwijl een antwoord onderweg is (WinError 10053): stil negeren, geen traceback in het log."""
    from http.server import BaseHTTPRequestHandler
    base, app = server
    import app as appmod
    H = appmod.maak_handler(app)
    def weg(self):
        raise ConnectionAbortedError(10053, "verbinding verbroken")
    monkeypatch.setattr(BaseHTTPRequestHandler, "handle", weg)
    H.handle(H.__new__(H))                               # mag niet opnieuw gooien


def test_tweede_start_meldt_dat_app_al_draait(server, tmp_path):
    """Tweede start-bat terwijl de app al draait: melding en stoppen, niet stil naar een andere poort uitwijken."""
    import subprocess
    base, app = server
    poort = base.rsplit(":", 1)[1]
    hier = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run([sys.executable, os.path.join(hier, "app.py"), "--config", app.ctx.cfg["_pad"], "--geen-browser",
                        "--poort", poort], env=dict(os.environ, LTC_KIND="1"), capture_output=True, text=True, timeout=30)
    assert r.returncode == 0 and "draait al" in r.stderr, r.stderr
