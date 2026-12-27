"""LTC-app: opent de app in een eigen venster (geen browser, geen zwart venster).
Start via de snelkoppeling (pythonw.exe start.pyw). Opties: --demo, --config, --poort, --geen-venster."""
import argparse, os, sys, threading, time, traceback

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from kern import plek
GEGEVENS = plek.voorbereiden(HIER)                     # 25 dec: geïnstalleerd = instellingen buiten de programmamap
TITEL = "LTC-app"
BEZIG = ("controleren", "proef", "uitvoeren", "nacontrole")


def main(argv=None):
    from kern import venster
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(GEGEVENS, "config.json"))
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--demo-map", default=os.path.join(HIER, "data_demo"))
    ap.add_argument("--poort", type=int)
    ap.add_argument("--log", default=os.path.join(GEGEVENS, "ltc-app.log"))
    ap.add_argument("--geen-venster", action="store_true", help="alleen de server (voor tests)")
    a = ap.parse_args(argv)
    from kern.uitvoer import kopieer_naar
    if not a.geen_venster:
        if sys.stdout is None:                           # pythonw heeft geen scherm: alles naar het logbestand
            sys.stdout = sys.stderr = open(os.devnull, "w")
        kopieer_naar(a.log)
    import app as appmod
    from kern.config import laad_config
    if a.demo:
        from demo import maak_demo
        a.config = maak_demo(a.demo_map)
    cfg = laad_config(a.config)
    poort = a.poort or cfg["poort"]
    if venster.al_open(poort):
        if not venster.breng_naar_voren(TITEL):
            venster.foutvenster("De LTC-app of de demo draait al (misschien in de browser). Sluit die eerst.")
        return None
    app, srv = appmod.start(cfg, poort, browser=False)
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    if a.geen_venster:
        app.sluit = srv.shutdown
        return url, app, srv
    toon_venster(url, app)
    srv.shutdown()
    srv.server_close()                                   # poort vrijgeven vóór het nieuwe kind start
    from kern import herstart
    return herstart.CODE if app.herstart else None


def bij_sluiten(app, bevestig, sluit_later):
    """Sluit-handler die nooit wacht (wachten zou het venster laten bevriezen). Geeft True = nu sluiten.
    Loopt er een actie: vragen; bij ja stoppen (gebeurt tussen twee bestanden) en daarna vanzelf sluiten."""
    if (app.taken.status() or {}).get("fase") not in BEZIG:
        return True
    if not bevestig():
        return False
    app.taken.stop()

    def wacht_en_sluit():
        while (app.taken.status() or {}).get("fase") in BEZIG:
            time.sleep(0.3)
        sluit_later()
    threading.Thread(target=wacht_en_sluit, daemon=True).start()
    return False


def toon_venster(url, app):
    import webview                                       # pywebview: gebruikt WebView2 (zit in Windows 11)
    from kern import venster
    venster.eigen_taakbalk_id()                          # 16 dec: eigen icoon in de taakbalk, niet dat van Python
    # min_size klein genoeg voor een half scherm (Windows-snap) naast een ander venster
    w = webview.create_window(TITEL, url, width=1280, height=820, min_size=(560, 480))
    venster.taakbalk_op_venster(w, venster.TAAKBALK_ID, TITEL, os.path.abspath(__file__), os.path.join(HIER, "static", "ltc.ico"))
    klaar = {"sluiten": False}

    def sluit_later():
        klaar["sluiten"] = True
        w.destroy()

    def sluiten():
        if klaar["sluiten"]:
            return True
        ok = bij_sluiten(app, lambda: w.create_confirmation_dialog(TITEL, "Er loopt nog een actie. Stoppen en sluiten?"), sluit_later)
        if not ok and (app.taken.status() or {}).get("fase") in BEZIG:
            threading.Thread(target=lambda: w.set_title(f"{TITEL} – bezig met stoppen…"), daemon=True).start()
        return ok

    def herstart_venster():                              # knop 'App herstarten': venster dicht zonder vragen
        klaar["sluiten"] = True
        w.destroy()
    app.sluit = herstart_venster
    w.events.closing += sluiten
    # icon=: pywebview 6 (WinForms) zet anders het icoon van pythonw.exe (Python-logo); zie webview/platforms/winforms.py
    webview.start(icon=os.path.join(HIER, "static", "ltc.ico"))


if __name__ == "__main__":
    from kern import herstart
    if not herstart.is_kind():                           # bewaker: start de app als kind en herstart op verzoek
        sys.exit(herstart.bewaak(os.path.abspath(__file__), sys.argv[1:]))
    try:
        if main() == herstart.CODE:
            sys.exit(herstart.CODE)
    except Exception as e:
        from kern import venster
        try:
            with open(os.path.join(GEGEVENS, "ltc-app.log"), "a", encoding="utf-8") as f:
                f.write(traceback.format_exc())
        except OSError:
            pass
        venster.foutvenster(f"De LTC-app kon niet starten: {e}\n\nDetails staan in ltc-app.log.")
