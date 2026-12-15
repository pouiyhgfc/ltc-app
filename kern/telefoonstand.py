"""Momentopname van de bibliotheek-kopie op de telefoon, en wat er sindsdien veranderd is.

Na elke geslaagde export of vernieuwing bewaart de app hoe de kopie eruitzag. Door de telefoon later
daarmee te vergelijken weet de app welke kant iets veranderde (zie ontwerp §6.2)."""
import os
from collections import defaultdict
from kern import media
from kern.bestanden import lees_json, schrijf_json_atomair

BESTAND = "telefoon_stand.json"


def telefoon_nu(ctx):
    """{rel: {"g": grootte, "t": mtime}} van de kopie op de telefoon; prullenbak en verborgen mappen niet."""
    sub = ctx.cfg["telefoon_bibliotheek"].strip("/")
    root = f"{ctx.cfg['telefoon_root']}/{sub}/"
    nu = {}
    for f in ctx.telefoon.lijst([sub]):
        if not f["pad"].startswith(root):
            continue
        rel = f["pad"][len(root):]
        if "/." in "/" + rel or not media.is_media(rel):
            continue
        nu[rel] = {"g": f["grootte"], "t": f["mtime"]}
    return nu


def elders(ctx):
    """(naam in kleine letters, grootte) -> plek op de telefoon, voor foto's/video's BUITEN de bibliotheek-kopie
    (Galerij-albums Pictures/Gallery/owner/<naam>, DCIM, _Opruimen/3 …). Zo'n foto is niet weg: nooit naar quarantaine,
    en Exporteren zet hem niet dubbel terug. Verborgen bestanden en telefoon_overslaan tellen niet mee."""
    root = ctx.cfg["telefoon_root"]
    lib = "/" + ctx.cfg["telefoon_bibliotheek"].strip("/") + "/"
    overslaan = [x for x in ctx.cfg.get("telefoon_overslaan", []) if x != lib]
    uit = {}
    for f in ctx.telefoon.lijst(ctx.cfg["telefoon_mappen"]):
        sub = f["pad"][len(root):]
        if sub.startswith(lib) or "/." in sub or not media.is_media(sub) or any(x in sub for x in overslaan):
            continue
        uit.setdefault((sub.rsplit("/", 1)[-1].lower(), f["grootte"]), sub.lstrip("/").rsplit("/", 1)[0])
    return uit


def lees_stand(werkmap, serial):
    return (lees_json(os.path.join(werkmap, BESTAND), {}) or {}).get(serial)


def bewaar_stand(werkmap, serial, stand):
    pad = os.path.join(werkmap, BESTAND)
    alles = lees_json(pad, {}) or {}
    alles[serial] = stand
    schrijf_json_atomair(pad, alles)


def vergelijk(oud, nu):
    """Wat is er op de telefoon veranderd sinds de momentopname `oud`?
    Verplaatst = zelfde naam + grootte, precies één keer verdwenen en één keer verschenen."""
    verdwenen = [r for r in oud if r not in nu]
    verschenen = [r for r in nu if r not in oud]
    gewijzigd = [r for r in nu if r in oud and nu[r]["g"] != oud[r]["g"]]
    sleutel = lambda r, d: (r.rsplit("/", 1)[-1], d[r]["g"])
    weg_per, bij_per = defaultdict(list), defaultdict(list)
    for r in verdwenen:
        weg_per[sleutel(r, oud)].append(r)
    for r in verschenen:
        bij_per[sleutel(r, nu)].append(r)
    verplaatst, twijfel, gebruikt = [], [], set()
    for k in set(weg_per) & set(bij_per):
        w, b = weg_per[k], bij_per[k]
        if len(w) == 1 and len(b) == 1:
            verplaatst.append((w[0], b[0]))
        else:
            twijfel += [{"rel": r, "reden": "zelfde naam en grootte komt meer keer voor"} for r in w + b]
        gebruikt.update(w + b)
    return {"nieuw": sorted([r for r in verschenen if r not in gebruikt] + gewijzigd),
            "verplaatst": sorted(verplaatst),
            "weg": sorted(r for r in verdwenen if r not in gebruikt),
            "twijfel": sorted(twijfel, key=lambda t: t["rel"])}


def is_leeg(v):
    return not (v["nieuw"] or v["verplaatst"] or v["weg"] or v["twijfel"])
