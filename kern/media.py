"""Gedeelde hulp voor foto's en video's: metadata lezen, datum bepalen, GPS, vingerafdrukken.
Getest in Test 1-6 (december 2026)."""
import contextlib, hashlib, json, os, random, re, subprocess, sys, threading, time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from PIL import Image
try:
    import pillow_heif
    pillow_heif.register_heif_opener()
except ImportError:
    pass
from kern.trips import trip_voor, THUIS_TZ

FOTO = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp"}
VIDEO = {".mp4", ".mov", ".3gp", ".mkv"}
DONKER = 40
_TF = None
_FLAGS = {"creationflags": 0x08000000} if sys.platform == "win32" else {}


def tf():
    global _TF
    if _TF is None:
        from timezonefinder import TimezoneFinder
        _TF = TimezoneFinder()
    return _TF


def is_media(pad):
    return os.path.splitext(pad)[1].lower() in FOTO | VIDEO


_LOKAAL = threading.local()


@contextlib.contextmanager
def sessie(exiftool):
    """Binnen dit blok gebruikt deze thread één blijvend ExifTool-proces (-stay_open) i.p.v. één per aanroep.
    Per thread: andere threads van de app (miniaturen, Nakijken) delen de pijp nooit."""
    from kern.exifsessie import Sessie
    if getattr(_LOKAAL, "sessie", None) is not None:   # al binnen een sessie: die hergebruiken
        yield _LOKAAL.sessie
        return
    _LOKAAL.sessie = s = Sessie(exiftool)
    try:
        yield s
    finally:
        _LOKAAL.sessie = None
        s.sluit()


def _exiftool(exiftool, args, paden, timeout, voor=()):
    """Roept ExifTool aan met de bestandsnamen in een UTF-8-argumentbestand (-@).
    Op Windows verminkt de opdrachtregel niet-Latijnse namen; via -@ + -charset filename=utf8 niet.
    `voor`: opties met een bestandsnaam erin (zoals -o <pad>), ook via het argumentbestand.
    Binnen media.sessie(): via het blijvende proces (argumenten gaan dan als UTF-8 via stdin)."""
    s = getattr(_LOKAAL, "sessie", None)
    if s is not None and s.exiftool == exiftool and not getattr(s, "kapot", False):
        try:
            return s.voer_uit(["-charset", "filename=utf8", *args, *voor, *paden], timeout)
        except (BrokenPipeError, OSError):              # -stay_open werkt hier niet: vanaf nu de oude manier
            s.kapot = True
    import tempfile
    fd, argpad = tempfile.mkstemp(suffix=".args")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join([*voor, *paden]) + "\n")
        return subprocess.run([exiftool, "-charset", "filename=utf8"] + args + ["-@", argpad],
                              capture_output=True, timeout=timeout, **_FLAGS)
    finally:
        try:
            os.unlink(argpad)   # eigen tijdelijk argumentbestand, geen foto
        except OSError:
            pass


def exif(exiftool, paden):
    """Leest metadata van veel bestanden in één keer. Let op: GEEN -api QuickTimeUTC
    (die rekent om naar de tijdzone van de computer; Test 6). Ruwe video-tijd = UTC."""
    res = {}
    for i in range(0, len(paden), 200):
        deel = paden[i:i + 200]
        try:
            out = _exiftool(exiftool, ["-j", "-n", "-DateTimeOriginal", "-CreateDate", "-GPSLatitude",
                                       "-GPSLongitude", "-GPSCoordinates", "-GPSHPositioningError",
                                       "-Keys:CreationDate"], deel, 300).stdout
            for r in json.loads(out.decode("utf-8", "replace") or "[]"):
                res[os.path.normcase(os.path.normpath(r["SourceFile"]))] = r
        except (ValueError, subprocess.TimeoutExpired):
            pass
    return res


def meta_van(metas, pad):
    return metas.get(os.path.normcase(os.path.normpath(pad)), {})


NAAM = [
    (re.compile(r"(?:IMG|VID|PXL|MVIMG)_(\d{8})_(\d{6})"), "%Y%m%d%H%M%S", "naam"),
    (re.compile(r"Screenshot_(\d{4}-\d{2}-\d{2})-(\d{2}-\d{2}-\d{2})"), "%Y-%m-%d%H-%M-%S", "naam"),
    (re.compile(r"(?:IMG|VID)-(\d{8})-WA\d+"), "%Y%m%d", "whatsapp-ontvangstdatum"),
    (re.compile(r"YouCut_(\d{8})_(\d{6})"), "%Y%m%d%H%M%S", "bewerkdatum (YouCut)"),
]
ZONDER_TIJD = {"whatsapp-ontvangstdatum"}                      # alleen de dag is bekend, geen tijdstip
BETROUWBAAR = {"exif", "naam", "video-utc+gps-tz", "video-utc+trip-tz", "video-lokaal"}
UITLEG = {"exif": "camera-datum", "naam": "datum in de bestandsnaam", "video-lokaal": "opnamedatum van de video",
          "video-utc+gps-tz": "opnamedatum van de video (tijdzone van de GPS-plek)",
          "video-utc+trip-tz": "opnamedatum van de video (tijdzone van de trip)",
          "whatsapp-ontvangstdatum": "WhatsApp-ontvangstdatum", "geen": "geen datum gevonden"}


def uitleg(bron):
    """Datumbron in gewone taal voor op het scherm (de code zelf blijft voor de logica)."""
    return UITLEG.get(bron, bron)


def rel(pad, basis):
    """Pad ten opzichte van basis, altijd met / (op Windows anders door elkaar met \\)."""
    return os.path.relpath(pad, basis).replace("\\", "/")


def naamdatum(naam):
    for rx, fmt, bron in NAAM:
        r = rx.search(naam)
        if r:
            try:
                return datetime.strptime("".join(r.groups()), fmt), bron
            except ValueError:
                return None
    return None


def gps(m):
    la, lo = m.get("GPSLatitude"), m.get("GPSLongitude")
    if la is None and m.get("GPSCoordinates"):
        try:
            la, lo = [float(x) for x in str(m["GPSCoordinates"]).replace(",", " ").split()[:2]]
        except ValueError:
            pass
    try:
        la, lo = float(la), float(lo)
        return (la, lo) if (la, lo) != (0.0, 0.0) else (None, None)
    except (TypeError, ValueError):
        return None, None


def _exifdatum(v):
    v = str(v or "")
    if re.match(r"\d{4}:\d{2}:\d{2} \d{2}:\d{2}:\d{2}", v) and not v.startswith(("0000", "1970", "1904")):
        return datetime.strptime(v[:19], "%Y:%m:%d %H:%M:%S")
    return None


def _lokaal(utc, lat, lon, trips):
    """UTC naar lokale tijd: tijdzone uit GPS, anders uit de trip op die dag, anders Nederland."""
    if lat is not None:
        tz = tf().timezone_at(lat=lat, lng=lon) or THUIS_TZ
    else:
        tz = (trip_voor(trips, utc.strftime("%Y-%m-%d")) or {}).get("tz") or THUIS_TZ
    return utc.astimezone(ZoneInfo(tz)).replace(tzinfo=None)


def datum(pad, m, trips, mtime=None):
    """(datetime lokaal of None, bron). Volgorde getest in Test 6."""
    naam = os.path.basename(pad)
    ext = os.path.splitext(pad)[1].lower()
    if re.search(r"DJI_", naam, re.I) and ext in VIDEO:     # drone-foto's: EXIF = lokale cameratijd (17 dec)
        r = re.match(r"(\d{4}:\d{2}:\d{2} \d{2}:\d{2}:\d{2})[+-]\d{2}:\d{2}", str(m.get("CreationDate") or ""))
        if r:                                         # 17 dec: lokale tijd + offset, gezet via Gegevens aanpassen
            return datetime.strptime(r.group(1), "%Y:%m:%d %H:%M:%S"), "video-lokaal"
        return None, "drone-video: de tijd kan uren verschoven zijn (wereldtijd); kies zelf de trip"
    nd = naamdatum(naam)
    lat, lon = gps(m)
    if ext in FOTO:
        d = _exifdatum(m.get("DateTimeOriginal")) or _exifdatum(m.get("CreateDate"))
        if d:
            return d, "exif"
        if nd:
            return nd
    else:
        if nd and nd[1] == "naam":
            return nd
        v = str(m.get("CreateDate") or "")
        r = re.match(r"(\d{4}:\d{2}:\d{2} \d{2}:\d{2}:\d{2})([+-]\d{2}:\d{2}|Z)?", v)
        if r and not v.startswith(("0000", "1904", "1970")):
            t = datetime.strptime(r.group(1), "%Y:%m:%d %H:%M:%S")
            if r.group(2) and r.group(2) not in ("Z", "+00:00"):
                return t, "video-lokaal"
            return _lokaal(t.replace(tzinfo=timezone.utc), lat, lon, trips), "video-utc+gps-tz" if lat is not None else "video-utc+trip-tz"
        if nd:
            return nd
    if naam.startswith("Snapchat-"):
        mt = mtime if mtime is not None else os.path.getmtime(pad)        # 19 dec: mtime al bekend uit scandir
        return _lokaal(datetime.fromtimestamp(mt, timezone.utc), lat, lon, trips), "bestandsdatum (Snapchat)"
    return None, "geen"


def sha(pad):
    h = hashlib.sha256()
    with open(pad, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def dhash(pad):
    """(64-bit dHash, helderheid) of (None, None). Volledig inlezen: snelle JPEG-modus verschuift tot 2 punten."""
    try:
        with Image.open(pad) as im0:
            im = im0.convert("L")
    except Exception:
        return None, None
    plat = lambda x: getattr(x, 'get_flattened_data', x.getdata)()
    helder = sum(plat(im.resize((16, 16)))) / 256
    px = list(plat(im.resize((9, 8), Image.LANCZOS)))
    v = 0
    for y in range(8):
        for x in range(8):
            v = (v << 1) | (px[y * 9 + x] > px[y * 9 + x + 1])
    return v, helder


def afst(a, b):
    return bin(a ^ b).count("1")


def app_map(naam):
    if naam.startswith("Screenshot_"):
        r = re.search(r"_com\.([a-z0-9]+)", naam)
        return "Screenshots" if not r else {"whatsapp": "WhatsApp", "line": "LINE", "facebook": "Messenger"}.get(r.group(1), "Screenshots")
    return None


def is_whatsapp(naam):
    return bool(re.search(r"-WA\d+", naam, re.I))


def alle_media(root, overslaan=()):
    for d, dirs, fs in os.walk(root):
        dirs[:] = [x for x in dirs if not x.startswith(".") and os.path.join(d, x) not in overslaan]
        for f in fs:
            if is_media(f):
                yield os.path.join(d, f)


def vervang(bron, doel, pogingen=8):
    """os.replace, maar herhaald: op Windows houdt de virusscanner een net geschreven bestand soms
    een paar seconden vast ('Toegang geweigerd'). Geeft True bij succes."""
    for i in range(pogingen):
        try:
            os.replace(bron, doel)
            return True
        except PermissionError:
            time.sleep(0.25 * (i + 1))
    return False


VOOR_SCHRIJVEN = []      # haakjes(pad) -> functie of None; die functie draait na geslaagd schrijven (bewerkmodus: recept volgt)
NA_SCHRIJVEN = []        # haakjes(pad): na elke geslaagde schrijfactie (metacache vergeet dan dat bestand)


def eigen_lengte():
    """Tags die alleen de lengte veranderen: wanneer de gegevens zijn aangepast, en door welk programma met een willekeurig aantal puntjes."""
    return [f"-XMP-xmp:MetadataDate={datetime.now().astimezone().isoformat(timespec='seconds')}", "-XMP-x:XMPToolkit=LTC-app" + "." * random.randint(1, 200)]


def _andere_grootte(exiftool, part, timeout):
    """31 dec: 'Porto' -> 'Wenen' laat een bestand precies even groot, en Naar telefoon vergelijkt op naam en grootte: de telefoon hield
    dan de oude plek. Daarom een paar tekens extra in de XMP-kop (welk programma schreef dit). Lukt het niet, dan blijft `part` zoals hij was."""
    extra, st = part + ".gr", os.stat(part)
    for _ in range(3):
        if os.path.exists(extra):
            os.remove(extra)
        _exiftool(exiftool, ["-q", "-m", *eigen_lengte()], [part], timeout, voor=["-o", extra])
        if os.path.exists(extra) and os.path.getsize(extra) not in (0, st.st_size):
            os.replace(extra, part)
            return
    if os.path.exists(extra):
        os.remove(extra)


def schrijf_tags(exiftool, pad, tags, timeout=120):
    """Schrijft tags zonder ExifTool zelf het origineel te laten vervangen: eerst naar <naam>.exif.part
    (-o), dan vervangen met herhalen. Een restje '<naam>_exiftool_tmp' van een eerdere poging hindert
    zo niet. Bestandsdatum blijft. Geeft (ok, melding)."""
    daarna = []
    for h in VOOR_SCHRIJVEN:
        try:
            daarna.append(h(pad))
        except Exception:
            pass
    part = pad + ".exif.part"
    n = 1
    while os.path.exists(part):                       # restje van eerder: niet wissen, andere naam
        n += 1
        part = f"{pad}.exif{n}.part"
    st = os.stat(pad)
    r = _exiftool(exiftool, ["-q", "-m", *tags], [pad], timeout, voor=["-o", part])
    if not os.path.exists(part):                      # niets geschreven: -if sloeg over (2) of fout
        if r.returncode in (0, 2):
            return True, "overgeslagen"
        return False, (r.stderr or r.stdout).decode("utf-8", "replace").strip()
    if os.path.getsize(part) == st.st_size:
        _andere_grootte(exiftool, part, timeout)
    os.utime(part, (st.st_atime, st.st_mtime))       # bestandsdatum van het origineel houden
    if not vervang(part, pad):
        return False, f"{os.path.basename(pad)} is in gebruik door een ander programma (virusscanner?); " \
                      f"nieuwe versie staat klaar als {os.path.basename(part)}"
    for f in filter(None, daarna):
        try:
            f()
        except Exception as e:
            print(f"Recept bijwerken mislukt: {pad}: {e}")
    for h in NA_SCHRIJVEN:
        try:
            h(pad)
        except Exception:
            pass
    return True, ""


def schrijf_metadata(exiftool, pad, datum=None, locatie=None, alleen_als_leeg=True):
    """Zet datum (lokale tijd) en/of geschatte locatie. Bestandsdatum blijft. Geeft True bij succes."""
    ext = os.path.splitext(pad)[1].lower()
    a = []
    if datum:
        s = datum.strftime("%Y:%m:%d %H:%M:%S")
        a += ([f"-QuickTime:CreateDate={s}", f"-Keys:CreationDate={s}"] if ext in VIDEO
              else [f"-DateTimeOriginal={s}", f"-CreateDate={s}"])
    if locatie:
        la, lo = locatie["lat"], locatie["lon"]
        if alleen_als_leeg:
            a += ["-if", "not $GPSLatitude and not $GPSCoordinates"]
        if ext in VIDEO:
            a += [f"-Keys:GPSCoordinates#={la} {lo} 0", f"-UserData:GPSCoordinates#={la} {lo} 0"]
        else:
            a += [f"-GPSLatitude={abs(la)}", f"-GPSLatitudeRef={'N' if la >= 0 else 'S'}",
                  f"-GPSLongitude={abs(lo)}", f"-GPSLongitudeRef={'E' if lo >= 0 else 'W'}",
                  f"-XMP:City={locatie.get('plaats', '')}", f"-XMP:Country={locatie.get('land', '')}",
                  "-GPSHPositioningError=10000"]
    return schrijf_tags(exiftool, pad, a)[0]
