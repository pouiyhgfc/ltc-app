"""Zelftest: werkt de Python-pakketten bij (vereisten.txt), draait alle tests en schrijft
alles ook naar zelftest.log. pytest draait als apart proces, zodat het logboek volledig is
(pytest vervangt op Windows anders zelf het schermkanaal en dan mist het logboek alles)."""
import os, subprocess, sys
HIER = os.path.dirname(os.path.abspath(__file__))
os.chdir(HIER)


def draai(cmd, log):
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    for regel in iter(p.stdout.readline, b""):
        tekst = regel.decode("utf-8", "replace")
        sys.stdout.write(tekst); sys.stdout.flush()
        log.write(tekst); log.flush()
    return p.wait()


with open(os.path.join(HIER, "zelftest.log"), "w", encoding="utf-8") as log:
    log.write(f"Zelftest {sys.version.split()[0]} {sys.platform}\n"); log.flush()
    print("Pakketten controleren...", flush=True)
    draai([sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", "vereisten.txt"], log)
    print("Tests draaien...", flush=True)
    code = draai([sys.executable, "-m", "pytest", "-q", "-rfE", "--color=no", "-p", "no:faulthandler"], log)
sys.exit(code)
