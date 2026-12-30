"""Bouwt een mini-bibliotheek + import met alle lastige gevallen, en een lijst met verwachte uitkomsten."""
import atexit, os, random, shutil, tempfile
from PIL import Image, ImageDraw, ImageFilter
import pillow_heif; pillow_heif.register_heif_opener()

R = BIB = IMP = Q = None


def plaatje(seed, donker=False, w=800, h=600):
    rnd = random.Random(seed)
    base = (rnd.randint(0, 25),) * 3 if donker else tuple(rnd.randint(60, 200) for _ in range(3))
    im = Image.new("RGB", (w, h), base); dr = ImageDraw.Draw(im)
    for _ in range(25):
        x, y = rnd.randint(0, w), rnd.randint(0, h); s = rnd.randint(30, 250)
        c = tuple(rnd.randint(0, 35) for _ in range(3)) if donker else tuple(rnd.randint(0, 255) for _ in range(3))
        (dr.ellipse if rnd.random() < .5 else dr.rectangle)([x, y, x + s, y + s * rnd.uniform(.5, 1.5)], fill=c)
    return im.filter(ImageFilter.GaussianBlur(2))


def exif(p, *tags):
    """ExifTool op een testbestand, via dezelfde veilige route als de app (schrijven naar .part,
    vervangen met herhalen). Op Windows houdt de virusscanner een net gemaakt bestand soms even vast."""
    from kern.media import schrijf_tags
    ok, melding = schrijf_tags("exiftool", p, list(tags))
    if not ok:
        raise RuntimeError(f"ExifTool faalde op {os.path.basename(p)}: {melding}")


SJABLOON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sjabloon.mp4")


def video(p, utc=None, gps=None):
    """Testvideo zonder ffmpeg: kopie van een klein sjabloon; datum (UTC) en GPS via ExifTool.
    De titel maakt elke kopie uniek, zodat ze niet als dubbel gezien worden."""
    shutil.copyfile(SJABLOON, p)
    tags = [f"-ItemList:Title={os.path.basename(p)}"]
    if utc:
        tags.append("-QuickTime:CreateDate=" + utc.replace("-", ":", 2).replace("T", " ").rstrip("Z"))
    if gps:
        tags.append(f"-Keys:GPSCoordinates#={gps[0]} {gps[1]} 0")
    exif(p, *tags)



TRIPS = [
    {"van": "2026-09-24", "tot": "2026-10-01", "map": "2026/2026-09 Maleisië (Kuching)", "locatie": {"lat": 1.55, "lon": 110.3333, "plaats": "Kuching", "land": "Malaysia"}, "tz": "Asia/Kuching"},
    {"van": "2026-08-05", "tot": "2027-02-20", "map": "2026/2026-08 Singapore verblijf", "locatie": None, "tz": "Asia/Singapore"},
    {"van": "2022-07-10", "tot": "2022-07-20", "map": "2022/2022-07 Oostenrijk", "locatie": {"lat": 48.2082, "lon": 16.3738, "plaats": "Wenen", "land": "Austria"}, "tz": "Europe/Vienna"},
]


_KLAAR = {}                                               # één keer bouwen, daarna kopiëren (30 dec: scheelt ruim 10 s per test)


def maak(root):
    """Mini-bibliotheek + import onder root. Geeft wat ermee hoort te gebeuren: bestandsnaam -> (actie, map of reden)."""
    global R, BIB, IMP, Q
    if not _KLAAR:
        bron = tempfile.mkdtemp(prefix="ltc-testdata-"); atexit.register(shutil.rmtree, bron, ignore_errors=True)
        _KLAAR["verwacht"] = _bouw(bron); _KLAAR["bron"] = bron
    R = root
    BIB, IMP, Q = f"{R}/Fotobibliotheek", f"{R}/_Import telefoon", f"{R}/_QUARANTAINE"
    shutil.copytree(_KLAAR["bron"], R, dirs_exist_ok=True)               # copy2: wijzigingstijden blijven gelijk
    return dict(_KLAAR["verwacht"])


def _bouw(root):
    global R, BIB, IMP, Q
    R = root
    BIB, IMP, Q = f"{R}/Fotobibliotheek", f"{R}/_Import telefoon", f"{R}/_QUARANTAINE"
    for d in (BIB, IMP, Q):
        os.makedirs(d, exist_ok=True)
    V = {}  # verwacht: bestandsnaam -> (actie, map-relatief of reden-deel)
    kuching = f"{BIB}/2026/2026-09 Maleisië (Kuching)"; os.makedirs(kuching)
    os.makedirs(f"{BIB}/2026/2026-08 Singapore verblijf/2026-10-15 Centrum")  # bestaande dagmap
    A = f"{kuching}/IMG_20260926_101500.jpg"; plaatje(1).save(A, quality=92)
    exif(A, "-DateTimeOriginal=2026:09:26 10:15:00")
    D1 = f"{kuching}/IMG_20260927_210000.jpg"; plaatje(2, donker=True).save(D1, quality=92)
    exif(D1, "-DateTimeOriginal=2026:09:27 21:00:00")
    B = f"{BIB}/2025/IMG_20250301_120000.jpg"; os.makedirs(os.path.dirname(B)); plaatje(3).save(B, quality=92)

    # 1 camerafoto met EXIF in Kuching-trip
    p = f"{IMP}/IMG_20260928_143000.jpg"; plaatje(10).save(p, quality=92); exif(p, "-DateTimeOriginal=2026:09:28 14:30:00")
    V["IMG_20260928_143000.jpg"] = ("sorteer", "2026/2026-09 Maleisië (Kuching)")
    # 2 video met lokale tijd in naam, UTC is de dag ervoor (de Kuching-bug)
    video(f"{IMP}/VID_20260927_052542.mp4", utc="2026-09-26T21:25:42Z")
    V["VID_20260927_052542.mp4"] = ("sorteer", "2026/2026-09 Maleisië (Kuching)", "2026-09-27")
    # 3 video zonder datum in naam, wel UTC + GPS -> tijdzone uit GPS
    video(f"{IMP}/clip zonder naamdatum.mp4", utc="2026-09-26T21:25:42Z", gps=(1.55, 110.3333))
    V["clip zonder naamdatum.mp4"] = ("sorteer", "2026/2026-09 Maleisië (Kuching)", "2026-09-27")
    # 3b video zonder GPS en zonder naamdatum, UTC 2026-10-14 20:00 -> Singapore-tijdzone via trip = 15 okt 04:00
    video(f"{IMP}/opname.mp4", utc="2026-10-14T20:00:00Z")
    V["opname.mp4"] = ("sorteer", "2026/2026-08 Singapore verblijf", "2026-10-15")
    # 4 WhatsApp-foto zonder EXIF in trip
    plaatje(11).save(f"{IMP}/IMG-20260929-WA0077.jpg", quality=70)
    V["IMG-20260929-WA0077.jpg"] = ("sorteer", "2026/2026-09 Maleisië (Kuching)")          # 16 dec: plat in de tripmap
    # 5 WhatsApp-kopie (verkleind+recompressed) van bibliotheekfoto A
    plaatje(1).resize((400, 300)).save(f"{IMP}/IMG-20260929-WA0078.jpg", quality=45)
    V["IMG-20260929-WA0078.jpg"] = ("quarantaine", "bijna-dubbel")
    # 6 exacte kopie met andere naam
    shutil.copy2(B, f"{IMP}/kopie van oud.jpg"); V["kopie van oud.jpg"] = ("quarantaine", "exact dubbel in bibliotheek")
    # 7 donkere foto die op D1 lijkt maar anders is
    plaatje(2, donker=True).transpose(Image.FLIP_LEFT_RIGHT).crop((0, 0, 790, 600)).save(f"{IMP}/IMG_20260927_210500.jpg", quality=90)
    plaatje(4, donker=True).save(f"{IMP}/IMG_20260927_211000.jpg", quality=90)
    V["IMG_20260927_211000.jpg"] = ("twijfel|sorteer", "donker: nooit automatisch dubbel")
    V["IMG_20260927_210500.jpg"] = ("twijfel|sorteer", "donker: nooit automatisch dubbel")
    # 8 licht bijgesneden versie van A (serie/crop) -> twijfel
    plaatje(1).crop((40, 30, 760, 570)).resize((800, 600)).save(f"{IMP}/IMG_20260926_101501.jpg", quality=90)
    V["IMG_20260926_101501.jpg"] = ("sorteer|twijfel", "lijkt op")  # bijsnijden: dHash-grens (Test 2)
    # 9 screenshot van een app
    plaatje(12).save(f"{IMP}/Screenshot_2026-11-03-15-10-35-119_com.line.png")
    V["Screenshot_2026-11-03-15-10-35-119_com.line.png"] = ("sorteer", "Screenshots & app-afbeeldingen/LINE")
    # 10 naam begint met streepje, EXIF in Oostenrijk-trip
    p = f"{IMP}/-streepje.jpg"; plaatje(13).save(p, quality=90); exif(p, "-DateTimeOriginal=2022:07:15 12:00:00")
    V["-streepje.jpg"] = ("sorteer", "2022/2022-07 Oostenrijk")
    # 11 spatie aan het eind van de naam, buiten trips
    p = f"{IMP}/met spatie .jpg"; plaatje(14).save(p, quality=90); exif(p, "-DateTimeOriginal=2025:03:02 09:00:00")
    V["met spatie .jpg"] = ("sorteer", "2025")
    # 12 HEIC in Singapore verblijf
    p = f"{IMP}/IMG_2311.heic"; plaatje(15).save(p, format="HEIF"); exif(p, "-DateTimeOriginal=2026:11:20 16:00:00")
    V["IMG_2311.heic"] = ("sorteer", "2026/2026-08 Singapore verblijf")
    # 13 25 foto's op één dag zonder bestaande dagmap -> nieuwe dagmap
    for i in range(25):
        p = f"{IMP}/IMG_20261102_1200{i:02d}.jpg"; plaatje(100 + i).save(p, quality=85)
        exif(p, f"-DateTimeOriginal=2026:11:02 12:00:{i:02d}")
        V[os.path.basename(p)] = ("sorteer", "2026/2026-08 Singapore verblijf")
    # 14 geen enkele datum
    p = f"{IMP}/onbekend.jpg"; plaatje(16).save(p, quality=90)
    V["onbekend.jpg"] = ("twijfel", "geen datum")
    # 15 twee identieke bestanden in de import
    p = f"{IMP}/IMG_20250610_080000.jpg"; plaatje(17).save(p, quality=90); exif(p, "-DateTimeOriginal=2025:06:10 08:00:00")
    shutil.copy2(p, f"{IMP}/IMG_20250610_080000 (1).jpg")
    V["IMG_20250610_080000.jpg"] = ("sorteer|quarantaine", "2025")
    V["IMG_20250610_080000 (1).jpg"] = ("sorteer|quarantaine", "exact dubbel in import")
    # 16 Snapchat-bestand dat al datum+GPS kreeg (uit Test 5)
    p = f"{IMP}/Snapchat-123456.jpg"; plaatje(18).save(p, quality=90)
    exif(p, "-DateTimeOriginal=2026:09:28 05:25:42", "-GPSLatitude=1.55", "-GPSLatitudeRef=N", "-GPSLongitude=110.3333", "-GPSLongitudeRef=E")
    V["Snapchat-123456.jpg"] = ("sorteer", "2026/2026-09 Maleisië (Kuching)")
    # 17 Arabische/Chinese bestandsnaam
    p = f"{IMP}/صورة 照片.jpg"; plaatje(19).save(p, quality=90); exif(p, "-DateTimeOriginal=2026:10:20 10:00:00")
    V["صورة 照片.jpg"] = ("sorteer", "2026/2026-08 Singapore verblijf")
    # 18 naamconflict: bestand met zelfde naam bestaat al in doelmap (ander beeld)
    p = f"{IMP}/IMG_20250301_120000.jpg"; plaatje(20).save(p, quality=90); exif(p, "-DateTimeOriginal=2025:03:01 12:00:00")
    V["IMG_20250301_120000.jpg"] = ("sorteer", "2025", "naamconflict")

    # 19 twee VERSCHILLENDE bijna-zwarte nachtfoto's (de klassieke valse treffer)
    def nacht(seed):
        im = Image.new("RGB", (800, 600), (3, 3, 4)); dr = ImageDraw.Draw(im); rnd = random.Random(seed)
        for _ in range(6):
            x, y = rnd.randint(0, 780), rnd.randint(0, 580); dr.ellipse([x, y, x + 6, y + 6], fill=(40, 35, 20))
        return im
    p = f"{kuching}/IMG_20260930_230000.jpg"; nacht(50).save(p, quality=90); exif(p, "-DateTimeOriginal=2026:09:30 23:00:00")
    p = f"{IMP}/IMG_20260930_231500.jpg"; nacht(51).save(p, quality=90); exif(p, "-DateTimeOriginal=2026:09:30 23:15:00")
    V["IMG_20260930_231500.jpg"] = ("twijfel", "donker")
    # 20 echte patronen van de telefoon
    import time, calendar
    p = f"{IMP}/Snapchat-700000001.mp4"; video(p)
    t = calendar.timegm((2026, 9, 28, 1, 0, 0)); os.utime(p, (t, t))   # 09:00 lokaal Kuching
    V["Snapchat-700000001.mp4"] = ("sorteer", "2026/2026-09 Maleisië (Kuching)", "2026-09-28")
    video(f"{IMP}/YouCut_20251109_141311052.mp4"); V["YouCut_20251109_141311052.mp4"] = ("sorteer", "2025", "2025-11-09")
    video(f"{IMP}/Kopie van DJI_0413 (1).MP4", utc="2025-08-01T06:00:00Z"); V["Kopie van DJI_0413 (1).MP4"] = ("twijfel", "drone")
    return V

def cfg_voor(root):
    return {"bibliotheek": f"{root}/Fotobibliotheek", "import": f"{root}/_Import telefoon", "quarantaine": f"{root}/_QUARANTAINE",
            "twijfel": f"{root}/_Twijfel", "werkmap": f"{root}/data", "exiftool": "exiftool"}
