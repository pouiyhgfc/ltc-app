"""Instellingen: één bestand config.json, aangevuld met standaardwaarden."""
import json, os

_THUIS = os.path.expanduser("~")

STANDAARD = {
    "poort": 8765,
    "adb": "adb",
    "exiftool": "exiftool",
    "telefoon_root": "/storage/emulated/0",
    # zelfde mappen als telefoon_nieuwe_fotos_ophalen.ps1: alles onder DCIM, Pictures, Movies en _Opruimen ...
    "telefoon_mappen": ["DCIM", "Pictures", "Movies", "_Opruimen"],
    # ... behalve dit (stukje van het pad; "/." = verborgen mappen en .trashed-bestanden)
    "telefoon_overslaan": ["/Pictures/Fotobibliotheek/", "/WhatsApp/", "/.", "/_Opruimen/1 ", "/_Opruimen/2 ",
                           "/_Opruimen/Fotobibliotheek (niet meer op laptop)/",
                           "/Pictures/LTC_testlab/", "/_Opruimen/LTC_tijdtest/"],   # proeftuin en tijdtest: nooit ophalen
    "telefoon_bibliotheek": "Pictures/Fotobibliotheek",
    "bibliotheek": os.path.join(_THUIS, "Fotobibliotheek"),
    "import": os.path.join(_THUIS, "_Import telefoon"),
    "twijfel": os.path.join(_THUIS, "_Twijfel"),
    "quarantaine": os.path.join(_THUIS, "_QUARANTAINE_2026-11-30"),
    "backup_doel": "",
    "werkmap": "",              # logboek, taken, cache; leeg = map van de app/data
    "proef_geldig_min": 60,
    "telefoon_serie": "",       # leeg = elke telefoon; anders alleen deze (serienummer uit adb)
    "telefoon_alleen_lezen": False,   # True = Vernieuwen en Naar telefoon geblokkeerd (oude telefoon)
    "snapchat_exports": "",     # map met Snapchat-exports (mydata_*.zip); leeg = werkmap/snapchat-export
    "indeling": "trips",        # "jaar" = alles los in de jaarmappen; trips maak je zelf (12 dec, bewuste keuze)
    "drempels": {"laptop_groen_gb": 20, "laptop_rood_gb": 5, "backup_groen_dagen": 7, "backup_rood_dagen": 30},
}


def laad_config(pad):
    with open(pad, encoding="utf-8-sig") as f:
        eigen = json.load(f)
    c = {**STANDAARD, **eigen}
    c["drempels"] = {**STANDAARD["drempels"], **eigen.get("drempels", {})}
    if not c["werkmap"]:
        c["werkmap"] = os.path.join(os.path.dirname(os.path.abspath(pad)), "data")
    for k in ("bibliotheek", "import", "twijfel", "quarantaine", "werkmap"):
        c[k] = os.path.normpath(c[k])
    os.makedirs(c["werkmap"], exist_ok=True)
    c["_pad"] = os.path.abspath(pad)
    return c
