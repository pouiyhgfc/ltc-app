"""Metadata-cache: ExifTool-uitkomsten per bestand onthouden (werkmap/metacache.sqlite).
Alleen een versnelling: elke fout in de cache valt terug op gewoon media.exif, nooit een fout voor de gebruiker.
Treffer = grootte en mtime gelijk. Alleen voor lezen in Bibliotheek; acties gebruiken de cache niet."""
import json, os, sqlite3
from kern import media

NAAM = "metacache.sqlite"
STUK = 500
PAUZE_MIN = 1.0                                        # opwarmen: pauze tussen stukken
_DBS = set()        # db-bestanden die dit proces gebruikte (om na een schrijfactie te kunnen vergeten)


def _pad_db(cfg):
    return os.path.join(cfg["werkmap"], NAAM)


def _verbind(cfg):
    os.makedirs(cfg["werkmap"], exist_ok=True)
    _DBS.add(_pad_db(cfg))
    c = sqlite3.connect(_pad_db(cfg), timeout=30)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("CREATE TABLE IF NOT EXISTS meta(pad TEXT PRIMARY KEY, g INTEGER, m REAL, j TEXT)")
    return c


def _sleutel(p):
    return os.path.normcase(os.path.normpath(p))


def _vergeet(pad):
    """Na een geslaagde schrijfactie (bv. Gegevens aanpassen) houdt de app de mtime van het bestand, en de
    grootte kan gelijk blijven: dan zou de cache de oude datum tonen. Daarom het bestand uit de cache halen."""
    for db in list(_DBS):
        try:
            c = sqlite3.connect(db, timeout=30)
            try:
                with c:
                    c.execute("DELETE FROM meta WHERE pad=?", (_sleutel(pad),))
            finally:
                c.close()
        except sqlite3.Error:
            pass


media.NA_SCHRIJVEN.append(_vergeet)


def _gooi_weg(cfg):
    """Kapotte db opzij zetten (nooit wissen); de volgende aanroep bouwt opnieuw op."""
    p = _pad_db(cfg)
    for ext in ("", "-wal", "-shm"):
        try:
            os.replace(p + ext, p + ".kapot" + ext)
        except OSError:
            pass


def _lees_db(cfg, paden, bekende_stats=None):
    """-> (treffers {sleutel: record}, missers [(pad, g, m)]) ; sqlite-fouten gaan naar de aanroeper.
    19 dec: bekende_stats {pad: (grootte, mtime)} (uit os.scandir) scheelt een losse stat per bestand."""
    stats = []
    for p in paden:
        if bekende_stats and p in bekende_stats:
            stats.append((p,) + tuple(bekende_stats[p])); continue
        try:
            st = os.stat(p)
            stats.append((p, st.st_size, st.st_mtime))
        except OSError:
            stats.append((p, None, None))
    treffers, missers = {}, []
    c = _verbind(cfg)
    try:
        bekend = {}
        for i in range(0, len(stats), STUK):
            deel = [_sleutel(p) for p, _, _ in stats[i:i + STUK]]
            q = "SELECT pad,g,m,j FROM meta WHERE pad IN (%s)" % ",".join("?" * len(deel))
            for pad, g, m, j in c.execute(q, deel):
                bekend[pad] = (g, m, j)
    finally:
        c.close()
    for p, g, m in stats:
        k = _sleutel(p)
        b = bekend.get(k)
        if b and g is not None and b[0] == g and b[1] == m:
            rec = json.loads(b[2])
            if rec:
                treffers[k] = rec
            # leeg record (oude versie van de cache): telt als treffer zonder gegevens
        else:
            missers.append((p, g, m))
    return treffers, missers


def _bewaar(cfg, gelezen, missers):
    c = _verbind(cfg)
    try:
        with c:
            c.executemany("INSERT OR REPLACE INTO meta(pad,g,m,j) VALUES(?,?,?,?)",
                          [(_sleutel(p), g, m, json.dumps(gelezen[_sleutel(p)])) for p, g, m in missers
                           if g is not None and _sleutel(p) in gelezen])   # geen antwoord (time-out/fout): niet onthouden
    finally:
        c.close()


def lees(cfg, paden, stats=None):
    """Zelfde uitkomst als media.exif(cfg["exiftool"], paden), maar bekende bestanden komen uit de cache."""
    paden = list(paden)
    if not paden:
        return {}
    treffers = None
    for poging in range(2):
        try:
            treffers, missers = _lees_db(cfg, paden, stats)
            break
        except sqlite3.DatabaseError as e:
            if isinstance(e, sqlite3.OperationalError) and "locked" in str(e).lower():
                break
            _gooi_weg(cfg)                              # kapot (malformed / not a database): opzij en opnieuw
        except Exception:
            break
    if treffers is None:                                 # cache onbruikbaar: gewoon lezen
        return media.exif(cfg["exiftool"], paden)
    res = dict(treffers)
    if missers:
        gelezen = media.exif(cfg["exiftool"], [p for p, _, _ in missers])
        res.update(gelezen)
        try:
            _bewaar(cfg, gelezen, missers)
        except Exception:
            pass                                         # opslaan mislukt: niet erg, volgende keer opnieuw
    return res


def opwarmen(cfg, stop, wacht_als=lambda: False):
    """Alle media in de bibliotheek in de cache zetten, nieuwste jaar eerst. Geeft het aantal bestanden terug."""
    import time
    bib = cfg["bibliotheek"]
    if not os.path.isdir(bib):
        return 0
    mappen = []
    for d, dirs, fs in os.walk(bib):
        dirs[:] = sorted((x for x in dirs if not x.startswith(".")), reverse=True)
        pp = [os.path.join(d, f) for f in sorted(fs) if media.is_media(f) and not f.endswith(".part")]
        if pp:
            mappen.append(pp)
    mappen.sort(key=lambda pp: os.path.relpath(pp[0], bib), reverse=True)
    n, rust = 0, 0.0
    with media.sessie(cfg["exiftool"]):
        buf = []
        for pp in mappen:
            buf += pp
            while len(buf) >= STUK or (pp is mappen[-1] and buf):
                deel, buf = buf[:STUK], buf[STUK:]
                while wacht_als():
                    if stop.is_set():
                        return n
                    time.sleep(1)
                if stop.is_set():
                    return n
                time.sleep(rust)                         # 18 dec: rustig aan; laptop koel (hooguit ~half een kern)
                t0 = time.time()
                try:
                    lees(cfg, deel)
                except Exception:
                    pass
                rust = max(PAUZE_MIN, time.time() - t0)
                n += len(deel)
    return n
