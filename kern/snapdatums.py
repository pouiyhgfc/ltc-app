"""Welke datums vraag je aan in Snapchat (25 dec)? Alleen lezen.

Snaps in je galerij missen vaak de plek en soms ook de datum. Snapchat geeft die alleen via Mijn gegevens (My Data), en daar kies je
een periode. Dit rekent uit welke periode(s) je nodig hebt, op basis van de datum in het bestand of anders de bestandstijd
(die klopt bij snaps op de seconde, zie kern/locaties.py)."""
import json, os, sys, subprocess, zipfile
from datetime import datetime
from kern import datumherstel, locaties, media, metacache

GAT = 14                                             # meer dagen zonder snaps ertussen: aparte periode (kleinere download)


def exportmap(cfg):
    d = cfg.get("snapchat_exports") or os.path.join(cfg["werkmap"], "snapchat-export")
    os.makedirs(d, exist_ok=True)
    return d


def _al_gedownload(cfg):
    """[(eerste dag, laatste dag)] per export die er al staat: die periode hoef je niet nog eens aan te vragen."""
    uit, d = [], exportmap(cfg)
    for f in sorted(os.listdir(d)):
        if not f.lower().endswith(".zip"):
            continue
        try:
            with zipfile.ZipFile(os.path.join(d, f)) as z:
                n = next((x for x in z.namelist() if x.endswith("memories_history.json")), None)
                dagen = [r["Date"][:10] for r in json.loads(z.read(n).decode("utf-8")).get("Saved Media", [])] if n else []
            dagen = [datetime.strptime(x, "%Y-%m-%d").date() for x in dagen]
        except (OSError, ValueError, KeyError, TypeError, AttributeError, zipfile.BadZipFile):
            continue                                 # half gedownload of een andere zip: telt niet mee
        if dagen:
            uit.append((min(dagen), max(dagen)))
    return uit


def overzicht(cfg, trips, waar):
    """waar: 'import' (net opgehaald) of 'bibliotheek'. Dagen worden ruim genomen (wereldtijd, tripplek en laptop): Snapchat
    zegt niet in welke tijdzone hij telt, en een snap rond middernacht mag niet buiten de periode vallen."""
    root = cfg["import"] if waar == "import" else cfg["bibliotheek"]
    paden = [p for p in media.alle_media(root) if locaties.is_snapchat(os.path.basename(p))] if os.path.isdir(root) else []
    metas = metacache.lees(cfg, paden)
    klaar, rij, al, zonder_datum, zonder_plek = _al_gedownload(cfg), [], 0, 0, 0
    for p in paden:
        m = media.meta_van(metas, p)
        datum, plek = datumherstel.heeft_datum(p, m), media.gps(m)[0] is not None
        if datum and plek:
            continue
        try:
            t, lokaal = locaties.tijd_utc(p, m, trips), media.datum(p, m, trips)[0]
        except OSError:                              # net verplaatst
            continue
        if t is None:
            continue
        if any(a <= t.date() <= b for a, b in klaar):
            al += 1
            continue
        zonder_datum += not datum
        zonder_plek += not plek
        dagen = (t.date(), lokaal.date(), t.astimezone().date())
        rij.append((min(dagen), max(dagen)))
    perioden = []
    for a, b in sorted(rij):
        if perioden and (a - perioden[-1]["tot"]).days <= GAT:
            perioden[-1]["tot"] = max(b, perioden[-1]["tot"])
            perioden[-1]["n"] += 1
        else:
            perioden.append({"van": a, "tot": b, "n": 1})
    iso = lambda x: {"van": x["van"].isoformat(), "tot": x["tot"].isoformat(), "n": x["n"]}
    return {"waar": waar, "snaps": len(paden), "aantal": len(rij), "zonder_datum": zonder_datum, "zonder_plek": zonder_plek,
            "al_gedownload": al, "perioden": [iso(x) for x in perioden], "map": exportmap(cfg),
            "totaal": iso({"van": perioden[0]["van"], "tot": max(x["tot"] for x in perioden), "n": len(rij)}) if perioden else None}


def open_map(cfg):
    pad = exportmap(cfg)
    if hasattr(os, "startfile"):
        os.startfile(pad)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", pad])
    return {"ok": True}
