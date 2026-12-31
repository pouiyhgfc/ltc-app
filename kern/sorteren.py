"""Import sorteren naar de Fotobibliotheek. Alleen tripmappen (geen dagmappen).
Uitkomsten per bestand: sorteer | quarantaine (dubbel) | twijfel.
15 dec: bestanden zonder datum erin (WhatsApp) krijgen bij het sorteren meteen de datum, met dezelfde regels als
Datums herstellen (kern/datumherstel.py). Staat in de proef; eerst gaat een kopie naar de quarantaine."""
import hashlib, os, re
from collections import Counter
from kern import media
from kern.bestanden import veilig_verplaatsen, schrijf_json_atomair, lees_json
from kern.trips import trip_voor

APP_MAP = "Screenshots & app-afbeeldingen"


def vingerafdruk_map(root):
    h = hashlib.sha1()
    for p in sorted(media.alle_media(root)):
        st = os.stat(p)
        h.update(f"{os.path.relpath(p, root)}|{st.st_size}|{int(st.st_mtime)}\n".encode())
    return h.hexdigest()


BEWAAR_ELKE = 500                                   # tussendoor bewaren: een onderbroken eerste keer begint niet bij nul


def bib_index(cfg, vg=None):
    """sha + dHash per bibliotheekbestand met cache (sleutel pad|grootte|mtime).
    15 dec: verplaatst bestand (andere map, zelfde naam+grootte+tijd) wordt herkend zonder opnieuw te lezen,
    en de cache wordt tussendoor bewaard."""
    bib = cfg["bibliotheek"]
    cpad = os.path.join(cfg["werkmap"], "sorteer_cache.json")
    cache = lees_json(cpad, {}) or {}
    opnaam = {}                                      # naam|grootte|mtime -> waarde; dubbelzinnig = niet gebruiken
    for k, v in cache.items():
        rel, g, t = k.rsplit("|", 2)
        nk = f"{os.path.basename(rel.replace(chr(92), '/')).lower()}|{g}|{t}"
        opnaam[nk] = None if nk in opnaam else v
    nieuw, gelezen = {}, 0
    paden = list(media.alle_media(bib))
    for i, p in enumerate(paden):
        st = os.stat(p)
        k = f"{os.path.relpath(p, bib)}|{st.st_size}|{int(st.st_mtime)}"
        v = cache.get(k) or opnaam.get(f"{os.path.basename(p).lower()}|{st.st_size}|{int(st.st_mtime)}")
        if v is None:
            h, br = media.dhash(p) if os.path.splitext(p)[1].lower() in media.FOTO else (None, None)
            v = [media.sha(p), h, br]
            gelezen += 1
            if vg and gelezen % 25 == 0:
                vg(i, len(paden), f"bibliotheek inlezen: {i} van {len(paden)}")
            if gelezen % BEWAAR_ELKE == 0:
                schrijf_json_atomair(cpad, {**cache, **nieuw, k: v})
        nieuw[k] = v
    schrijf_json_atomair(cpad, nieuw)
    return nieuw, gelezen


def _sorteervolgorde(p):
    """Origineel voor kopie: 'a.jpg' wint van 'a (1).jpg' bij gelijke inhoud."""
    return (bool(re.search(r" \(\d+\)\.[^.]+$", p)), len(os.path.basename(p)), p)


def doelmap(bib, tr, naam, d):
    """Waar hoort een bestand? Een regel voor sorteren en datumcontrole:
    screenshots -> app-map; in een trip -> tripmap (16 dec: ook WhatsApp, geen submap meer); anders -> jaarmap."""
    if media.app_map(naam):
        return os.path.normpath(os.path.join(bib, APP_MAP, media.app_map(naam)))
    if tr:
        return os.path.normpath(os.path.join(bib, tr["map"]))
    return os.path.normpath(os.path.join(bib, d.strftime("%Y")))


def _dubbel(p, s, libsha, gezien, libdh, bib, datum_van=None):
    """Uitkomst als p een (bijna-)dubbel of twijfelgeval is, anders None. Drempels uit Test 2."""
    if s in libsha:
        return {"uitkomst": "quarantaine", "reden": "precies dezelfde foto staat al in " + media.rel(libsha[s], bib)}
    if s in gezien:
        return {"uitkomst": "quarantaine", "reden": "precies dezelfde foto zit ook in de import: " + os.path.basename(gezien[s])}
    if os.path.splitext(p)[1].lower() not in media.FOTO or not libdh:
        return None
    h, br = media.dhash(p)
    if h is None:
        return None
    dist, lbr, lp = min((media.afst(h, lh), lbr, lp) for lh, lbr, lp in libdh)
    donker = br < media.DONKER or lbr < media.DONKER          # donkere foto's: nooit automatisch dubbel
    if dist <= 3 and not donker:
        # 11 dec: weinig-contrast (mist) gaf een valse "bijna dezelfde" met een foto van jaren eerder.
        # Alleen automatisch dubbel als de datums ook kloppen (binnen 2 dagen; WhatsApp-kopie tot 60 dagen later); anders zelf nakijken.
        da, db = (datum_van(p), datum_van(lp)) if datum_van else (None, None)
        wa = media.is_whatsapp(os.path.basename(p))        # WhatsApp-kopie: komt vaak dagen later binnen
        verschil = (da - db).total_seconds() if da is not None and db is not None else None
        past = verschil is not None and (abs(verschil) <= 2 * 86400 or (wa and 0 <= verschil <= 60 * 86400))
        if not past:
            return {"uitkomst": "twijfel", "lijkt_op": lp, "reden": f"lijkt sterk op {media.rel(lp, bib)}, maar de datum verschilt of is onbekend"
                    + (f" ({da:%d-%m-%Y} / {db:%d-%m-%Y})" if da and db else "")}
        return {"uitkomst": "quarantaine", "reden": f"bijna dezelfde foto staat al in {media.rel(lp, bib)}"}
    if dist <= 6 or (donker and dist <= 10):
        return {"uitkomst": "twijfel", "lijkt_op": lp, "reden": f"lijkt op {media.rel(lp, bib)}" + (" (donkere foto, moeilijk te vergelijken)" if donker else " (niet zeker hetzelfde)")}
    return None


def _datum_van(cfg, metas, trips, pad, bekend):
    """Opnamedatum (naive) van een importbestand of bibliotheekbestand; None als onbekend. Alleen nodig bij bijna-dubbelen."""
    if pad not in bekend:
        m = media.meta_van(metas, pad)
        if not m:
            m = media.meta_van(media.exif(cfg["exiftool"], [pad]), pad)
        d, _ = media.datum(pad, m, trips)
        bekend[pad] = d.replace(tzinfo=None) if d is not None and getattr(d, "tzinfo", None) else d
    return bekend[pad]


def maak_plan(cfg, trips, vg=None, tz_trips=None):
    """trips: waarin gesorteerd wordt; tz_trips: trips als tijdzonebron voor foto's zonder GPS."""
    from kern import datumherstel
    bib = cfg["bibliotheek"]
    idx, _ = bib_index(cfg, vg)
    libsha = {s: os.path.join(bib, k.rsplit("|", 2)[0]) for k, (s, h, br) in idx.items()}
    libdh = [(h, br, os.path.join(bib, k.rsplit("|", 2)[0])) for k, (s, h, br) in idx.items() if h is not None]
    files = sorted(media.alle_media(cfg["import"]), key=_sorteervolgorde)
    metas = media.exif(cfg["exiftool"], files)
    tz_trips = trips if tz_trips is None else tz_trips
    items, gezien, datums_bekend = [], {}, {}
    for i, p in enumerate(files):
        if vg:
            vg(i, len(files), "")
        naam = os.path.basename(p)
        it = {"bestand": p, "naam": naam}
        s = media.sha(p)
        dubbel = _dubbel(p, s, libsha, gezien, libdh, bib, datum_van=lambda q: _datum_van(cfg, metas, tz_trips, q, datums_bekend))
        gezien.setdefault(s, p)
        if dubbel:
            items.append({**it, **dubbel})
            continue
        m = media.meta_van(metas, p)
        d, bron = media.datum(p, m, tz_trips)
        if d is None:
            items.append({**it, "uitkomst": "twijfel", "reden": media.uitleg(bron)})
            continue
        tr = trip_voor(trips, d.strftime("%Y-%m-%d"))
        geo = tr["locatie"] if tr and tr.get("locatie") and media.gps(m)[0] is None and not media.app_map(naam) else None
        v = datumherstel.voorstel(p, m, tz_trips, {})
        zet = v if v and v["uitkomst"] == "datum zetten" else None
        items.append({**it, "uitkomst": "sorteer", "doel": doelmap(bib, tr, naam, d), "datum": d.isoformat(sep=" ", timespec="minutes"),
                      "bron": bron, "trip": (tr or {}).get("map"), "geo": geo,
                      "zet_datum": zet and zet["zet_datum"], "tz": zet and zet["tz"], "grootte": os.path.getsize(p),
                      "reden": media.uitleg(bron) + (f", geschatte locatie {geo['plaats']}" if geo else "")
                               + (f", datum wordt erin gezet ({zet['reden']})" if zet else "")})
    tel = Counter(i["uitkomst"] for i in items)
    datums = [i for i in items if i.get("zet_datum")]
    mb = sum(i["grootte"] for i in items if i.get("zet_datum") or i.get("geo")) / 1e6
    return {"items": items, "samenvatting": {"naar bibliotheek": tel["sorteer"], "dubbel": tel["quarantaine"], "twijfel": tel["twijfel"],
                                             "datum erin zetten": len(datums)},
            "MB_kopie": round(mb),
            "melding": f"{len(items)} bestanden bekeken en vergeleken met {len(idx)} bestanden in je bibliotheek."
                       + (f" {len(datums)} krijgen meteen een datum erin (kopie {round(mb)} MB naar de quarantaine)." if datums else "")}


def voer_uit(cfg, plan, vg, stop, log, stappen=None):
    with media.sessie(cfg["exiftool"]):                # één ExifTool-proces voor locaties en datums
        return _voer_uit(cfg, plan, vg, stop, log, stappen or (lambda **st: None))


def _voer_uit(cfg, plan, vg, stop, log, stap):
    """stap(van=, naar=, ...): onthoudt elke verplaatsing voor de knop Terugdraaien (31 dec)."""
    from kern import datumherstel
    gedaan, fouten, datums = [], [], 0
    for i, it in enumerate(plan["items"]):
        if stop.is_set():
            break
        if not os.path.exists(it["bestand"]):
            continue                       # al verwerkt bij een eerdere (onderbroken) poging
        if it["uitkomst"] == "sorteer":
            dst, kopie = veilig_verplaatsen(it["bestand"], it["doel"], log), None
            try:
                if it.get("geo") or it.get("zet_datum"):
                    kopie = datumherstel.bewaar_origineel(cfg, dst, log)
                if it.get("geo"):
                    media.schrijf_metadata(cfg["exiftool"], dst, locatie=it["geo"])
                if it.get("zet_datum"):                # zelfde stap als Datums herstellen, nu op de plek in de bibliotheek
                    ok, melding = datumherstel.zet_een(cfg, dst, it["zet_datum"], it["tz"], log, bewaard=True)
                    if ok:
                        datums += 1
                    else:
                        fouten.append(f"{it['naam']}: datum niet gezet ({melding}); staat wel in de bibliotheek")
            finally:
                stap(van=it["bestand"], naar=dst, **({"kopie": kopie} if kopie else {}))
        elif it["uitkomst"] == "quarantaine":
            dst = veilig_verplaatsen(it["bestand"], os.path.join(cfg["quarantaine"], "_Dubbel bij import"), log)
            stap(van=it["bestand"], naar=dst)
        else:
            dst = veilig_verplaatsen(it["bestand"], cfg["twijfel"], log)
            schrijf_json_atomair(dst + ".twijfel.json", {"reden": it["reden"], "lijkt_op": it.get("lijkt_op"), "van": it["bestand"]})
            stap(van=it["bestand"], naar=dst, bij=dst + ".twijfel.json")
        gedaan.append({"van": it["bestand"], "naar": dst, "uitkomst": it["uitkomst"], "zet_datum": it.get("zet_datum")})
        vg(i + 1, len(plan["items"]), f"{it['naam']} -> {os.path.relpath(dst, os.path.dirname(cfg['bibliotheek']))}")
    return {"gedaan": gedaan, "fouten": fouten, "datums": datums,
            "melding": f"{len(gedaan)} bestanden verwerkt." + (f" {datums} kregen een datum erin." if datums else "")
                       + (f" {len(fouten)} datums lukten niet (zie lijst)." if fouten else "")}


def nacontrole(cfg, plan, res):
    from kern import datumherstel
    fouten = []
    met = [g["naar"] for g in res["gedaan"] if g.get("zet_datum") and os.path.exists(g["naar"])]
    metas = media.exif(cfg["exiftool"], met) if met else {}
    for p in met:
        if not datumherstel.heeft_datum(p, media.meta_van(metas, p)):
            fouten.append(f"{os.path.basename(p)}: datum staat er niet in")
    for g in res["gedaan"]:
        if not os.path.exists(g["naar"]):
            fouten.append(f"{os.path.basename(g['naar'])} staat niet op de verwachte plek")
        if os.path.exists(g["van"]):
            fouten.append(f"{os.path.basename(g['van'])} staat nog in de import")
    return fouten
