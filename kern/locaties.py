"""Locaties aanvullen (15 dec 2026): Snapchat-bestanden zonder GPS krijgen een plek, in het bestand zelf.

Alleen Snapchat-bestanden (naam begint met 'Snapchat-'): WhatsApp-foto's vul je zelf in, camerafoto's hebben al GPS.

Bronnen, in volgorde:
  1. een Snapchat-export (mydata_*.zip met json/memories_history.json + memories/): hetzelfde beeld (dHash, afstand <= 4)
     geeft de precieze plek van die snap;
  2. de dichtstbijzijnde foto MET echte GPS binnen 1 dag (op tijd); geschatte plekken tellen niet mee, zo stapelen
     schattingen nooit op elkaar. Zo'n plek krijgt GPSHPositioningError=10000 (10 km): 'geschat'.
Tijd van een Snapchat-bestand: de datum erin als die er is, anders de bestandstijd. Die bleek bij 68 van 68 vergeleken
snaps op de seconde gelijk aan de opnametijd uit de export (15 dec 2026).

In de export horen bestand en json-regel bij elkaar via de tijd in de zip (op 1-2 s gelijk aan 'Date ... UTC');
de downloadlinks in de json zijn leeg.
"""
import bisect, io, json, os, re, tempfile, zipfile
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from kern import media
from kern.trips import trip_voor, THUIS_TZ
from kern.bestanden import veilig_kopieren, lees_json, schrijf_json_atomair

BACKUP = "Voor locatie"
SCHRIJFBAAR = {".jpg", ".jpeg", ".heic", ".heif", ".mp4", ".mov"}
VENSTER = timedelta(days=1)
MAX_AFST = 4                      # dHash: echte paren 0-2, eerstvolgende vreemde 10 (15 dec)
SCHATTING = 10000                 # meter: zo herkent de app (en elke kaart-app) een geschatte plek


def is_snapchat(naam):
    return naam.startswith("Snapchat-")


def _utc_uit_tz(lokaal, tz):
    return lokaal.replace(tzinfo=ZoneInfo(tz)).astimezone(timezone.utc)


def tijd_utc(pad, m, trips):
    """Moment van opname in UTC, of None. Snapchat zonder datum erin: bestandstijd."""
    d, bron = media.datum(pad, m, trips)
    if d is None:
        return None
    if bron == "bestandsdatum (Snapchat)":
        return datetime.fromtimestamp(os.path.getmtime(pad), timezone.utc)
    lat, lon = media.gps(m)
    tz = (media.tf().timezone_at(lat=lat, lng=lon) if lat is not None else None) \
        or (trip_voor(trips, d.strftime("%Y-%m-%d")) or {}).get("tz") or THUIS_TZ
    return _utc_uit_tz(d, tz)


# ---------- Snapchat-export ----------

def lees_export(zip_pad):
    """[{lid, utc, lat, lon, soort}] uit een Snapchat-export. Alleen paren die op tijd en soort kloppen."""
    with zipfile.ZipFile(zip_pad) as z:
        jnaam = next((n for n in z.namelist() if n.endswith("memories_history.json")), None)
        if not jnaam:
            return []
        regels = json.loads(z.read(jnaam).decode("utf-8")).get("Saved Media", [])
        leden = [i for i in z.infolist() if "/memories/" in "/" + i.filename and not i.filename.endswith((".html", "/"))]
    rij = []
    for r in regels:
        loc = re.findall(r"-?\d+\.\d+", r.get("Location", ""))
        try:
            utc = datetime.strptime(r["Date"][:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        except (KeyError, ValueError):
            continue
        lat, lon = (float(loc[0]), float(loc[1])) if len(loc) >= 2 else (None, None)
        if (lat, lon) == (0.0, 0.0):
            lat = lon = None
        rij.append({"utc": utc, "lat": lat, "lon": lon, "soort": "Video" if r.get("Media Type") == "Video" else "Image", "vrij": True})
    uit = []
    for i in leden:
        t = datetime(*i.date_time, tzinfo=timezone.utc)
        soort = "Video" if i.filename.lower().endswith((".mp4", ".mov")) else "Image"
        kand = [r for r in rij if r["vrij"] and r["soort"] == soort and abs((r["utc"] - t).total_seconds()) <= 2]
        if len(kand) != 1:                                   # geen of twijfel: niet gebruiken
            continue
        kand[0]["vrij"] = False
        uit.append({"lid": i.filename, "utc": kand[0]["utc"], "lat": kand[0]["lat"], "lon": kand[0]["lon"], "soort": soort})
    return uit


def export_hashes(zip_pad, items):
    """dHash per foto uit de export (video's slaan we over: alleen foto's worden op beeld vergeleken)."""
    uit = []
    with zipfile.ZipFile(zip_pad) as z, tempfile.TemporaryDirectory() as tmp:
        for it in items:
            if it["soort"] != "Image" or it["lat"] is None:
                continue
            p = os.path.join(tmp, "x.jpg")
            with open(p, "wb") as f:
                f.write(z.read(it["lid"]))
            h, _ = media.dhash(p)
            if h is not None:
                uit.append({**it, "h": h})
    return uit


# ---------- plan ----------

def maak_plan(cfg, trips, exports=(), vg=None):
    bib = cfg["bibliotheek"]
    paden = list(media.alle_media(bib))
    metas = {}
    for i in range(0, len(paden), 200):
        metas.update(media.exif(cfg["exiftool"], paden[i:i + 200]))
        if vg:
            vg(min(i + 200, len(paden)), len(paden), f"plekken lezen: {min(i + 200, len(paden))} van {len(paden)}")
    pool, kand, goed = [], [], 0
    geschat = geschat_register(cfg)
    for p in paden:
        m = media.meta_van(metas, p)
        lat, lon = media.gps(m)
        snap = is_snapchat(os.path.basename(p))
        if lat is not None:
            goed += snap
            echt = (not m.get("GPSHPositioningError") or float(m["GPSHPositioningError"]) < SCHATTING) \
                and os.path.basename(p) not in geschat
            if echt:                                                                               # alleen echte plekken
                t = tijd_utc(p, m, trips)
                if t:
                    pool.append((t, lat, lon, os.path.basename(p)))
        elif snap:
            kand.append((p, m))
    pool.sort()
    ptijd = [x[0] for x in pool]
    ex = []
    for z in exports:
        ex += export_hashes(z, lees_export(z))
    van, tot = (min(e["utc"] for e in ex) - VENSTER, max(e["utc"] for e in ex) + VENSTER) if ex else (None, None)
    items = []
    for n, (p, m) in enumerate(kand):
        if vg and n % 20 == 0:
            vg(n, len(kand), f"plekken zoeken: {n} van {len(kand)}")
        naam, ext = os.path.basename(p), os.path.splitext(p)[1].lower()
        it = {"bestand": p, "naam": naam, "grootte": os.path.getsize(p), "doel": os.path.dirname(p), "lat": None, "lon": None}
        t = tijd_utc(p, m, trips)
        bron, reden = "geen bron", "geen tijd bekend"
        if t and ex and van <= t <= tot and ext in media.FOTO:
            h, _ = media.dhash(p)
            beste = min(ex, key=lambda e: media.afst(h, e["h"])) if h is not None else None
            if beste and media.afst(h, beste["h"]) <= MAX_AFST:
                it.update(lat=beste["lat"], lon=beste["lon"])
                bron, reden = "Snapchat-export", f"zelfde snap in de export ({beste['utc']:%d-%m-%Y %H:%M} UTC)"
        if bron == "geen bron" and t:
            i = bisect.bisect_left(ptijd, t)
            buren = [pool[j] for j in (i - 1, i) if 0 <= j < len(pool)]
            buur = min(buren, key=lambda b: abs(b[0] - t), default=None)
            if buur and abs(buur[0] - t) <= VENSTER:
                min_ = round(abs((buur[0] - t).total_seconds()) / 60)
                tekst = f"{min_} min" if min_ < 90 else f"{min_ / 60:.1f} uur".replace(".", ",")
                it.update(lat=buur[1], lon=buur[2])
                bron, reden = "foto ernaast", f"plek van {buur[3]} ({tekst} {'ervoor' if buur[0] <= t else 'erna'})"
            else:
                reden = "geen foto met GPS binnen 1 dag"
        if bron == "geen bron":
            uitkomst = "geen bron"
        elif ext not in SCHRIJFBAAR:
            uitkomst, reden = "overgeslagen", f"{ext}: plek schrijven in dit formaat doet de app (nog) niet"
        else:
            uitkomst = "plek zetten"
        items.append({**it, "uitkomst": uitkomst, "bron": bron, "reden": reden})
    tel = lambda f: sum(1 for i in items if f(i))
    samen = {"al goed": goed,
             "uit Snapchat-export": tel(lambda i: i["uitkomst"] == "plek zetten" and i["bron"] == "Snapchat-export"),
             "van foto ernaast": tel(lambda i: i["uitkomst"] == "plek zetten" and i["bron"] == "foto ernaast"),
             "geen bron": tel(lambda i: i["uitkomst"] == "geen bron"),
             "overgeslagen": tel(lambda i: i["uitkomst"] == "overgeslagen")}
    mb = sum(i["grootte"] for i in items if i["uitkomst"] == "plek zetten") / 1e6
    n = samen["uit Snapchat-export"] + samen["van foto ernaast"]
    return {"items": items, "samenvatting": samen, "MB_kopie": round(mb),
            "melding": f"{goed} Snapchat-bestanden hebben al een plek. {n} krijgen er een "
                       f"({len(exports)} export(s) gebruikt); eerst gaat een kopie ({round(mb)} MB) naar de quarantaine."}


REGISTER = "locaties_geschat.json"


def geschat_register(cfg):
    """Namen van bestanden met een geschatte plek: die zijn nooit bron voor een volgende schatting.
    Naast de GPSHPositioningError in het bestand, want die ontbrak bij video's in de eerste ronde (15 dec);
    daarom ook de plannen van eerdere rondes in werkmap/taken meelezen."""
    namen = set(lees_json(os.path.join(cfg["werkmap"], REGISTER), []) or [])
    d = os.path.join(cfg["werkmap"], "taken")
    for f in (os.listdir(d) if os.path.isdir(d) else []):
        if not f.endswith(".json"):
            continue
        t = lees_json(os.path.join(d, f), {}) or {}
        if t.get("actie") != "locaties" or t.get("fase") not in ("klaar", "fout"):
            continue
        items = t.get("items") or []
        if isinstance(items, str):
            import ast
            items = ast.literal_eval(items)
        namen |= {i["naam"] for i in items if i.get("bron") == "foto ernaast" and i.get("uitkomst") == "plek zetten"}
    return namen


def tags_voor(pad, lat, lon, geschat):
    if os.path.splitext(pad)[1].lower() in media.VIDEO:
        return ["-if", "not $GPSCoordinates", f"-Keys:GPSCoordinates#={lat} {lon} 0", f"-UserData:GPSCoordinates#={lat} {lon} 0"] + \
            ([f"-XMP-exif:GPSHPositioningError={SCHATTING}"] if geschat else [])
    t = ["-if", "not $GPSLatitude", f"-GPSLatitude={abs(lat)}", f"-GPSLatitudeRef={'N' if lat >= 0 else 'S'}",
         f"-GPSLongitude={abs(lon)}", f"-GPSLongitudeRef={'E' if lon >= 0 else 'W'}"]
    return t + ([f"-GPSHPositioningError={SCHATTING}"] if geschat else [])


def _voer_uit(cfg, plan, vg, stop, log=None):
    bib, gedaan, fouten = cfg["bibliotheek"], [], []
    werk = [i for i in plan["items"] if i["uitkomst"] == "plek zetten"]
    nieuw_geschat = set()
    for n, it in enumerate(werk):
        if stop.is_set():
            break
        p = it["bestand"]
        if not os.path.exists(p) or os.path.getsize(p) != it["grootte"]:
            fouten.append(f"{it['naam']}: veranderd sinds de proef, overgeslagen")
            continue
        kopie = os.path.join(cfg["quarantaine"], BACKUP, os.path.relpath(p, bib))
        if not os.path.exists(kopie):
            veilig_kopieren(p, kopie, log)            # eerst het origineel veilig
        ok, melding = media.schrijf_tags(cfg["exiftool"], p, tags_voor(p, it["lat"], it["lon"], it["bron"] != "Snapchat-export"))
        if not ok or melding == "overgeslagen":
            fouten.append(f"{it['naam']}: " + (melding if not ok else "had al een plek, niet aangeraakt"))
            continue
        gedaan.append({"van": p, "naar": p, "lat": it["lat"], "lon": it["lon"]})
        if it["bron"] != "Snapchat-export":
            nieuw_geschat.add(it["naam"])
        vg(n + 1, len(werk), it["naam"])
    if nieuw_geschat:
        reg = os.path.join(cfg["werkmap"], REGISTER)
        os.makedirs(cfg["werkmap"], exist_ok=True)
        schrijf_json_atomair(reg, sorted(set(lees_json(reg, []) or []) | nieuw_geschat))
    return {"gedaan": gedaan, "fouten": fouten,
            "melding": f"{len(gedaan)} bestanden hebben nu een plek." + (f" {len(fouten)} lukten niet (zie lijst)." if fouten else "")}


def voer_uit(cfg, *a, **k):
    """Eén blijvend ExifTool-proces voor alle bestanden (op Windows veel sneller dan één per bestand)."""
    with media.sessie(cfg["exiftool"]):
        return _voer_uit(cfg, *a, **k)


def nacontrole(cfg, res):
    paden = [g["van"] for g in res["gedaan"]]
    metas = {}
    for i in range(0, len(paden), 200):
        metas.update(media.exif(cfg["exiftool"], paden[i:i + 200]))
    fout = []
    for g in res["gedaan"]:
        lat, lon = media.gps(media.meta_van(metas, g["van"]))
        if lat is None or abs(lat - g["lat"]) > 1e-4 or abs(lon - g["lon"]) > 1e-4:
            fout.append(f"{os.path.basename(g['van'])}: plek niet (goed) teruggelezen")
    return fout
