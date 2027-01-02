"""Controleert of elk los bestand in de juiste map staat en elk bestand een bruikbare datum heeft.
Wat in een map staat (dus niet los in een jaar), heb jij daar gezet: dat blijft staan (2 jan). Alleen de datum kijkt de app dan na.
Categorieen:
  klopt     - datum en map passen bij elkaar
  auto      - los bestand met zekere datum (camera/naam/video) of screenshot, verkeerde map -> automatisch verplaatsen
  auto_meta - juiste map, maar foto mist datum terwijl de naam de opnametijd heeft -> datum schrijven
  voorstel  - waarschijnlijke trip of jaar (WhatsApp-ontvangstdatum, Snapchat-bestandsdatum) -> jij bevestigt
  handmatig - geen of onmogelijke datum, of tegenstrijdig -> jij kiest de trip
"""
import os, re
from collections import Counter
from datetime import datetime, timedelta, date
from kern import media
from kern.trips import trip_voor, trip_van_map
from kern.sorteren import APP_MAP, doelmap
from kern.bestanden import veilig_verplaatsen, lees_json, schrijf_json_atomair

OVERSLAAN = ("albums", APP_MAP.lower())   # bewust handmatig geordend: niet aanraken
WA_MARGE_DAGEN = 14                  # WhatsApp-foto's komen vaak pas dagen na de reis binnen


def _trip_met_marge(trips, d):
    """Waarschijnlijke trip voor een onzekere datum: een korte trip die hooguit WA_MARGE_DAGEN eerder
    eindigde gaat voor op een lang verblijf waar de datum in valt. Geeft (trip, uitleg, alternatief)."""
    erin = trip_voor(trips, d.strftime("%Y-%m-%d"))
    net_af = [t for t in trips if date.fromisoformat(t["tot"]) < d.date() <= date.fromisoformat(t["tot"]) + timedelta(days=WA_MARGE_DAGEN)]
    if net_af:
        t = max(net_af, key=lambda t: t["tot"])
        return t, f"{(d.date() - date.fromisoformat(t['tot'])).days} dagen na de trip ontvangen", erin
    return erin, "binnen de trip", None


def _naam(t):
    return t["map"].split("/")[-1]


def _beoordeel(bib, trips, p, rel, m, d, bron, nu_trip, vandaag):
    naam = os.path.basename(p)
    hier = os.path.normpath(os.path.dirname(p))
    in_map = "/" in rel and not re.match(r"^\d{4}/[^/]+$", rel)
    if d is None or d.year < 2000 or d > vandaag + timedelta(days=1):
        reden = f"onmogelijke datum {d:%Y-%m-%d}" if d else ("geen bruikbare datum" if bron == "geen" else media.uitleg(bron))
        return {"categorie": "handmatig", "reden": reden}
    if media.app_map(naam):                                       # losse screenshots: altijd naar de app-map
        doel = doelmap(bib, None, naam, d)
        return {"categorie": "klopt"} if in_map or hier == doel else {"categorie": "auto", "doel": doel, "reden": "screenshot: hoort in " + APP_MAP}
    if bron in media.BETROUWBAAR:
        return _zeker(bib, trips, naam, rel, m, d, bron, in_map)
    return _onzeker(bib, trips, naam, hier, rel, d, bron, nu_trip, in_map)


def _zeker(bib, trips, naam, rel, m, d, bron, in_map):
    """Datum uit camera, bestandsnaam of video: de app mag zelf herstellen."""
    ds = d.strftime("%Y-%m-%d")
    tr = trip_voor(trips, ds)
    juist = in_map or (not tr and rel.startswith(f"{d:%Y}/"))
    if not juist:
        doel = doelmap(bib, tr, naam, d)
        return {"categorie": "auto", "doel": doel, "reden": f"{media.uitleg(bron)} is {ds}: hoort in {media.rel(doel, bib)}"}
    if bron == "naam" and os.path.splitext(naam)[1].lower() in media.FOTO and not m.get("DateTimeOriginal"):
        return {"categorie": "auto_meta", "zet_datum": d.isoformat(sep=" "), "reden": "datum ontbreekt in de foto; staat wel in de naam"}
    return {"categorie": "klopt"}


def _onzeker(bib, trips, naam, hier, rel, d, bron, nu_trip, in_map):
    """Ontvangst- of bestandsdatum: alleen een voorstel, jij bevestigt."""
    ds = d.strftime("%Y-%m-%d")
    tr, waarom, alt = _trip_met_marge(trips, d)
    nu = (nu_trip or {}).get("map")
    if nu and nu in ((alt or {}).get("map"), (tr or {}).get("map")):
        if nu == (alt or {}).get("map") or tr["van"] <= ds <= tr["tot"]:
            return {"categorie": "klopt"}
        return {"categorie": "voorstel", "doel": hier, "trip": tr["map"], "datum_modus": "laatste_dag", "zet_datum": f"{tr['tot']} 12:00",
                "reden": f"staat goed, maar de datum ({media.uitleg(bron)}) valt na de trip: zet op laatste tripdag zodat hij in de galerij bij de reis staat"}
    if in_map:
        return {"categorie": "klopt"}
    if tr:
        binnen = tr["van"] <= ds <= tr["tot"]
        return {"categorie": "voorstel", "doel": doelmap(bib, tr, naam, d), "trip": tr["map"], "alternatief": (alt or {}).get("map"),
                "datum_modus": "behoud" if binnen else "laatste_dag", "zet_datum": None if binnen else f"{tr['tot']} 12:00",
                "reden": f"{media.uitleg(bron)} {ds} ({waarom}): waarschijnlijk {_naam(tr)}" + (f", anders {_naam(alt)}" if alt else "")}
    if rel.startswith(f"{d:%Y}/"):
        return {"categorie": "klopt"}
    return {"categorie": "voorstel", "doel": doelmap(bib, None, naam, d), "trip": f"{d:%Y}", "datum_modus": "behoud",
            "reden": f"{media.uitleg(bron)} {ds}: hoort in jaarmap {d:%Y}"}


def controleer(cfg, trips, vg=None, tz_trips=None):
    bib = cfg["bibliotheek"]
    paden = [p for p in media.alle_media(bib) if os.path.relpath(p, bib).replace("\\", "/").split("/")[0].lower() not in OVERSLAAN]
    metas = media.exif(cfg["exiftool"], paden)
    vandaag = datetime.now()
    items = []
    for i, p in enumerate(paden):
        if vg and i % 50 == 0:
            vg(i, len(paden), "")
        rel = os.path.relpath(p, bib).replace("\\", "/")
        m = media.meta_van(metas, p)
        d, bron = media.datum(p, m, trips if tz_trips is None else tz_trips)
        nu_trip = trip_van_map(trips, rel)
        it = {"bestand": p, "rel": rel, "naam": os.path.basename(p), "bron": bron,
              "huidig": (nu_trip or {}).get("map") or rel.split("/")[0], "datum": d.isoformat(sep=" ", timespec="minutes") if d else None}
        items.append({**it, **_beoordeel(bib, trips, p, rel, m, d, bron, nu_trip, vandaag)})
    tel = Counter(i["categorie"] for i in items)
    return {"items": [i for i in items if i["categorie"] != "klopt"],
            "samenvatting": {"klopt": tel["klopt"], "automatisch": tel["auto"] + tel["auto_meta"], "voorstel": tel["voorstel"], "handmatig": tel["handmatig"]}}


def _zet_datum(cfg, p, moment, tz_trips, log):
    """Datum erin zoals Datums herstellen dat doet: eerst een kopie naar de quarantaine. Geeft '' of wat er misging."""
    from kern import datumherstel
    if media.rel(os.path.realpath(p), os.path.realpath(cfg["bibliotheek"])).startswith(".."):
        return "staat niet in de bibliotheek"
    if os.path.splitext(p)[1].lower() not in datumherstel.SCHRIJFBAAR:
        return "in dit soort bestand kan de app geen datum zetten; kies 'Datum laten staan'"
    ok, melding = datumherstel.zet_een(cfg, p, moment, datumherstel.tz_voor(tz_trips, moment[:10]), log)
    return "" if ok else melding


def toewijzen(cfg, trips, bestanden, trip_map, datum_modus, log, tz_trips=None):
    """Voorstel accepteren of zelf kiezen. trip_map = map van een trip, of een jaar ('2026') voor de jaarmap.
    datum_modus: 'behoud' | 'laatste_dag' | 'eerste_dag'. Geeft (nieuwe paden, {bestand: waarom niet gelukt})."""
    jaar = bool(trip_map and re.fullmatch(r"\d{4}", trip_map))
    tr = next((t for t in trips if t["map"] == trip_map), None)
    if not tr and not jaar:
        raise ValueError(f"Trip '{trip_map}' bestaat niet (meer). Kies een trip uit de lijst.")
    gedaan, fouten = [], {}
    for p in bestanden:
        if not os.path.exists(p):
            continue
        if tr and datum_modus in ("laatste_dag", "eerste_dag"):
            dag = tr["tot"] if datum_modus == "laatste_dag" else tr["van"]
            fout = _zet_datum(cfg, p, dag + " 12:00:00", trips if tz_trips is None else tz_trips, log)
            if fout:                                                    # niet half: dan blijft hij staan en in de lijst
                fouten[p] = f"{os.path.basename(p)}: {fout}"
                continue
        # jouw keuze telt: ook een screenshot gaat naar de gekozen trip (WhatsApp naar de submap)
        doel = os.path.join(cfg["bibliotheek"], trip_map)               # 16 dec: plat in de tripmap, geen WA-submap
        al_daar = tr and media.rel(p, cfg["bibliotheek"]).startswith(tr["map"] + "/")     # 2 jan: ook in een submap van de trip; alleen de datum was nodig
        gedaan.append(p if al_daar else veilig_verplaatsen(p, doel, log))
    return gedaan, fouten


def voer_auto_uit(cfg, plan, vg, stop, log, tz_trips=()):
    gedaan, fouten = [], []
    auto = [it for it in plan["items"] if it["categorie"] in ("auto", "auto_meta")]
    for i, it in enumerate(auto):
        if stop.is_set():
            break
        if not os.path.exists(it["bestand"]):
            continue
        if it["categorie"] == "auto_meta":
            fout = _zet_datum(cfg, it["bestand"], it["zet_datum"], tz_trips, log)
            if fout:
                fouten.append(f"{it['naam']}: {fout}")
                continue
            dst = it["bestand"]
        else:
            dst = veilig_verplaatsen(it["bestand"], it["doel"], log)
        gedaan.append({"van": it["bestand"], "naar": dst})
        vg(i + 1, len(auto), f"{it['naam']}: {it['reden']}")
    return {"gedaan": gedaan, "fouten": fouten, "melding": f"{len(gedaan)} automatisch hersteld." + (f" {len(fouten)} lukten niet: {'; '.join(fouten[:3])}." if fouten else "") + " Voorstellen en handmatige gevallen staan klaar in Datums & trips."}


def werk_lijst_bij(werkmap, afgehandeld):
    """Haalt afgehandelde bestanden uit de opgeslagen controle-uitkomst (datumcheck.json)."""
    pad = os.path.join(werkmap, "datumcheck.json")
    d = lees_json(pad)
    if not d:
        return
    weg = set(afgehandeld)
    voor = len(d["items"])
    d["items"] = [i for i in d["items"] if i["bestand"] not in weg]
    tel = Counter(i["categorie"] for i in d["items"])
    d["samenvatting"].update(klopt=d["samenvatting"].get("klopt", 0) + voor - len(d["items"]),
                             automatisch=tel["auto"] + tel["auto_meta"], voorstel=tel["voorstel"], handmatig=tel["handmatig"])
    schrijf_json_atomair(pad, d)
