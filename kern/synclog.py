"""17 dec: logboek van synchronisaties (Ophalen = telefoon -> laptop, Naar telefoon = laptop -> telefoon)."""
import os
from datetime import datetime
from kern.bestanden import lees_json, schrijf_json_atomair

BESTAND = "synclog.json"
SOORTEN = ("ophalen", "naar_telefoon")


def noteer(werkmap, soort, **aantallen):
    pad = os.path.join(werkmap, BESTAND)
    regels = (lees_json(pad, []) or []) + [{"soort": soort, "wanneer": datetime.now().isoformat(timespec="seconds"), **aantallen}]
    schrijf_json_atomair(pad, regels[-100:])


def laatste(werkmap):
    regels = lees_json(os.path.join(werkmap, BESTAND), []) or []
    return {s: next((r for r in reversed(regels) if r.get("soort") == s), None) for s in SOORTEN}
