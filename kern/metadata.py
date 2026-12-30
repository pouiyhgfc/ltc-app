"""17 dec: datum/tijd/plek van een selectie aanpassen vanuit Bibliotheek (proef -> uitvoeren -> Ctrl+Z)."""
import json, os, re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from kern import media
from kern.bestanden import SLOT, veilig_kopieren, vrije_naam
from kern.datumherstel import tz_voor, tags_voor as datum_tags
from kern.trips import THUIS_TZ, trip_voor

BACKUP = "Voor metadata"
ONGEDAAN = "Ongedaan metadata"
MAX = 2000


def _fmt(d):
    return d.strftime("%Y-%m-%d %H:%M") if d else None


def proef(cfg, tz_trips, paden, datum=None, tijd=None, plek=None, plaats="", land=""):
    """Wat er per bestand zou veranderen; schrijft niets."""
    from kern.bibliotheek import _in_bib
    from kern import plaatsen
    land = plaatsen.netjes(cfg, land, "land", tz_trips)
    plaats = plaatsen.netjes(cfg, plaats, "plaats", tz_trips, land=land)
    if not (datum or plek or plaats or land):
        raise ValueError("Vul een datum of plek in")
    if not paden:
        raise ValueError("Selecteer eerst foto's")
    if len(paden) > MAX:
        raise ValueError(f"Maximaal {MAX} bestanden per keer")
    try:
        dag = datetime.strptime(datum, "%Y-%m-%d").date() if datum else None
        uur = datetime.strptime(tijd, "%H:%M").time() if tijd else None
    except ValueError:
        raise ValueError("Datum als JJJJ-MM-DD en tijd als UU:MM")
    if uur and not dag:
        raise ValueError("Een tijd gaat alleen samen met een datum")
    if plek:
        plek = {"lat": float(plek["lat"]), "lon": float(plek["lon"])}
        if not (-90 <= plek["lat"] <= 90 and -180 <= plek["lon"] <= 180):
            raise ValueError("Ongeldige plek")
    bronnen = sorted({_in_bib(cfg, p) for p in paden}, key=lambda p: os.path.basename(p).lower())
    metas = media.exif(cfg["exiftool"], bronnen)
    items, zonder = [], 0
    for i, p in enumerate(bronnen):
        m = media.meta_van(metas, p)
        oud, _ = media.datum(p, m, tz_trips)
        eigen = media.gps(m)
        op = dag or (oud.date() if oud else None)
        if plek:
            tz = media.tf().timezone_at(lat=plek["lat"], lng=plek["lon"]) or THUIS_TZ
        elif op and trip_voor(tz_trips, op.strftime("%Y-%m-%d")):
            tz = tz_voor(tz_trips, op.strftime("%Y-%m-%d"))
        elif eigen[0] is not None:
            tz = media.tf().timezone_at(lat=eigen[0], lng=eigen[1]) or THUIS_TZ
        else:
            tz = THUIS_TZ
        drone_utc = media._exifdatum(m.get("CreateDate")) if (oud is None and re.search(r"DJI_", p, re.I)
                                                               and os.path.splitext(p)[1].lower() in media.VIDEO) else None
        nieuw = oud
        if dag and uur:
            nieuw = datetime.combine(dag, uur) + timedelta(seconds=i)           # volgorde houden
        elif dag and oud:
            nieuw = datetime.combine(dag, oud.time())
        elif dag and drone_utc:                           # drone-video: wereldtijd -> klok van de gekozen tijdzone
            nieuw = datetime.combine(dag, drone_utc.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(tz)).time())
        elif dag:
            nieuw = datetime.combine(dag, datetime.min.time()).replace(hour=12) + timedelta(minutes=zonder)
            zonder += 1
        items.append({"pad": p, "naam": os.path.basename(p), "grootte": os.path.getsize(p),
                      "oud": _fmt(oud), "nieuw": _fmt(nieuw), "tz": tz,
                      "zet": nieuw.strftime("%Y-%m-%dT%H:%M:%S") if (dag and nieuw) else None,
                      "plek": plek, "plaats": plaats, "land": land})
    wat = " en ".join(x for x in (f"datum {dag.strftime('%d-%m-%Y')}" if dag else "",
                                    "plek" if (plek or plaats or land) else "") if x)
    wie = "1 bestand krijgt" if len(items) == 1 else f"{len(items)} bestanden krijgen"
    namen = ", ".join(x for x in (plaats, land) if x)
    let = plaatsen.controleer(cfg, plaats, land, tz_trips)
    return {"items": items, "waarschuwingen": let,
            "melding": (f"Let op: {' '.join(let)} " if let else "") + f"{wie} een nieuwe {wat}" + (f" ({namen})" if namen else "")
                       + f". Eerst gaat een kopie van elk origineel naar de quarantaine ({BACKUP})."}


def huidig(cfg, tz_trips, paden):
    """19 dec: wat er nu in de selectie zit, voor het invullen van het paneel. Schrijft niets.
    Een veld is alleen ingevuld als het voor alle bestanden gelijk is; anders None (en bij datum/tijd in 'verschilt')."""
    from kern.bibliotheek import _in_bib
    if not paden:
        raise ValueError("Selecteer eerst foto's")
    if len(paden) > MAX:
        raise ValueError(f"Maximaal {MAX} bestanden per keer")
    bronnen = sorted({_in_bib(cfg, p) for p in paden})
    metas = media.exif(cfg["exiftool"], bronnen)
    plek = {}
    try:
        out = media._exiftool(cfg["exiftool"], ["-j", "-XMP:City", "-XMP:Country"], bronnen, 300).stdout
        for r in json.loads(out.decode("utf-8", "replace") or "[]"):
            plek[os.path.normcase(os.path.normpath(r["SourceFile"]))] = r
    except (ValueError, OSError):
        pass
    dagen, tijden, plaatsen, landen, gpsen = set(), set(), set(), set(), set()
    met_gps = 0
    for p in bronnen:
        m = media.meta_van(metas, p)
        d, _ = media.datum(p, m, tz_trips)
        dagen.add(d.strftime("%Y-%m-%d") if d else None)
        tijden.add(d.strftime("%H:%M") if d else None)
        x = plek.get(os.path.normcase(os.path.normpath(p)), {})
        plaatsen.add(str(x.get("City") or "").strip() or None)
        landen.add(str(x.get("Country") or "").strip() or None)
        la, lo = media.gps(m)
        if la is not None:
            met_gps += 1
            gpsen.add((round(la, 5), round(lo, 5)))
        else:
            gpsen.add(None)

    def een(s):
        return next(iter(s)) if len(s) == 1 else None
    g = een(gpsen)
    return {"aantal": len(bronnen), "datum": een(dagen), "tijd": een(tijden), "plaats": een(plaatsen),
            "land": een(landen), "gps": list(g) if g else None, "met_gps": met_gps,
            "verschilt": [k for k, s in (("datum", dagen), ("tijd", tijden), ("plaats", plaatsen), ("land", landen),
                                          ("gps", gpsen)) if len(s) > 1]}


def _tags(it):
    p, video = it["pad"], os.path.splitext(it["pad"])[1].lower() in media.VIDEO
    t = []
    if it.get("zet"):
        t += datum_tags(p, datetime.fromisoformat(it["zet"]), it["tz"])
    if it.get("plek"):                                     # bewuste keuze: bestaande GPS overschrijven
        la, lo = it["plek"]["lat"], it["plek"]["lon"]
        t += [f"-Keys:GPSCoordinates#={la} {lo} 0", f"-UserData:GPSCoordinates#={la} {lo} 0"] if video else \
             [f"-GPSLatitude={abs(la)}", f"-GPSLatitudeRef={'N' if la >= 0 else 'S'}",
              f"-GPSLongitude={abs(lo)}", f"-GPSLongitudeRef={'E' if lo >= 0 else 'W'}"]
    if it.get("plaats"):
        t += [f"-XMP:City={it['plaats']}"]
    if it.get("land"):
        t += [f"-XMP:Country={it['land']}"]
    return t


def _uitvoeren(cfg, plan, log):
    from kern.bibliotheek import _in_bib, _bewaar_batch
    bib = os.path.realpath(cfg["bibliotheek"])
    batch, fouten = [], []
    try:
        for it in plan["items"]:
            try:
                p = _in_bib(cfg, it["pad"])
            except ValueError:
                fouten.append(f"{it['naam']}: staat niet meer in de bibliotheek")
                continue
            if os.path.getsize(p) != it["grootte"]:
                fouten.append(f"{it['naam']}: veranderd sinds de proef, overgeslagen")
                continue
            kopie = veilig_kopieren(p, vrije_naam(os.path.join(cfg["quarantaine"], BACKUP, os.path.relpath(p, bib))), log)
            ok, melding = media.schrijf_tags(cfg["exiftool"], p, _tags(it))
            if not ok:                                    # origineel onaangeroerd; kopie blijft in quarantaine
                fouten.append(f"{it['naam']}: {melding}")
                continue
            if it.get("zet"):                             # bestandsdatum = nieuwe datum (vangnet voor andere programma's)
                t = datetime.fromisoformat(it["zet"]).replace(tzinfo=ZoneInfo(it["tz"])).timestamp()
                os.utime(p, (t, t))
            batch.append({"soort": "meta", "pad": p, "kopie": kopie})
    finally:
        _bewaar_batch(cfg, batch)
    if batch and plan["items"]:                           # 19 dec: gebruikte plaats/land worden suggesties
        from kern import plaatsen
        plaatsen.onthoud(cfg, plan["items"][0].get("plaats"), plan["items"][0].get("land"))
    return {"gedaan": len(batch), "fouten": fouten,
            "melding": f"{len(batch)} bestanden aangepast (Ctrl+Z zet terug)." + (f" {len(fouten)} lukten niet." if fouten else "")}


def uitvoeren(cfg, plan, log):
    with SLOT(cfg), media.sessie(cfg["exiftool"]):       # niet tegelijk met een bewerking in de andere app
        return _uitvoeren(cfg, plan, log)
