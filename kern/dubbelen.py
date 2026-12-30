"""Dubbele foto's en video's in de Fotobibliotheek zoeken (30 dec 2026). Alleen lezen; weggooien gaat via bibliotheek.weggooien.

Twee soorten groepen, met dezelfde regels als LTC Galerij op de telefoon (daar gemeten):
  precies   het hele bestand is gelijk, of bij een video beeld en geluid (alleen de gegevens of de volgorde in het bestand verschillen)
  beeld     dezelfde foto, bijvoorbeeld het origineel en de kleinere versie uit WhatsApp
Kort na elkaar gemaakte foto's zijn nooit dubbel, hoe gelijk ze ook zijn."""
import hashlib, os, re, sqlite3, struct, threading
from concurrent.futures import ThreadPoolExecutor
from kern import media, metacache
from kern.sorteren import APP_MAP

RASTER = 32
AFSTAND = 3                                          # dHash: echte paren 0-3
GRIJS = 1.5                                          # gemiddeld verschil per punt; WhatsApp-kopie hooguit 1,2, andere tekst op dezelfde foto 2,9
CONTRAST = 10.0                                      # mist of zwart: te weinig te zien om zeker te zijn
UUR = 3600
KOPIE = re.compile(r" \(\d+\)\.[^.]+$")
STAND = {"fase": "leeg", "n": 0, "totaal": 0, "fout": None}
_UIT, _SLOT = {"groepen": []}, threading.Lock()


def _db(cfg):
    os.makedirs(cfg["werkmap"], exist_ok=True)
    c = sqlite3.connect(os.path.join(cfg["werkmap"], "dubbelen.db"), timeout=30)
    c.execute("CREATE TABLE IF NOT EXISTS vinger(k TEXT PRIMARY KEY, g INTEGER, m INTEGER, b INTEGER, h INTEGER, raster BLOB, hash BLOB)")
    return c


def maak_vinger(pad):
    """(breedte, hoogte, raster van 32 x 32 grijs, dHash als 8 bytes), rechtop gezet zoals je hem ziet. None als hij niet te lezen is."""
    from PIL import Image, ImageOps
    try:
        with Image.open(pad) as im:
            b, h = im.size
            if im.getexif().get(274, 1) in (5, 6, 7, 8):
                b, h = h, b
            im.draft("L", (256, 256))                             # JPEG meteen verkleind uitpakken: vele malen sneller
            grijs = ImageOps.exif_transpose(im).convert("L")
        klein = grijs.resize((9, 8), Image.BOX).tobytes()
        v = 0
        for y in range(8):
            for x in range(8):
                v = (v << 1) | (klein[y * 9 + x] > klein[y * 9 + x + 1])
        return b, h, grijs.resize((RASTER, RASTER), Image.BOX).tobytes(), v.to_bytes(8, "big")
    except Exception:
        return None


def beeldstuk(pad):
    """Bij een mp4/mov: (begin, lengte) van het beeldgedeelte (mdat). Datum of plek invullen verandert dat niet. None als het er niet is."""
    try:
        with open(pad, "rb") as f:
            while True:
                plek, kop = f.tell(), f.read(16)
                if len(kop) < 8:
                    return None
                n, begin = struct.unpack(">I", kop[:4])[0], 8
                if n == 1 and len(kop) == 16:
                    n, begin = struct.unpack(">Q", kop[8:])[0], 16
                if n < begin:
                    return None
                if kop[4:8] == b"mdat":
                    return (plek + begin, n - begin) if n - begin >= 4096 else None
                f.seek(plek + n)
    except OSError:
        return None


def beeldsleutel(pad, stuk):
    """Hoe vaak elke bytewaarde in het beeldgedeelte voorkomt. Snapchat pakt dezelfde video soms opnieuw in met beeld en geluid in een
    andere volgorde ("... (2).mp4", 30 dec: 152 van 156 paren); lengte en telling zijn dan nog steeds precies gelijk."""
    import numpy as np
    tel, over = np.zeros(256, np.int64), stuk[1]
    with open(pad, "rb") as f:
        f.seek(stuk[0])
        while over > 0:
            b = f.read(min(over, 1 << 22))
            if not b:
                break
            tel += np.bincount(np.frombuffer(b, np.uint8), minlength=256)
            over -= len(b)
    return stuk[1], hashlib.md5(tel.tobytes()).hexdigest()


def zelfde_beeld(a, b):
    """a en b: (breedte, hoogte, raster, hash)."""
    import numpy as np
    va, vb = a[0] / a[1], b[0] / b[1]
    if abs(va - vb) > 0.015 * va:
        return False
    x, y = np.frombuffer(a[2], np.uint8).astype("f4"), np.frombuffer(b[2], np.uint8).astype("f4")
    return float(np.abs(x - y).mean()) <= GRIJS and float(x.std()) >= CONTRAST


def tijd_past(a, b):
    """Kort na elkaar is een andere foto. Bij WhatsApp zegt de tijd niets, en zonder datum weten we het niet."""
    if media.is_whatsapp(a["naam"]) or media.is_whatsapp(b["naam"]) or not a["dt"] or not b["dt"]:
        return True
    v = abs((a["dt"] - b["dt"]).total_seconds())
    return v < 1 or v >= UUR


def _op_beeld(it):
    return not it["video"] and it["v"] and not it["naam"].lower().startswith("screenshot") and it["map"].split("/")[0] != APP_MAP


def _beste(it):
    """Kleinste sleutel = blijft: de scherpste, dan met plek, dan niet uit WhatsApp, dan uit een eigen map of trip, dan zonder ' (2)' in de naam, dan de grootste."""
    diep = len(it["map"].split("/")) > 1
    return (-(it["b"] or 0) * (it["h"] or 0), not it["gps"], media.is_whatsapp(it["naam"]), not diep, bool(KOPIE.search(it["naam"])), -it["grootte"], len(it["naam"]), it["pad"])


def groepeer(items):
    """items: [{pad, naam, map, grootte, video, v, sleutel, dt, gps, b, h}] -> groepen, grootste winst eerst."""
    import numpy as np
    per = {}
    for it in items:
        per.setdefault(it["sleutel"] or it["pad"], []).append(it)
    rest = sorted((sorted(g, key=_beste) for g in per.values()), key=lambda g: _beste(g[0]))
    kan = [i for i, g in enumerate(rest) if _op_beeld(g[0])]
    telbits = np.array([bin(i).count("1") for i in range(256)], np.uint8)
    hashes = np.frombuffer(b"".join(rest[i][0]["v"][3] for i in kan), np.uint8).reshape(-1, 8) if kan else np.zeros((0, 8), np.uint8)
    gehad, erbij = set(), {}
    for x, i in enumerate(kan):
        if i in gehad:
            continue
        for y in np.nonzero(telbits[hashes[x + 1:] ^ hashes[x]].sum(1) <= AFSTAND)[0]:
            j = kan[x + 1 + int(y)]                              # steeds met de beste vergelijken: anders rijgt een reeks zich aaneen
            if j not in gehad and zelfde_beeld(rest[i][0]["v"], rest[j][0]["v"]) and tijd_past(rest[i][0], rest[j][0]):
                gehad.add(j); erbij.setdefault(i, []).append(j)
    uit = []
    for i, g in enumerate(rest):
        if i in gehad:
            continue
        delen = [g] + [rest[j] for j in erbij.get(i, [])]
        alles = [it for d in delen for it in d]
        if len(alles) < 2:
            continue
        # een kopie in een album staat daar met een reden: nooit vanzelf aanvinken
        album = any(it["map"].split("/")[0].lower() == "albums" for it in alles)
        weg = set() if album else {it["pad"] for d in delen for it in d[1:]}
        uit.append({"precies": len(delen) == 1, "items": [{k: it[k] for k in ("pad", "naam", "map", "grootte", "video", "b", "h", "gps")}
                    | {"datum": it["dt"].strftime("%Y-%m-%d %H:%M") if it["dt"] else None, "weg": it["pad"] in weg} for it in alles]})
    return sorted(uit, key=lambda g: -sum(it["grootte"] for it in g["items"][1:]))


def zoek(cfg, trips, vg=lambda n, t: None, stop=lambda: False):
    bib = cfg["bibliotheek"]
    paden = sorted(media.alle_media(bib))
    c = _db(cfg)
    try:
        ken = {r[0]: r[1:] for r in c.execute("SELECT k,g,m,b,h,raster,hash FROM vinger")}
        items, nieuw, maten = [], [], {}
        for p in paden:
            try:
                st = os.stat(p)
            except OSError:
                continue
            video = os.path.splitext(p)[1].lower() in media.VIDEO
            it = {"pad": p, "naam": os.path.basename(p), "map": media.rel(os.path.dirname(p), bib).replace("\\", "/"), "grootte": st.st_size,
                  "video": video, "v": None, "sleutel": None, "_k": metacache._sleutel(p), "_m": int(st.st_mtime)}
            items.append(it); maten.setdefault(st.st_size, []).append(it)
            if not video:
                r = ken.get(it["_k"])
                if r and r[:2] == (it["grootte"], it["_m"]):
                    it["v"] = r[2:] if r[2] else None
                else:
                    nieuw.append(it)
        vg(0, len(nieuw))
        with ThreadPoolExecutor(3) as pool:
            for i in range(0, len(nieuw), 48):
                if stop():
                    return None
                deel = nieuw[i:i + 48]
                for it, v in zip(deel, pool.map(maak_vinger, [x["pad"] for x in deel])):
                    it["v"] = v
                    c.execute("INSERT OR REPLACE INTO vinger VALUES(?,?,?,?,?,?,?)", (it["_k"], it["grootte"], it["_m"], *(v or (None,) * 4)))
                c.commit()
                vg(i + len(deel), len(nieuw))
        lang = {}
        for it in items:
            stuk = beeldstuk(it["pad"]) if it["video"] else None
            if stuk:
                lang.setdefault(stuk[1], []).append((it, stuk))
        for groep in lang.values():                              # beeld precies even lang: pas dan het hele bestand lezen
            for it, stuk in groep if len(groep) > 1 else ():
                try:
                    it["sleutel"] = ("beeld", *beeldsleutel(it["pad"], stuk))
                except OSError:
                    pass
        for groep in maten.values():                             # even groot: pas dan het hele bestand lezen
            los = [it for it in groep if not it["sleutel"]]
            if len(los) > 1:
                for it in los:
                    try:
                        it["sleutel"] = ("sha", media.sha(it["pad"]))
                    except OSError:
                        pass
    finally:
        c.close()
    metas = media.exif(cfg["exiftool"], [it["pad"] for it in items])
    for it in items:
        m = media.meta_van(metas, it["pad"])
        it["dt"], _ = media.datum(it["pad"], m, trips)
        it["gps"] = media.gps(m)[0] is not None
        it["b"], it["h"] = it["v"][:2] if it["v"] else (None, None)
    return groepeer(items)


def start(cfg, trips):
    """Op de achtergrond; één tegelijk."""
    with _SLOT:
        if STAND["fase"] == "bezig":
            return
        STAND.update(fase="bezig", n=0, totaal=0, fout=None)

    def werk():
        try:
            _UIT["groepen"] = zoek(cfg, trips, lambda n, t: STAND.update(n=n, totaal=t)) or []
            STAND.update(fase="klaar")
        except Exception as e:
            print(f"Dubbelen zoeken gestopt ({type(e).__name__}: {e})", flush=True)
            STAND.update(fase="fout", fout=str(e) or type(e).__name__)
    threading.Thread(target=werk, daemon=True, name="dubbelen").start()


def uitkomst():
    """Alleen wat er nu nog staat: na weggooien of terugzetten klopt de lijst vanzelf."""
    groepen = []
    for g in _UIT["groepen"]:
        over = [it for it in g["items"] if os.path.isfile(it["pad"])]
        if len(over) > 1:
            groepen.append({**g, "items": over})
    return {"stand": dict(STAND), "groepen": groepen}


def controleer_weg(paden):
    """Van elke groep moet er minstens één blijven staan, wat het scherm ook stuurt."""
    weg = {os.path.normcase(os.path.normpath(p)) for p in paden}
    bekend = set()
    for g in uitkomst()["groepen"]:
        k = {os.path.normcase(os.path.normpath(it["pad"])) for it in g["items"]}
        bekend |= k
        if k <= weg:
            raise ValueError("Van elke foto moet er minstens één blijven.")
    if not weg or not weg <= bekend:
        raise ValueError("Zoek eerst opnieuw: deze lijst klopt niet meer.")
