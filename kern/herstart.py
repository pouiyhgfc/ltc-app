"""Knop 'App herstarten'. Patroon van de reloader van Werkzeug/Flask (werkzeug/_reloader.py, BSD-3; alleen het idee):
een bewaker start de app als kindproces; stopt het kind met afsluitcode 3, dan start de bewaker het meteen opnieuw.
Zo laadt alle Python-code vers, zonder dat Idries een bat-bestand hoeft te starten (ook op afstand)."""
import os, subprocess, sys

CODE = 3
ENV = "LTC_KIND"


def is_kind():
    """Draait dit proces onder een bewaker? Alleen dan kan herstarten."""
    return os.environ.get(ENV) == "1"


def bewaak(script, argv):
    """In de bewaker: start het kind steeds opnieuw zolang het met CODE stopt. Geeft de laatste afsluitcode."""
    env = dict(os.environ, **{ENV: "1"})
    while True:
        p = subprocess.Popen([sys.executable, script, *argv], env=env)
        try:
            r = p.wait()
        except KeyboardInterrupt:                        # Ctrl+C gaat ook naar het kind: wacht tot dat netjes stopt
            r = p.wait()
        if r != CODE:
            return r
        print("LTC-app wordt herstart…", flush=True)
