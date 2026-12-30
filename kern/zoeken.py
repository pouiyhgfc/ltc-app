"""Zoeken in de hele bibliotheek (23 dec), voor LTC Foto's. Alleen lezen: foto's worden nooit geschreven.

Eigen zoekbestand <werkmap>/zoek.sqlite (mag altijd weg, wordt opnieuw gemaakt), met per foto:
  basis   datum, tijd, GPS: uit de metadata-cache (metacache), dus snel;
  extra   toestel, zelf ingevulde plaats en land, afmeting: één keer met ExifTool op de achtergrond.
Een zoekopdracht wordt in termen geknipt (plaats, datum, soort, app, toestel, map, naam). Zelfde soort = of, andere
soort = en. Wat hij niet kent gaat naar kern/beeld.py: staat het op de foto, of als tekst erin?"""
import difflib, json, os, re, sqlite3, threading, time
from collections import Counter
from datetime import date, timedelta
from kern import beeld, media, metacache, plaatsen, plekken

NAAM = "zoek.sqlite"
VERSIE = 1                                         # ophogen als de basisgegevens anders berekend worden
DIRECT = 300                                       # zoveel nieuwe bestanden gaan meteen mee; meer: op de achtergrond
STUK, STUK_EXTRA = 400, 100
VERS = 2.0                                         # s: zo lang geldt een ronde door de mappen
norm = plekken.norm
_LOCK = threading.RLock()                          # één die het zoekbestand bijwerkt
_ST = {}                                           # db-pad -> {"t", "rijen", "vocab", "bezig"}
_DBS = set()

MAANDEN = {n: i for i, r in enumerate(("januari jan january", "februari feb february", "maart mrt march", "april apr",
           "mei may", "juni jun june", "juli jul july", "augustus aug august", "september sep sept", "oktober okt oct october",
           "november nov", "december dec"), 1) for n in r.split()}
MAAND_NL = ["januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september", "oktober", "november", "december"]
WEEKDAG = {n: i for i, r in enumerate(("maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag")) for n in r.split()}
SEIZOEN = {"lente": (3, 4, 5), "voorjaar": (3, 4, 5), "zomer": (6, 7, 8), "herfst": (9, 10, 11), "najaar": (9, 10, 11), "winter": (12, 1, 2)}
DAGDEEL = {"ochtend": (6, 12), "middag": (12, 18), "avond": (18, 24), "nacht": (0, 6)}
FEEST = {"kerst": ("12-24", "12-25", "12-26"), "kerstmis": ("12-24", "12-25", "12-26"), "oud en nieuw": ("12-31", "01-01"),
         "koningsdag": ("04-27",)}
SOORT = {"foto": "foto", "fotos": "foto", "video": "video", "videos": "video", "film": "video", "filmpje": "video", "filmpjes": "video"}
APPS = {"whatsapp": "WhatsApp", "snapchat": "Snapchat", "snap": "Snapchat", "snaps": "Snapchat", "line": "LINE", "drone": "Drone",
        "screenshot": "Screenshots", "screenshots": "Screenshots", "schermafbeelding": "Screenshots", "schermafbeeldingen": "Screenshots",
        "camera": "Camera", "panorama": "Panorama", "panoramas": "Panorama", "burst": "Burst", "youcut": "YouCut"}
STOP = set("in van uit op de het een met en of mijn alle bij naar tijdens te ik we wij waar was is om aan door dat die foto's from the at of "
           "afbeelding afbeeldingen s t".split())
KORT_LAND = {"vs", "uk", "vae"}
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-", re.I)


# ---------- zoekbestand ----------
def _db(cfg):
    return os.path.join(cfg["werkmap"], NAAM)


def koppel(cfg):
    """Bij app-start (beide apps): na 'Gegevens aanpassen' of bewerken vergeet het zoekbestand die foto."""
    _DBS.add(_db(cfg))


def _verbind(cfg):
    os.makedirs(cfg["werkmap"], exist_ok=True)
    _DBS.add(_db(cfg))
    c = sqlite3.connect(_db(cfg), timeout=30)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("CREATE TABLE IF NOT EXISTS foto(k TEXT PRIMARY KEY, pad TEXT, g INTEGER, m REAL, v TEXT, dag TEXT, tijd TEXT, "
              "klok TEXT, la REAL, lo REAL, x TEXT)")
    return c


def dagen(cfg, trips=()):
    """30 dec: {dag: aantal bestanden} voor de stippen in de kalender; leeg zolang er nog niets is ingelezen."""
    if not os.path.exists(_db(cfg)):
        return {}
    try:
        bijwerken(cfg, trips, direct=DIRECT)
        c = _verbind(cfg)
        try:
            return dict(c.execute("SELECT dag, COUNT(*) FROM foto WHERE dag IS NOT NULL AND dag != '' GROUP BY dag"))
        finally:
            c.close()
    except sqlite3.Error:
        return {}


def _vergeet(pad):
    for db in list(_DBS):
        if os.path.exists(db):
            try:
                c = sqlite3.connect(db, timeout=30)
                try:
                    with c:
                        c.execute("DELETE FROM foto WHERE k=?", (metacache._sleutel(pad),))
                finally:
                    c.close()
            except sqlite3.Error:
                pass
        if db in _ST:
            _ST[db]["t"] = 0


media.NA_SCHRIJVEN.append(_vergeet)


def _opzij(cfg):
    """Kapot zoekbestand: opzij zetten (nooit wissen) en opnieuw beginnen."""
    for e in ("", "-wal", "-shm"):
        try:
            os.replace(_db(cfg) + e, _db(cfg) + ".kapot" + e)
        except OSError:
            pass


def _loop(bib):
    """{sleutel: (pad, grootte, mtime)} van alle foto's en video's; os.scandir, dus zonder losse stat op Windows."""
    uit, rij = {}, [bib]
    while rij:
        try:
            with os.scandir(rij.pop()) as it:
                for e in it:
                    if e.name.startswith("."):
                        continue
                    if e.is_dir(follow_symlinks=False):
                        rij.append(e.path)
                    elif media.is_media(e.name) and e.is_file():
                        st = e.stat()
                        uit[metacache._sleutel(e.path)] = (e.path, st.st_size, st.st_mtime)
        except OSError:
            continue
    return uit


def _basis(cfg, trips, deel, v):
    """Datum, tijd en GPS voor een stukje bestanden [(k, pad, g, m)]."""
    metas = metacache.lees(cfg, [d[1] for d in deel], stats={d[1]: (d[2], d[3]) for d in deel})
    uit = []
    for k, pad, g, m in deel:
        rec = media.meta_van(metas, pad)
        dt, bron = media.datum(pad, rec, trips, mtime=m)
        la, lo = media.gps(rec)
        zonder = bron in media.ZONDER_TIJD
        uit.append((k, pad, g, m, v, dt.strftime("%Y-%m-%d") if dt else None, dt.strftime("%H:%M") if dt and not zonder else None,
                    (dt.strftime("%Y-%m-%d") + ("Z" if zonder else dt.strftime("%H:%M:%S"))) if dt else "", la, lo, None))
    return uit


def _bewaar(cfg, rijen):
    c = _verbind(cfg)
    try:
        with c:
            c.executemany("""INSERT INTO foto VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(k) DO UPDATE SET pad=excluded.pad, v=excluded.v,
                          dag=excluded.dag, tijd=excluded.tijd, klok=excluded.klok, la=excluded.la, lo=excluded.lo,
                          x=CASE WHEN g=excluded.g AND m=excluded.m THEN x END, g=excluded.g, m=excluded.m""", rijen)   # x (toestel, plaats) blijft als het bestand gelijk bleef
    finally:
        c.close()


def bijwerken(cfg, trips, stop=None, wacht_als=lambda: False, direct=None):
    """Zoekbestand gelijk maken met de mappen. direct=n: hooguit n nieuwe bestanden, rest later. Geeft (klaar, totaal)."""
    v = f"{VERSIE}|" + str(hash_trips(trips))
    with _LOCK:
        nu = _loop(cfg["bibliotheek"])
        c = _verbind(cfg)
        try:
            oud = {k: (pad, g, m, x) for k, pad, g, m, x in c.execute("SELECT k,pad,g,m,v FROM foto")}
            weg = [(k,) for k in oud if k not in nu]
            if weg:
                with c:
                    c.executemany("DELETE FROM foto WHERE k=?", weg)
        finally:
            c.close()
    nieuw = [(k,) + t for k, t in nu.items() if oud.get(k) != t + (v,)]
    nieuw.sort(key=lambda d: d[1], reverse=True)                       # nieuwste jaar eerst
    klaar = len(nu) - len(nieuw)
    if direct is not None and len(nieuw) > direct:
        return klaar, len(nu)
    for i in range(0, len(nieuw), STUK):
        while wacht_als() and not (stop and stop.is_set()):
            time.sleep(0.5)
        if stop and stop.is_set():
            break
        deel = nieuw[i:i + STUK]
        with _LOCK:
            _bewaar(cfg, _basis(cfg, trips, deel, v))
        klaar += len(deel)
        if _db(cfg) in _ST:
            _ST[_db(cfg)].update(bezig=(klaar, len(nu)), t=0)
    return klaar, len(nu)


def hash_trips(trips):
    import zlib
    return zlib.crc32(json.dumps(trips, sort_keys=True, default=str).encode("utf-8"))


def extra(cfg, stop=None, wacht_als=lambda: False, rust=True):
    """Toestel, eigen plaats/land en afmeting erbij, op de achtergrond en rustig aan. Geeft het aantal gelezen bestanden."""
    n = 0
    with media.sessie(cfg["exiftool"]):
        while not (stop and stop.is_set()):
            if wacht_als():
                time.sleep(1); continue
            c = _verbind(cfg)
            try:
                deel = c.execute("SELECT k,pad,g,m FROM foto WHERE x IS NULL ORDER BY klok DESC LIMIT ?", (STUK_EXTRA,)).fetchall()
            finally:
                c.close()
            if not deel:
                return n
            t0 = time.time()
            r = media._exiftool(cfg["exiftool"], ["-j", "-n", "-XMP:City", "-XMP:Country", "-Make", "-Model", "-AndroidMake", "-AndroidModel",
                                                  "-ImageWidth", "-ImageHeight"], [d[1] for d in deel], 300)
            gelezen = {os.path.normcase(os.path.normpath(x["SourceFile"])): x for x in json.loads(r.stdout.decode("utf-8", "replace") or "[]")}
            with _LOCK:
                c = _verbind(cfg)
                try:
                    with c:                                      # alleen als het bestand intussen niet veranderd is
                        c.executemany("UPDATE foto SET x=? WHERE k=? AND g=? AND m=?",
                                      [(json.dumps(_kort(gelezen.get(k, {})), ensure_ascii=False), k, g, m) for k, _, g, m in deel])
                finally:
                    c.close()
            if _db(cfg) in _ST:
                _ST[_db(cfg)]["t"] = 0
            n += len(deel)
            if rust:
                time.sleep(max(0.2, time.time() - t0))           # hooguit ~half een kern: laptop blijft koel
    return n


def _kort(x):
    toestel = " ".join(str(x.get(a) or x.get(b) or "").strip() for a, b in (("Make", "AndroidMake"), ("Model", "AndroidModel"))).strip()
    uit = {"t": toestel, "p": str(x.get("City") or "").strip(), "l": str(x.get("Country") or "").strip(),
           "w": x.get("ImageWidth"), "h": x.get("ImageHeight")}
    return {k: v for k, v in uit.items() if v}


def achtergrond(cfg, trips, stop, wacht_als=lambda: False):
    """Draait bij de start van LTC Foto's: eerst de basis (snel), dan toestel en eigen plaats."""
    st = _ST.setdefault(_db(cfg), _leeg())
    t0 = time.time()
    try:
        a, van = bijwerken(cfg, trips(), stop)
        st.update(bezig=None, t=0)
        rijen(cfg, trips())                                      # plaatsnamen alvast klaar: eerste zoekopdracht is dan direct
        print(f"Zoeken: {a} van {van} bestanden klaar in {time.time() - t0:.1f} s", flush=True)
        t1 = time.time()
        n = extra(cfg, stop, wacht_als)
        if n:
            print(f"Zoeken: toestel en plaats van {n} bestanden gelezen in {time.time() - t1:.0f} s", flush=True)
    except Exception as e:                                       # zoeken is extra: kijken moet altijd blijven werken
        print(f"Zoeken: bijwerken gestopt ({type(e).__name__}: {e})", flush=True)
    finally:
        st["bezig"] = None


def bekijken(cfg, trips, stop, wacht_als=lambda: False):
    """Na achtergrond(): laat beeld_werker de foto's bekijken en lezen. Loopt zolang LTC Foto's open is."""
    while not stop.is_set():                                     # elke 10 min kijken of er nieuwe bij zijn
        try:
            beeld.lees_in(cfg, rijen(cfg, trips())["rijen"], stop, wacht_als)
        except Exception as e:
            print(f"Foto's bekijken gestopt ({type(e).__name__}: {e})", flush=True)
        stop.wait(600)


# ---------- rijen in het geheugen ----------
class Rij:
    __slots__ = ("pad", "naam", "map", "video", "dag", "tijd", "klok", "gps", "plek", "cc", "namen", "hoofd", "mapwoorden", "toestel", "app",
                 "naamwoorden", "eigen", "af", "sleutel")


def _leeg():
    return {"t": 0, "rijen": [], "vocab": None, "bezig": None}


def app_van(naam, rel):
    n, top = naam.lower(), rel.lower()
    if n.startswith("screenshot") or top.startswith("screenshots"):
        return {"Screenshots"} | ({"LINE"} if "/line" in top else set())
    uit = set()
    if media.is_whatsapp(naam) or "whatsapp" in top:
        uit.add("WhatsApp")
    if n.startswith("snapchat"):
        uit.add("Snapchat")
    if n.startswith("line_") or "/line" in top:
        uit.add("LINE")
    if "dji" in n:
        uit.add("Drone")
    if n.startswith("pano"):
        uit.add("Panorama")
    if "burst" in n:
        uit.add("Burst")
    if "youcut" in n:
        uit.add("YouCut")
    if not uit - {"Panorama", "Burst"} and re.match(r"(img|vid|pxl|mvimg|dsc|pano|mov)_\d", n):
        uit.add("Camera")
    return uit


_MAPC = {}


def _mapwoorden(rel):
    """Woorden uit de mapnamen; jaartallen niet (die gaan via de datum), wel hele namen zoals 'stage foto s'."""
    if rel not in _MAPC:
        uit = {}
        for seg in rel.split("/"):
            kaal = re.sub(r"^\d{4}(-\d{2}(-\d{2})?)?\s*", "", seg).strip()
            if not kaal:
                continue
            uit[norm(re.sub(r"[()&,]+", " ", kaal))] = kaal
            for w in re.split(r"[\s()&,]+", kaal):
                if len(w) >= 3 and norm(w) not in STOP:
                    uit.setdefault(norm(w), w)
        uit.pop("", None)
        _MAPC[rel] = uit
    return _MAPC[rel]


def _maak_rij(bib, t):
    pad, dag, tijd, klok, la, lo, x, g, m = t
    r = Rij()
    r.pad, r.naam, r.dag, r.tijd, r.klok = pad, os.path.basename(pad), dag, tijd, klok or ""
    r.sleutel = beeld.sleutel(pad, g, m)
    r.map = os.path.relpath(os.path.dirname(pad), bib).replace("\\", "/")
    r.video = os.path.splitext(pad)[1].lower() in media.VIDEO
    r.gps = [la, lo] if la is not None else None
    r.af = x is not None                                         # toestel en eigen plaats al gelezen
    x = json.loads(x) if x else {}
    b = plekken.bij(round(la, 3), round(lo, 3)) if la is not None else None
    r.namen, r.cc, r.hoofd, r.plek = (b["namen"], b["cc"], b["hoofd"], b["label"]) if b else ({}, None, None, "")
    r.eigen = bool(x.get("p") or x.get("l"))
    if r.eigen:                                                  # zelf ingevuld bij Gegevens aanpassen: telt altijd mee
        cc = plaatsen.land_code(x.get("l")) if x.get("l") else r.cc
        r.namen = {**r.namen, **(plekken.schrijfwijzen(x["p"], cc) if x.get("p") else {})}
        r.hoofd, r.cc = x.get("p") or r.hoofd, cc or r.cc
        r.plek = ", ".join(y for y in (x.get("p"), x.get("l") or (plaatsen.land_naam(cc) if cc else None)) if y)
        if x.get("l") and not cc:
            r.namen[norm(x["l"])] = x["l"]
    r.mapwoorden = _mapwoorden(r.map)
    r.toestel = x.get("t") or ""
    r.app = app_van(r.naam, r.map)
    if "dji" in r.toestel.lower():
        r.app = r.app | {"Drone"}
    r.naamwoorden = () if _UUID.search(r.naam) else tuple(norm(w) for w in re.findall(r"[^\W\d_]{3,}", os.path.splitext(r.naam)[0]))
    return r


def rijen(cfg, trips):
    """Alle foto's, hooguit VERS seconden oud; pas opnieuw opgebouwd als er iets veranderde."""
    st = _ST.setdefault(_db(cfg), _leeg())
    with _LOCK:
        if st["t"] and time.time() - st["t"] < VERS:
            return st
        for poging in range(2):
            try:
                klaar, van = bijwerken(cfg, trips, direct=DIRECT)
                c = _verbind(cfg)
                try:
                    ruw = c.execute("SELECT pad,dag,tijd,klok,la,lo,x,g,m FROM foto").fetchall()
                finally:
                    c.close()
                break
            except sqlite3.DatabaseError as e:
                if poging or (isinstance(e, sqlite3.OperationalError) and "locked" in str(e).lower()):
                    raise
                _opzij(cfg)
        ruw.sort()
        if ruw != st.get("ruw"):
            oud = {r[0]: (r, x) for r, x in zip(st.get("ruw") or (), st["rijen"])}
            st["rijen"] = [oud[t[0]][1] if t[0] in oud and oud[t[0]][0] == t else _maak_rij(cfg["bibliotheek"], t) for t in ruw]
            st["ruw"], st["vocab"] = ruw, None
        st["onaf"] = (klaar, van) if klaar < van else None
        st["t"] = time.time()
        return st


def verouderd(cfg):
    """De volgende zoekopdracht kijkt opnieuw in de mappen (na weggooien, terugzetten of bewerken)."""
    if _db(cfg) in _ST:
        _ST[_db(cfg)]["t"] = 0


def over(cfg, trips, pad):
    k = metacache._sleutel(pad)
    r = next((r for r in rijen(cfg, trips)["rijen"] if metacache._sleutel(r.pad) == k), None)
    return {"plek": r.plek, "toestel": r.toestel, "map": r.map, "af": r.af,
            "tekst": " · ".join(beeld.teksten(cfg).get(r.sleutel, ("",))[0].split("\n"))[:240]} if r else {}


def _vocab(st):
    """Alle woorden die in de bibliotheek voorkomen: {norm: [aantal, mooi, soort]}. Nodig voor meerwoordnamen, afmaken en tikfouten."""
    if st["vocab"] is None:
        v = {}

        def erbij(k, mooi, soort):
            x = v.setdefault(k, [0, mooi, soort])
            x[0] += 1
        for r in st["rijen"]:
            gezien = set()
            for k, mooi in r.namen.items():
                if k not in gezien:
                    gezien.add(k); erbij(k, mooi, "plaats")
            if r.cc:
                k = norm(plaatsen.land_naam(r.cc))
                if k not in gezien:
                    gezien.add(k); erbij(k, plaatsen.land_naam(r.cc), "plaats")
            for k, mooi in r.mapwoorden.items():
                if k not in gezien:
                    gezien.add(k); erbij(k, mooi, "map")
            for w in {r.toestel, *(x for x in r.toestel.split() if len(x) >= 3)} - {""}:      # hele naam en losse woorden
                if norm(w) not in gezien:
                    gezien.add(norm(w)); erbij(norm(w), w, "toestel")
        st["vocab"] = v
    return st["vocab"]


# ---------- zoekopdracht begrijpen ----------
def _dagfilter(van, tot):
    return lambda r: bool(r.dag) and van <= r.dag <= tot


def _datum_term(w, i, ruw, nu):
    """Datum vanaf woord i: (aantal woorden, soort, label, test) of None."""
    n = len(w)
    a = w[i]
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", ruw[i]) or None
    if m or re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", ruw[i]):
        d = [int(x) for x in re.findall(r"\d+", ruw[i])]
        j, mnd, dg = d if m else d[::-1]
        try:
            iso = date(j, mnd, dg).isoformat()
        except ValueError:
            return None
        return 1, "dag", f"{dg} {MAAND_NL[mnd - 1]} {j}", _dagfilter(iso, iso)
    m = re.fullmatch(r"(\d{4})-(\d{1,2})", ruw[i])
    if m and 1 <= int(m[2]) <= 12:
        s = f"{m[1]}-{int(m[2]):02d}"
        return 1, "dag", f"{MAAND_NL[int(m[2]) - 1]} {m[1]}", lambda r: bool(r.dag) and r.dag.startswith(s)
    if re.fullmatch(r"\d{1,2}", a) and 1 <= int(a) <= 31:            # 15 oktober [2025], 10 tot 15 oktober [2025]
        j, tot = i + 1, int(a)
        if j + 1 < n and w[j] in ("tot", "t/m", "tm") and re.fullmatch(r"\d{1,2}", w[j + 1]):
            tot, j = int(w[j + 1]), j + 2
        if j < n and w[j] in MAANDEN:
            mnd, j, van = MAANDEN[w[j]], j + 1, int(a)
            jaar = int(w[j]) if j < n and re.fullmatch(r"(?:19|20)\d\d", w[j]) else None
            label = f"{van}{f' t/m {tot}' if tot != van else ''} {MAAND_NL[mnd - 1]}" + (f" {jaar}" if jaar else "")
            return (j + (1 if jaar else 0) - i, "dag", label,
                    lambda r: bool(r.dag) and int(r.dag[5:7]) == mnd and van <= int(r.dag[8:]) <= tot and (not jaar or int(r.dag[:4]) == jaar))
    if a == "dag" and i + 1 < n and re.fullmatch(r"\d{1,2}", w[i + 1]) and 1 <= int(w[i + 1]) <= 31:
        dg = f"{int(w[i + 1]):02d}"
        return 2, "dag", f"de {int(dg)}e van de maand", lambda r: bool(r.dag) and r.dag[8:] == dg
    if re.fullmatch(r"(?:19|20)\d\d", a):
        if i + 2 < n and w[i + 1] in ("tot", "t/m", "tm") and re.fullmatch(r"(?:19|20)\d\d", w[i + 2]):
            return 3, "jaar", f"{a} t/m {w[i + 2]}", _dagfilter(a + "-01-01", w[i + 2] + "-12-31")
        return 1, "jaar", a, lambda r: bool(r.dag) and r.dag[:4] == a
    if a in MAANDEN:
        k = MAANDEN[a]
        if i + 2 < n and w[i + 1] in ("tot", "t/m", "tm") and w[i + 2] in MAANDEN:
            e = MAANDEN[w[i + 2]]
            mm = set(range(k, e + 1)) if k <= e else set(range(k, 13)) | set(range(1, e + 1))
            return 3, "maand", f"{MAAND_NL[k - 1]} t/m {MAAND_NL[e - 1]}", lambda r: bool(r.dag) and int(r.dag[5:7]) in mm
        return 1, "maand", MAAND_NL[k - 1], lambda r: bool(r.dag) and int(r.dag[5:7]) == k
    if a in SEIZOEN:
        return 1, "maand", a, lambda r: bool(r.dag) and int(r.dag[5:7]) in SEIZOEN[a]
    for nn in (3, 1):
        f = " ".join(w[i:i + nn])
        if i + nn <= n and f in FEEST:
            return nn, "dag", f, lambda r: bool(r.dag) and r.dag[5:] in FEEST[f]
    if a in WEEKDAG or a == "weekend":
        wd = {5, 6} if a == "weekend" else {WEEKDAG[a]}
        return 1, "weekdag", a, lambda r: bool(r.dag) and date.fromisoformat(r.dag).weekday() in wd
    kaal = a[:-1] if a.endswith("s") else a
    if kaal in DAGDEEL:
        h1, h2 = DAGDEEL[kaal]
        return 1, "dagdeel", kaal, lambda r: bool(r.tijd) and h1 <= int(r.tijd[:2]) < h2
    los = {"vandaag": 0, "gisteren": 1, "eergisteren": 2}
    if a in los:
        d = (nu - timedelta(days=los[a])).isoformat()
        return 1, "periode", a, _dagfilter(d, d)
    if i + 1 < n and a in ("deze", "dit", "vorige", "vorig", "afgelopen") and w[i + 1] in ("week", "maand", "jaar"):
        terug = a in ("vorige", "vorig")
        if a == "afgelopen":
            van, tot = nu - timedelta(days={"week": 7, "maand": 31, "jaar": 365}[w[i + 1]]), nu
        elif w[i + 1] == "week":
            van = nu - timedelta(days=nu.weekday() + (7 if terug else 0)); tot = van + timedelta(days=6)
        elif w[i + 1] == "maand":
            e = nu.replace(day=1)
            van, tot = ((e - timedelta(days=1)).replace(day=1), e - timedelta(days=1)) if terug else (e, nu)
        else:
            j = nu.year - (1 if terug else 0)
            van, tot = date(j, 1, 1), date(j, 12, 31)
        return 2, "periode", f"{a} {w[i + 1]}", _dagfilter(van.isoformat(), tot.isoformat())
    return None


def _plek_term(k):
    cc = plaatsen.land_code(k) if len(k) > 2 or k in KORT_LAND else None
    return lambda r: k in r.namen or (cc is not None and r.cc == cc) or k in r.mapwoorden


def _woord_term(k, st, vocab):
    """Plaats, land, map of toestel met precies deze naam: (soort, label, test) of None."""
    cc = plaatsen.land_code(k) if len(k) > 2 or k in KORT_LAND else None
    v = vocab.get(k)
    if cc:
        return "plaats", plaatsen.land_naam(cc), _plek_term(k)
    if not v:
        return None
    if v[2] == "toestel":
        return "toestel", v[1], lambda r: k == norm(r.toestel) or k in {norm(x) for x in r.toestel.split()}
    return v[2], v[1], _plek_term(k)


def ontleed(tekst, st, nu=None, namen_afmaken=True):
    """-> (termen, rest). Term: {soort, label, van, tot, niet, test, alt}; van/tot = plek in de tekst (voor het kruisje)."""
    nu = nu or date.today()
    vocab = _vocab(st)
    stuk = [(m.start(), m.end(), m[1] or m.group(), bool(m[1])) for m in re.finditer(r'"([^"]+)"|(?:\d+,\d+|[^\s,;"])+', tekst)]
    ruw = [s[2].strip("()[]?!.:") for s in stuk]
    w = [r.lower() if r.lower() in ("t/m",) else norm(r) for r in ruw]
    termen, rest, i, niet, niet_van = [], [], 0, False, None

    def term(n, soort, label, test, alt=(), treft=None):
        nonlocal i, niet, niet_van
        termen.append({"soort": soort, "label": label, "van": niet_van if niet and niet_van is not None else stuk[i][0],
                       "tot": stuk[i + n - 1][1], "niet": niet, "test": test, "alt": list(alt), "treft": treft})
        i += n; niet, niet_van = False, None
    while i < len(w):
        a = w[i]
        if stuk[i][3]:                                                   # tussen aanhalingstekens: letterlijk in de tekst op de foto
            treft = _in_tekst(ruw[i], st)
            term(1, "tekst", f"tekst: {ruw[i]}", lambda r, t=treft: r.sleutel in t, treft=treft); continue
        if not a:
            i += 1; continue
        if a in ("geen", "zonder", "niet", "met") and i + 1 < len(w) and w[i + 1] in ("locatie", "plaats", "gps", "locaties", "plek"):
            zonder = a != "met"
            term(2, "locatie", "zonder locatie" if zonder else "met locatie", lambda r, z=zonder: (r.gps is None and not r.eigen) == z); continue
        if a in ("geen", "zonder", "niet") and i + 1 < len(w):
            niet, niet_van = True, stuk[i][0]; i += 1; continue
        if ruw[i].startswith("-") and len(ruw[i]) > 2 and not ruw[i][1].isdigit():
            niet, niet_van = True, stuk[i][0]; ruw[i] = ruw[i][1:]; w[i] = a = norm(ruw[i])
        d = _datum_term(w, i, ruw, nu)
        if d:
            alt = [{"tekst": f'"{ruw[i]}"', "van": stuk[i][0], "tot": stuk[i][1]}] if d[1] == "jaar" and d[0] == 1 and _in_tekst(ruw[i], st) else []
            term(*d, alt); continue
        if re.fullmatch(r"[2-9]", a) and i + 1 < len(w) and re.match(r"[^\W\d]{3}", w[i + 1]) and w[i + 1] not in SOORT:   # '2 honden': tellen kan niet
            tel = (stuk[i][0], stuk[i][1]); i += 1
            rest.append({"woord": ruw[i - 1], "van": tel[0], "tot": tel[1], "tip": None, "plaats": False, "tel": True, "niet": False}); continue
        if a in SOORT:
            vid = SOORT[a] == "video"
            term(1, "soort", "video's" if vid else "foto's", lambda r, v=vid: r.video == v); continue
        gevonden = None
        for n in range(min(7, len(w) - i), 1, -1):                        # langste naam eerst: 'hong kong', 'sun moon lake'
            t = _woord_term(" ".join(w[i:i + n]), st, vocab)
            if t:
                gevonden = (n,) + t; break
        if not gevonden and a in APPS:
            naam = APPS[a]
            gevonden = (1, "app", naam, lambda r, x=naam: x in r.app)
        if not gevonden and a in STOP:
            i += 1; continue
        if not gevonden:
            t = _woord_term(a, st, vocab)
            gevonden = (1,) + t if t else None
        if gevonden:
            term(*gevonden); continue
        if re.search(r"\d", a):
            t = _getal_term(ruw[i], st)
            alt = [{"tekst": f"dag {int(a)}", "van": stuk[i][0], "tot": stuk[i][1]}] if re.fullmatch(r"\d{1,2}", a) and 1 <= int(a) <= 31 else []
            if t:
                term(1, *t[:3], alt, t[3]); continue
            rest.append({"woord": ruw[i], "van": stuk[i][0], "tot": stuk[i][1], "tip": alt[0]["tekst"] if alt else None, "plaats": False, "getal": True, "niet": niet})
            niet, niet_van = False, None; i += 1; continue
        t = _naam_term(a, ruw[i], st)
        if t:
            term(1, *t); continue
        kand = _afmaken(a, vocab) if i == len(w) - 1 and not tekst[-1:].isspace() and len(a) >= 3 else []
        if kand and (namen_afmaken or kand[0][2] in ("datum", "vast")):
            k = kand[0]
            alt = [{"tekst": x[1], "van": stuk[i][0], "tot": stuk[i][1]} for x in kand[1:4]]
            t = _datum_term([k[0]], 0, [k[0]], nu) if k[2] == "datum" else None
            if t:
                term(1, *t[1:], alt)
            elif k[2] == "vast":
                sub = ontleed(k[0], st, nu)[0][0]
                term(1, sub["soort"], sub["label"], sub["test"], alt)
            else:
                term(1, *_woord_term(k[0], st, vocab), alt)
            continue
        n, stad = next(((n, x) for n in range(min(4, len(w) - i), 0, -1) for x in [plekken.bekend(" ".join(w[i:i + n]))] if x), (1, None))
        tip = kand[0][1] if kand else _tip(a, vocab) if n == 1 else None                          # stad: bestaat, maar geen foto's daar
        rest.append({"woord": stad or ruw[i], "van": stuk[i][0], "tot": stuk[i + n - 1][1], "tip": tip, "plaats": bool(stad), "kan": bool(kand),
                     "niet": niet})
        niet, niet_van = False, None
        i += n
    return termen, rest


def _in_tekst(q, st):
    """{sleutel: 1 of 2} van foto's waar dit getal of deze woorden in de tekst staan."""
    if re.search(r"\d", q) and not re.search(r"[^\W\d]", q):
        return {k: n for k, (_, p) in (st.get("tekst") or {}).items() if (n := beeld.getal_past(q, p))}
    return {k: 2 for k, (_, p) in (st.get("tekst") or {}).items() if beeld.woorden_passen(q, p)}


def _getal_term(ruw, st):
    """Getal of code: in de tekst op de foto, en vanaf 4 tekens ook als stuk van de bestandsnaam (20251015, WA0012)."""
    z, treft = ruw.lower(), _in_tekst(ruw, st)
    naam = len(z) >= 4 and any(z in r.naam.lower() for r in st["rijen"])
    if not naam and not treft:
        return None
    return "getal", ruw, lambda r: r.sleutel in treft or (naam and z in r.naam.lower()), treft


def _naam_term(a, ruw, st):
    """In de bestandsnaam: een heel woord."""
    if len(a) < 3 or not any(a == x for r in st["rijen"] for x in r.naamwoorden):
        return None
    return "naam", ruw, lambda r: a in r.naamwoorden


def _afmaken(a, vocab):
    vast = [(k, k, "datum", 0) for k in list(MAANDEN) + list(SEIZOEN) + list(WEEKDAG) + ["vandaag", "gisteren"] if len(k) > 4 and k.startswith(a)]
    vast += [(k, v, "vast", 0) for k, v in {**{x: x for x in ("videos", "fotos")}, **APPS}.items() if len(k) > 4 and k.startswith(a)]
    namen = sorted(((k, v[1], v[2], v[0]) for k, v in vocab.items() if k.startswith(a)), key=lambda x: -x[3])
    uit, gezien = [], set()
    for x in (vast[:1] + namen) if len(a) >= 4 or not namen else (namen + vast[:1]):
        if norm(x[1]) not in gezien:
            gezien.add(norm(x[1])); uit.append(x)
    return uit


def _tip(a, vocab):
    if len(a) < 4:
        return None
    lijst = {**{k: k for k in list(MAANDEN) + list(APPS) if len(k) > 4}, **{k: v[1] for k, v in vocab.items()}}
    m = difflib.get_close_matches(a, list(lijst), n=1, cutoff=0.78)
    return lijst[m[0]] if m else None


# ---------- zoeken ----------
OVERLAP = {"plaats", "map", "toestel", "naam"}       # 'tokio japan' = en (overlapt), 'taipei tainan' = of (overlapt niet)


def _filter(rij, termen, soorten=None):
    for soort in dict.fromkeys(t["soort"] for t in termen if not t["niet"]):
        if soorten is not None and soort not in soorten:
            continue
        tt = [t["test"] for t in termen if t["soort"] == soort and not t["niet"]]
        samen = [r for r in rij if all(f(r) for f in tt)] if len(tt) == 1 or soort in OVERLAP else []
        rij = samen or [r for r in rij if any(f(r) for f in tt)]
    for t in termen:
        if t["niet"]:
            rij = [r for r in rij if not t["test"](r)]
    return rij


def _ruim(alle, termen):
    """Foto's zonder locatie op dagen waarop (bijna) alle foto's mét locatie in die plaats zijn: waarschijnlijk ook daar."""
    plek = [t for t in termen if t["soort"] == "plaats" and not t["niet"]]
    if not plek or any(t["soort"] == "locatie" for t in termen):
        return []
    met, raak = Counter(), Counter()
    raakt = {id(r) for r in _filter([r for r in alle if r.gps or r.eigen], plek)}
    for r in alle:
        if r.dag and (r.gps or r.eigen):
            met[r.dag] += 1
            raak[r.dag] += id(r) in raakt
    dagen = {d for d, n in raak.items() if n >= 2 and n >= 0.8 * met[d]}
    rest = [r for r in alle if r.gps is None and not r.eigen and r.dag in dagen]
    return _filter(rest, [t for t in termen if t not in plek])


def _past(cfg, st, zin):
    """{sleutel: (score, seconde, in tekst)} voor woorden die geen gegeven zijn: op de foto te zien, of als tekst erin."""
    uit = {k: (x, sec, False) for k, (x, sec) in beeld.scores(cfg, zin).items()}
    for k in _in_tekst(zin, st):
        uit[k] = (max(uit.get(k, (beeld.MISSCHIEN,))[0], beeld.MISSCHIEN) + .06, None, True)
    return uit


def zoek(cfg, trips, tekst, ruim=False, oudste=False, nu=None, volgorde=None):
    t0 = time.perf_counter()
    st = rijen(cfg, trips)
    ziet = beeld.actief(cfg)
    st["tekst"] = beeld.teksten(cfg) if ziet else {}

    def zin(rest, niet=False):
        return " ".join(tekst[x["van"]:x["tot"]] for x in rest if not x.get("getal") and not x.get("tel") and bool(x["niet"]) == niet)
    termen, rest = ontleed(tekst, st, nu, namen_afmaken=not ziet)
    past = _past(cfg, st, zin(rest)) if ziet and zin(rest) else {}
    if ziet and any(x.get("kan") for x in rest) and not any(x[0] >= beeld.ZEKER for x in past.values()):
        termen, rest = ontleed(tekst, st, nu)                    # 'kaoh' lijkt nergens op: toch afmaken tot Kaohsiung
        past = _past(cfg, st, zin(rest)) if zin(rest) else {}
    basis = _filter(st["rijen"], termen) if termen else st["rijen"] if past else []
    kan_ruim = [r for r in _ruim(st["rijen"], termen)] if termen else []
    weg = {k for k, x in _past(cfg, st, zin(rest, True)).items() if x[0] >= beeld.ZEKER * .85} if ziet and zin(rest, True) else set()
    if past or weg:                                              # deze woorden zijn nu begrepen: gewone chips
        begrepen = [x for x in rest if not x.get("getal") and not x.get("tel") and (weg if x["niet"] else past)]
        rest = [x for x in rest if x not in begrepen]
        termen += [{"soort": "beeld", "label": tekst[x["van"]:x["tot"]], "van": x["van"], "tot": x["tot"], "niet": x["niet"], "treft": None,
                    "alt": [{"tekst": x["tip"], "van": x["van"], "tot": x["tot"]}] if x.get("kan") else []} for x in begrepen]
        termen.sort(key=lambda x: x["van"])
    raak = [r for r in basis if (not past or r.sleutel in past) and r.sleutel not in weg]
    al = {id(r) for r in raak}
    extra_rij = [r for r in kan_ruim if id(r) not in al and (not past or r.sleutel in past) and r.sleutel not in weg]
    vermoed = {id(r) for r in extra_rij} if ruim else set()
    lijst = raak + extra_rij if ruim else raak
    teksten = [t["treft"] for t in termen if t.get("treft") and not t["niet"]]
    volgorde = volgorde or ("oud" if oudste else "best")

    def item(r):
        it = {"naam": r.naam, "pad": r.pad, "video": r.video, "dag": r.dag, "tijd": r.tijd, "gps": r.gps, "map": r.map, "plek": r.plek, "toestel": r.toestel}
        if id(r) in vermoed:
            it["vermoed"] = True
        x = past.get(r.sleutel)
        if (x and x[2]) or any(r.sleutel in t for t in teksten):
            it["waarom"] = beeld.stukje(st["tekst"][r.sleutel][0], zin_alles)
        elif x and x[1] is not None:
            it["sec"] = x[1]
        return it
    zin_alles = " ".join(tekst[t["van"]:t["tot"]].strip('"') for t in termen if t["soort"] in ("beeld", "tekst", "getal"))
    dagen = []
    if past:                                                     # zeker eerst; wat er misschien op lijkt krijgt een eigen kopje
        lijst.sort(key=lambda r: -past[r.sleutel][0])
        zeker = [r for r in lijst if past[r.sleutel][0] >= beeld.ZEKER]
        lijst = zeker + [r for r in lijst if past[r.sleutel][0] < beeld.ZEKER][:beeld.MAX_MISSCHIEN]
        if volgorde == "best":
            dagen = [{"dag": None, "kop": k, "items": [item(r) for r in x]} for k, x in (("Past goed", zeker), ("Misschien", lijst[len(zeker):])) if x]
    elif teksten and volgorde == "best":                         # precies dit getal vóór een deel van een getal, en vóór bestandsnamen
        rang = {id(r): max((t.get(r.sleutel, 0) for t in teksten), default=0) for r in lijst}
        lijst.sort(key=lambda r: r.klok, reverse=True); lijst.sort(key=lambda r: -rang[id(r)])
        dagen = [{"dag": None, "kop": k, "items": [item(r) for r in lijst if (rang[id(r)] > 0) == j]} for k, j in (("In de tekst op de foto", True), ("In de bestandsnaam", False))]
        dagen = [d for d in dagen if d["items"]]
    if not dagen:
        lijst = sorted((r for r in lijst if r.klok), key=lambda r: (r.klok, r.naam.lower()), reverse=volgorde != "oud") + \
            sorted((r for r in lijst if not r.klok), key=lambda r: r.naam.lower())
        for r in lijst:
            if not dagen or dagen[-1]["dag"] != r.dag:
                dagen.append({"dag": r.dag, "items": []})
            dagen[-1]["items"].append(item(r))
    return {"q": tekst, "termen": [{k: v for k, v in t.items() if k not in ("test", "treft")} for t in termen], "rest": rest, "dagen": dagen,
            "aantal": len(lijst), "ruim": len(extra_rij), "bezig": _bezig(st), "beeld": beeld.stand(cfg), "ziet": ziet,
            "best": bool(past or teksten), "ms": round((time.perf_counter() - t0) * 1000)}


def _bezig(st):
    b = st["bezig"] or st.get("onaf")
    return {"klaar": b[0], "totaal": b[1]} if b and b[0] < b[1] else None


def begin(cfg, trips):
    """Voor het lege zoekveld: wat er in de bibliotheek zit, om op te klikken."""
    st = rijen(cfg, trips)
    r = st["rijen"]
    beeld.voorladen(cfg)

    def top(waarden, n):
        return [[k, a] for k, a in Counter(x for x in waarden if x).most_common(n)]
    return {"totaal": len(r), "zonder_locatie": sum(1 for x in r if x.gps is None and not x.eigen), "bezig": _bezig(st), "beeld": beeld.stand(cfg), "ziet": beeld.actief(cfg),
            "landen": top((plaatsen.land_naam(x.cc) if x.cc else None for x in r), 12),
            "plaatsen": top((x.hoofd for x in r), 16),
            "jaren": sorted(top((x.dag[:4] if x.dag else None for x in r), 40), reverse=True)[:12],
            "soorten": [["video's", sum(1 for x in r if x.video)]] + top((a for x in r for a in x.app), 8),
            "toestellen": top((x.toestel for x in r), 8)}
