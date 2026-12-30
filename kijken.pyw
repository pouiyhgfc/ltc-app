"""LTC Foto's (18 dec): kijkstand om door de Fotobibliotheek te kijken. Zelfde server als de LTC-app, maar alleen kijken.
Start via de snelkoppeling 'LTC Foto's' (pythonw.exe kijken.pyw). Opties: --demo, --config, --poort, --geen-venster."""
import argparse, os, sys, threading, traceback

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from kern import plek
GEGEVENS = plek.voorbereiden(HIER)                     # 25 dec: geïnstalleerd = instellingen buiten de programmamap
TITEL = "LTC Foto's"
POORT = 8766
TAAKBALK_ID = "LTC.Fotos.2"


class VensterApi:
    """19 dec: volledig scherm via het venster zelf (de browser-fullscreen werkt niet in pywebview)."""
    def __init__(self):
        self._venster = None                     # met _: pywebview loopt anders het hele venster-object af (crash)
        self._vol = False

    def volscherm(self, aan):
        if self._venster is not None and bool(aan) != self._vol:
            self._venster.toggle_fullscreen()
            self._vol = bool(aan)
        return self._vol


def main(argv=None):
    from kern import venster
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(GEGEVENS, "config.json"))
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--demo-map", default=os.path.join(HIER, "data_demo"))
    ap.add_argument("--poort", type=int, default=POORT)
    ap.add_argument("--log", default=os.path.join(GEGEVENS, "ltc-fotos.log"))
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
    if venster.al_open(a.poort):
        if not venster.breng_naar_voren(TITEL):
            venster.foutvenster("LTC Foto's draait al (misschien in de browser). Sluit die eerst.", TITEL)
        return None
    app, srv = appmod.start(cfg, a.poort, browser=False, kijken=True)
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    if a.geen_venster:
        app.sluit = srv.shutdown
        return url, app, srv
    import webview                                       # pywebview: WebView2 (zit in Windows 11)
    venster.eigen_taakbalk_id(TAAKBALK_ID)               # eigen knop in de taakbalk, los van de LTC-app
    api = VensterApi()
    app.sluit = lambda: api._venster.destroy()           # voor Bijwerken
    api._venster = webview.create_window(TITEL, url, width=1280, height=820, min_size=(560, 480), js_api=api)
    venster.taakbalk_op_venster(api._venster, TAAKBALK_ID, TITEL, os.path.abspath(__file__), os.path.join(HIER, "static", "ltc.ico"))
    webview.start(icon=os.path.join(HIER, "static", "ltc.ico"))
    from kern import bewerken
    from kern.bestanden import ACTIE
    klaar = bewerken.sluit_af(300)                    # 22 dec: eerst de laatste bewerkingen afmaken
    while not klaar and not ACTIE.vrij(cfg):          # 30 dec: de LTC-app verplaatst nog foto's; daarna is deze aan de beurt
        klaar = bewerken.sluit_af(300)
    if not klaar:
        print("Niet alle bewerkingen waren op tijd klaar; de originelen zijn ongewijzigd.")
    from kern import beeld
    beeld.sluit_alles()                               # 23 dec: inlezen stopt; gaat de volgende keer verder
    srv.shutdown()
    srv.server_close()
    return None


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        from kern import venster
        try:
            with open(os.path.join(GEGEVENS, "ltc-fotos.log"), "a", encoding="utf-8") as f:
                f.write(traceback.format_exc())
        except OSError:
            pass
        venster.foutvenster(f"LTC Foto's kon niet starten: {e}\n\nDetails staan in ltc-fotos.log.", TITEL)
