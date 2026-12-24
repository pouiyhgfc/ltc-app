"""Waar staan instellingen en gegevens (25 dec)? Twee manieren om de app te gebruiken:
- uit git (de map van de maker): alles naast de code, zoals altijd;
- geïnstalleerd met LTC-Setup.exe (bestand VERSIE aanwezig): code in de programmamap, instellingen in %LOCALAPPDATA%\\LTC-gegevens.
Een update vervangt alleen de programmamap en raakt je instellingen, zoekbestand en foto's dus nooit."""
import json, os

GEGEVENS = "LTC-gegevens"


def versie(hier):
    """Versienummer van een geïnstalleerde app, of None als hij uit git draait."""
    try:
        with open(os.path.join(hier, "VERSIE"), encoding="utf-8") as f:
            return f.read().strip() or None
    except OSError:
        return None


def gegevensmap(hier):
    if not versie(hier):
        return hier
    basis = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    map_ = os.path.join(basis, GEGEVENS)
    os.makedirs(map_, exist_ok=True)
    return map_


def voorbereiden(hier):
    """Vóór het starten: meegeleverde hulpprogramma's vindbaar maken en bij een eerste keer instellingen maken."""
    map_ = gegevensmap(hier)
    if versie(hier):
        extra = [os.path.join(hier, "hulp", "exiftool"), os.path.join(map_, "platform-tools")]
        os.environ["PATH"] = os.pathsep.join(extra + [os.environ.get("PATH", "")])
        if not os.path.exists(os.path.join(map_, "config.json")):
            maak_config(hier, os.path.join(os.path.expanduser("~"), "Pictures"))
    return map_


def maak_config(hier, fotomap):
    """Instellingen voor een nieuwe gebruiker. Bestaan ze al (update of opnieuw installeren), dan blijven ze zoals ze zijn."""
    map_ = gegevensmap(hier)
    pad = os.path.join(map_, "config.json")
    if os.path.exists(pad):
        return pad
    eigen = os.path.join(os.path.expanduser("~"), "LTC")
    c = {"bibliotheek": os.path.normpath(fotomap), "import": os.path.join(eigen, "Import"), "twijfel": os.path.join(eigen, "Twijfel"),
         "quarantaine": os.path.join(eigen, "Quarantaine"), "werkmap": os.path.join(map_, "data")}
    for k in c.values():
        os.makedirs(k, exist_ok=True)
    with open(pad + ".part", "w", encoding="utf-8") as f:
        json.dump(c, f, ensure_ascii=False, indent=2)
    os.replace(pad + ".part", pad)
    return pad
