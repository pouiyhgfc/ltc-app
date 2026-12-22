"""Alleen-lezen overzicht van de quarantaine + openen in de Verkenner."""
from datetime import datetime
import os
import re
import subprocess
import sys


def _dag(ts):
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d")


def _tel_map(pad):
    aantal = 0
    grootte = 0
    oudste = None
    nieuwste = None
    for d, _, fs in os.walk(pad):
        for f in fs:
            fp = os.path.join(d, f)
            if not os.path.isfile(fp):
                continue
            try:
                st = os.stat(fp)
            except OSError:
                continue
            aantal += 1
            grootte += st.st_size
            mt = st.st_mtime
            if oudste is None or mt < oudste:
                oudste = mt
            if nieuwste is None or mt > nieuwste:
                nieuwste = mt
    return {
        "aantal": aantal,
        "bytes": grootte,
        "oudste": _dag(oudste) if oudste is not None else None,
        "nieuwste": _dag(nieuwste) if nieuwste is not None else None,
    }


def overzicht(cfg):
    """Overzicht per map in de quarantaine: aantal, bytes, oudste en nieuwste datum (alleen bekijken)."""
    q = cfg.get("quarantaine") or ""
    if not q or not os.path.isdir(q):
        return {"map": q, "bestaat": False, "totaal_bestanden": 0, "totaal_bytes": 0, "mappen": []}

    mappen = []
    los_aantal = 0
    los_bytes = 0
    los_oud = None
    los_nieuw = None

    for naam in sorted(os.listdir(q)):
        p = os.path.join(q, naam)
        if os.path.isdir(p):
            info = _tel_map(p)
            if info["aantal"]:
                mappen.append({"naam": naam, "rel": naam, **info,
                               **({"let_op": "Leeg je deze map, dan kun je bewerkte foto's niet meer terugzetten naar het origineel."}
                                  if naam == "Bewerkt-origineel" else {})})
        elif os.path.isfile(p):
            try:
                st = os.stat(p)
            except OSError:
                continue
            los_aantal += 1
            los_bytes += st.st_size
            mt = st.st_mtime
            if los_oud is None or mt < los_oud:
                los_oud = mt
            if los_nieuw is None or mt > los_nieuw:
                los_nieuw = mt

    if los_aantal:
        mappen.append({
            "naam": "(los in quarantaine)",
            "rel": "",
            "aantal": los_aantal,
            "bytes": los_bytes,
            "oudste": _dag(los_oud),
            "nieuwste": _dag(los_nieuw),
        })

    return {
        "map": q,
        "bestaat": True,
        "totaal_bestanden": sum(m["aantal"] for m in mappen),
        "totaal_bytes": sum(m["bytes"] for m in mappen),
        "mappen": mappen,
    }


def open_in_verkenner(cfg, rel=""):
    """Open de quarantainemap (of een submap ervan) in de standaard bestandsverkenner."""
    q = cfg.get("quarantaine") or ""
    if not q or not os.path.isdir(q):
        raise ValueError("De quarantainemap bestaat niet.")
    m = (rel or "").replace("\\", "/")
    if os.path.isabs(m) or m.startswith("/") or re.match(r"^[A-Za-z]:", m) or ".." in m.split("/"):
        raise ValueError("Kies een map in de quarantaine.")
    root = os.path.realpath(q)
    pad = root if not m else os.path.realpath(os.path.join(root, m))
    if not (pad == root or pad.startswith(root + os.sep)) or not os.path.isdir(pad):
        raise ValueError("Kies een bestaande map in de quarantaine.")

    if hasattr(os, "startfile"):
        os.startfile(pad)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", pad])
    else:
        subprocess.Popen(["xdg-open", pad])
    return {"ok": True, "pad": pad}
