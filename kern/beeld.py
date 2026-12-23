"""Zoeken op wat er op de foto staat en op de tekst erin (23 dec, ronde 2 en 3). App-kant; het zware werk doet beeld_werker.py
in een eigen Python. Staat <werkmap>/beeld er niet, dan werkt zoeken gewoon zonder dit deel.

beeld.sqlite: per foto (of videomoment) 768 getallen, plus de gelezen tekst. De sleutel is naam + grootte + tijd, niet het pad:
verplaatsen naar een tripmap kost dus geen nieuwe nacht inlezen."""
import base64, json, os, queue, re, sqlite3, subprocess, sys, threading, time, unicodedata

NAAM = "beeld.sqlite"
ZEKER, MISSCHIEN = 0.105, 0.075                    # proef 23 dec: onzinwoorden halen hooguit ~0,10; echte treffers 0,07 tot 0,16
MAX_MISSCHIEN = 60
WOORD_RUST = 300                                   # s: zo lang blijft het tekstmodel geladen na de laatste zoekopdracht
_LOCK = threading.RLock()
_M = {}                                            # db -> geladen getallen en tekst
_W = {"proces": None, "rij": None, "t": 0.0, "map": None}
_VEC = {}
_IN = {"proces": None, "stand": None, "pauze": False, "gestuurd": None}


def map_(cfg):
    return os.path.join(cfg["werkmap"], "beeld")


def _db(cfg):
    return os.path.join(cfg["werkmap"], NAAM)


def _python(cfg):
    kan = [cfg.get("beeld_python"), os.path.join(map_(cfg), "venv", "Scripts", "python.exe"), os.path.join(map_(cfg), "venv", "bin", "python")]
    return next((p for p in kan if p and os.path.exists(p)), None)


def geinstalleerd(cfg):
    mm = os.path.join(map_(cfg), "modellen")
    return bool(_python(cfg)) and all(os.path.exists(os.path.join(mm, x)) for x in ("vision_model.onnx", "tekst_rest.onnx", "woorden.npy", "tokenizer.json"))


def sleutel(pad, g, m):
    return f"{os.path.basename(pad).lower()}|{g}|{int(m)}"


def _start(cfg, soort):
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.Popen([_python(cfg), os.path.join(os.path.dirname(os.path.abspath(__file__)), "beeld_werker.py"), soort, map_(cfg)],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", env=env,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


# ---------- wat er al ingelezen is ----------
def _gegevens(cfg):
    """{"s": sleutels, "sec": .., "v": matrix, "tekst": {sleutel: (ruw, plat)}}; leest alleen wat er bij kwam."""
    import numpy as np
    db = _db(cfg)
    with _LOCK:
        d = _M.setdefault(db, {"t": 0, "rij": 0, "trij": 0, "s": [], "sec": [], "delen": [], "v": np.zeros((0, 768), "f4"), "tekst": {}, "versie": 0})
        if time.time() - d["t"] < 5 or not os.path.exists(db):
            return d
        c = sqlite3.connect(db, timeout=30)
        try:
            nieuw = c.execute("SELECT rowid,s,sec,v FROM beeld WHERE rowid>? ORDER BY rowid", (d["rij"],)).fetchall()
            tekst = c.execute("SELECT rowid,s,t FROM tekst WHERE rowid>?", (d["trij"],)).fetchall()
        except sqlite3.DatabaseError:
            return d
        finally:
            c.close()
        if nieuw:
            d["v"] = np.concatenate([d["v"], np.frombuffer(b"".join(x[3] for x in nieuw), "f2").reshape(len(nieuw), -1).astype("f4")])
            d["s"] += [x[1] for x in nieuw]; d["sec"] += [x[2] for x in nieuw]; d["rij"] = nieuw[-1][0]
        for rid, s, t in tekst:
            d["tekst"][s] = (t, plat(t)); d["trij"] = max(d["trij"], rid)
        d["versie"] += bool(nieuw or tekst)
        d["t"] = time.time()
        return d


def actief(cfg):
    return geinstalleerd(cfg) and len(_gegevens(cfg)["s"]) > 0


# ---------- zoekwoord -> getallen ----------
def _woord_stop():
    p, _W["proces"] = _W["proces"], None
    if p:
        try:
            p.stdin.close(); p.wait(5)
        except Exception:
            p.kill()


def _bewaak():
    while _W["proces"]:
        time.sleep(5)
        with _LOCK:
            if _W["proces"] and time.time() - _W["t"] > WOORD_RUST:
                _woord_stop()


def voorladen(cfg):
    """Bij een klik in het zoekveld: model alvast laden (~3 s), zodat het eerste woord meteen gaat."""
    if geinstalleerd(cfg) and not _W["proces"]:
        threading.Thread(target=lambda: woordvector(cfg, "een foto"), daemon=True).start()


def woordvector(cfg, q):
    """768 getallen voor een zoekwoord, of None als het niet lukt (dan zoekt de app zonder beeld)."""
    import numpy as np
    q = " ".join(q.lower().split())
    if q in _VEC:
        return _VEC[q]
    with _LOCK:
        for poging in range(2):
            try:
                if not _W["proces"] or _W["proces"].poll() is not None or _W["map"] != map_(cfg):
                    _woord_stop()
                    p = _start(cfg, "--woorden")
                    rij = queue.Queue()

                    def lees(p=p, rij=rij):
                        for r in p.stdout:
                            rij.put(r)
                        rij.put(None)
                    threading.Thread(target=lees, daemon=True).start()
                    _W.update(proces=p, rij=rij, map=map_(cfg), t=time.time())
                    threading.Thread(target=_bewaak, daemon=True).start()
                    if not (rij.get(timeout=60) or "").strip():
                        raise OSError("werker start niet")
                _W["t"] = time.time()
                _W["proces"].stdin.write(json.dumps({"q": q}) + "\n"); _W["proces"].stdin.flush()
                r = _W["rij"].get(timeout=20)
                if not r:
                    raise OSError("werker gestopt")
                v = np.frombuffer(base64.b64decode(json.loads(r)["v"]), "f4")
                if len(_VEC) > 500:
                    _VEC.clear()
                _VEC[q] = v
                return v
            except (OSError, ValueError, queue.Empty) as e:
                _woord_stop()
                if poging:
                    print(f"Zoeken op beeld lukte niet: {type(e).__name__}: {e}", flush=True)
    return None


def scores(cfg, q):
    """{sleutel: (score, seconde)}: hoe goed elke foto of video bij de woorden past; van een video telt het beste moment."""
    d, v = _gegevens(cfg), woordvector(cfg, q)
    if v is None or not len(d["s"]):
        return {}
    p = d["v"] @ v
    uit = {}
    for i in (p >= MISSCHIEN).nonzero()[0]:
        s, x = d["s"][i], float(p[i])
        if x > uit.get(s, (0,))[0]:
            uit[s] = (x, d["sec"][i])
    return uit


# ---------- tekst in de foto ----------
_AR = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي", "ة": "ه", "ـ": None})
_LIJKT = str.maketrans("oOiIlL|sSbB", "00111115588")


def plat(t):
    """Vergelijkbaar maken: kleine letters, geen accenten of klinkertekens, brede en Arabische cijfers als gewone cijfers."""
    t = unicodedata.normalize("NFKC", t or "").lower().translate(_AR)
    t = "".join(c for c in unicodedata.normalize("NFD", t) if not unicodedata.combining(c))
    t = "".join(str(unicodedata.digit(c)) if c.isdigit() and not c.isascii() and unicodedata.digit(c, None) is not None else c for c in t)
    return re.sub(r"[^\S\n]+", " ", t).strip()                          # regels blijven regels: nummers plakken niet aan elkaar


def getallen(p):
    """Alle getallen in een platte tekst, ook met leesfouten (258O) en zonder scheiding: '€ 12,50' -> 12.50 en 1250."""
    uit = set()
    for w in re.findall(r"[\doil|sb][\doil|sb.,:/\-]*", p):
        if sum(c.isdigit() for c in w) * 2 < len(w) or not any(c.isdigit() for c in w):
            continue
        w = w.translate(_LIJKT).strip(".,:/-").replace(",", ".")
        uit |= {w, re.sub(r"\D", "", w)} | set(re.split(r"[:/\-]", w))
        if re.fullmatch(r"\d+\.0{1,2}", w):
            uit.add(w.split(".")[0])
    for w in re.findall(r"\d[\d \-]{5,}\d", p):                       # telefoonnummer met spaties
        uit.add(re.sub(r"\D", "", w))
    uit.discard("")
    return uit


def getal_past(q, p):
    """0 = nee, 2 = precies dit getal, 1 = als deel van een langer getal (alleen vanaf 4 cijfers)."""
    q = plat(q).replace(",", ".").strip(".")
    kaal = re.sub(r"\D", "", q)
    if kaal[:3] not in re.sub(r"\D", "", p.translate(_LIJKT)):          # snel afvallen: de meeste foto's
        return 0
    g = getallen(p)
    if q in g or ("." not in q and kaal in g):
        return 2
    return 1 if len(kaal) >= 4 and any(kaal in x for x in g) else 0


def woorden_passen(q, p):
    """Staan alle woorden in de tekst? Korte woorden als begin van een woord, langere ook middenin; Chinees, Japans en Arabisch overal."""
    los = re.sub(r"\s", "", p)
    for w in plat(q).split():
        if not w.isascii():
            if w not in p and w not in los:
                return False
        elif not (re.search(r"(?<![a-z0-9])" + re.escape(w) + ("" if len(w) >= 4 else r"(?![a-z0-9])"), p) or (len(w) >= 6 and w in los)):
            return False
    return bool(q.strip())


def stukje(ruw, q):
    """Regel uit de foto waar het in staat, om te laten zien waarom hij gevonden is."""
    delen = [w for w in plat(q).split()]
    for regel in ruw.split("\n"):
        p = plat(regel)
        if any(w in p or w in p.replace(" ", "") or (w[:1].isdigit() and getal_past(w, p)) for w in delen):
            return regel[:60]
    return ruw.split("\n")[0][:60]


def teksten(cfg):
    return _gegevens(cfg)["tekst"]


# ---------- inlezen op de achtergrond ----------
def stand(cfg):
    if not geinstalleerd(cfg):
        return None
    s = _IN["stand"]
    return {**s, "pauze": _IN["pauze"]} if s else None


def pauzeer(aan):
    _IN["pauze"] = bool(aan)


def _todo(cfg, rijen):
    from kern.beeld_werker import maak_db
    os.makedirs(cfg["werkmap"], exist_ok=True)
    c = maak_db(_db(cfg))
    try:
        af = {f: {s for s, in c.execute("SELECT s FROM af WHERE fase=?", (f,))} for f in ("beeld", "tekst")}
    finally:
        c.close()
    uit, al = {"beeld": [], "tekst": []}, set()
    for r in rijen:
        if r.sleutel in al:
            continue
        al.add(r.sleutel)
        if r.sleutel not in af["beeld"]:
            uit["beeld"].append([r.sleutel, r.pad, r.video])
        if not r.video and r.sleutel not in af["tekst"]:
            uit["tekst"].append([r.sleutel, r.pad, False])
    return uit


def lees_in(cfg, rijen, stop, wacht_als=lambda: False):
    """Eén ronde: alles wat nog niet bekeken is, nieuwste eerst. Geeft True als er iets te doen was."""
    if not geinstalleerd(cfg):
        return False
    werk = _todo(cfg, sorted(rijen, key=lambda r: r.klok, reverse=True))
    if not werk["beeld"] and not werk["tekst"]:
        _IN["stand"] = None
        return False
    from kern.kijken import _exe as ffmpeg
    t0 = time.time()
    print(f"Foto's bekijken: {len(werk['beeld'])} te bekijken, {len(werk['tekst'])} te lezen op tekst", flush=True)
    p = _IN["proces"] = _start(cfg, "--inlezen")
    p.stdin.write(json.dumps({"db": _db(cfg), "ffmpeg": ffmpeg(), **werk}) + "\n"); p.stdin.flush()
    _IN["stand"] = {"fase": "beeld" if werk["beeld"] else "tekst", "klaar": 0, "totaal": len(werk["beeld"] or werk["tekst"]), "accu": False}
    af = []

    def lees():
        for r in p.stdout:
            try:
                d = json.loads(r)
            except ValueError:
                continue
            if d.get("af"):
                af.append(1)
            _IN["stand"].update({k: d[k] for k in ("fase", "klaar", "totaal", "accu") if k in d})
    threading.Thread(target=lees, daemon=True).start()
    gestuurd = "verder"
    while p.poll() is None and not stop.is_set():
        wil = "pauze" if _IN["pauze"] or wacht_als() else "verder"       # jij gaat voor: even stil zolang je bladert
        if wil != gestuurd:
            try:
                p.stdin.write(wil + "\n"); p.stdin.flush()
            except OSError:
                break
            gestuurd = wil
        stop.wait(1)
    sluit()
    print(f"Foto's bekijken: {'klaar' if af else 'gestopt'} na {(time.time() - t0) / 60:.0f} min", flush=True)
    _IN["stand"] = None
    return bool(af)


def sluit():
    p, _IN["proces"] = _IN["proces"], None
    if p and p.poll() is None:
        try:
            p.stdin.close(); p.wait(10)
        except Exception:
            p.kill()


def sluit_alles():
    sluit()
    with _LOCK:
        _woord_stop()
