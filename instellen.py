"""Wordt door LTC-Setup.exe gestart, na het kopiëren (25 dec).
  --map MAP   de fotomap die je in de installer koos (alleen de eerste keer; bestaande instellingen blijven)
  --adb       adb van Google ophalen, nodig om met een Android-telefoon te praten. Mag niet meegeleverd worden, wel opgehaald."""
import argparse, io, os, sys, urllib.request, zipfile

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from kern import plek

ADB = "https://dl.google.com/android/repository/platform-tools-latest-windows.zip"


def haal_adb(doel):
    if os.path.exists(os.path.join(doel, "platform-tools", "adb.exe")):
        return
    with urllib.request.urlopen(ADB, timeout=60) as r:
        z = zipfile.ZipFile(io.BytesIO(r.read()))
    for n in z.namelist():
        if os.path.isabs(n) or ".." in n.split("/"):
            raise ValueError("onverwachte inhoud")
    z.extractall(doel)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--map"); ap.add_argument("--adb", action="store_true")
    a = ap.parse_args()
    if a.map:
        m = a.map.rstrip('"')                            # "D:\\" komt van Windows binnen als D:"
        plek.maak_config(HIER, m + os.sep if m.endswith(":") else m)
    if a.adb:
        try:
            haal_adb(plek.gegevensmap(HIER))
        except Exception as e:                           # zonder telefoon werkt de rest gewoon; opnieuw installeren probeert het weer
            with open(os.path.join(plek.gegevensmap(HIER), "installatie.log"), "a", encoding="utf-8") as f:
                f.write(f"adb ophalen lukte niet: {type(e).__name__}: {e}\n")
