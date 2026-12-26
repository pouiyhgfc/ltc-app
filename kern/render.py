"""Bewerkmodus (22 dec): een recept (getallen) toepassen op een foto of video. Schrijft alleen naar `doel`, nooit naar de bron."""
import io, math, os, re, shutil, subprocess
import numpy as np
from PIL import Image, ImageCms, ImageOps
from . import kijken, media

JPEG = {".jpg", ".jpeg"}
FOTO = JPEG | {".png", ".webp"} | kijken.HEIF
VIDEO = {".mp4", ".mov"}
NEUTRAAL_FOTO = {"draai": 0, "hoek": 0.0, "uitsnede": None, "belichting": 0.0, "contrast": 0.0, "schaduwen": 0.0, "lichte_delen": 0.0, "verzadiging": 0.0, "warmte": 0.0}
NEUTRAAL_VIDEO = {"draai": 0, "van": None, "tot": None, "stil": False}
GRENS = {"hoek": 45.0, "belichting": 2.0, "contrast": 1.0, "schaduwen": 1.0, "lichte_delen": 1.0, "verzadiging": 1.0, "warmte": 1.0}
KWART = {1: 6, 6: 3, 3: 8, 8: 1, 2: 7, 7: 4, 4: 5, 5: 2}      # EXIF-stand na 90 graden rechtsom
# wat 'Gegevens aanpassen' kan wijzigen: moet mee als je terug gaat naar (de bytes van) het origineel
META_FOTO = ["-DateTimeOriginal", "-CreateDate", "-OffsetTime", "-OffsetTimeOriginal", "-OffsetTimeDigitized", "-GPS:all", "-XMP:City", "-XMP:Country",
             "-XMP:DateCreated"]
META_VIDEO = ["-QuickTime:CreateDate", "-QuickTime:ModifyDate", "-Keys:all", "-UserData:all", "-ItemList:all", "-XMP:all"]
Image.MAX_IMAGE_PIXELS = 400_000_000


def _getal(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError("Dit recept klopt niet")
    return float(v)


def schoon(recept, video):
    """Vult aan en begrenst; onbekende sleutels of rare waarden worden geweigerd."""
    basis = NEUTRAAL_VIDEO if video else NEUTRAAL_FOTO
    if not isinstance(recept, dict) or set(recept) - set(basis):
        raise ValueError("Dit recept klopt niet")
    r = {**basis, **recept}
    if _getal(r["draai"]) not in (0, 90, 180, 270):
        raise ValueError("Draaien kan alleen per kwartslag")
    r["draai"] = int(r["draai"])
    if video:
        for k in ("van", "tot"):
            r[k] = None if r[k] is None else max(0.0, _getal(r[k]))
        r["van"] = r["van"] or None
        if r["tot"] is not None and r["tot"] <= (r["van"] or 0):
            raise ValueError("Het einde moet na het begin liggen")
        r["stil"] = bool(r["stil"])
        return r
    for k, g in GRENS.items():
        r[k] = min(g, max(-g, _getal(r[k])))
    u = r["uitsnede"]
    if u is not None:
        if not isinstance(u, dict) or set(u) != {"x", "y", "w", "h"}:
            raise ValueError("Deze uitsnede klopt niet")
        x, y = (min(0.98, max(0.0, _getal(u[k]))) for k in "xy")
        w, h = min(1 - x, max(0.02, _getal(u["w"]))), min(1 - y, max(0.02, _getal(u["h"])))
        r["uitsnede"] = None if (x, y, w, h) == (0, 0, 1, 1) else {"x": x, "y": y, "w": w, "h": h}
    return r


def is_neutraal(r):
    return r is None or r in (NEUTRAAL_FOTO, NEUTRAAL_VIDEO)


def alleen_draaien(r):
    return {**r, "draai": 0} == NEUTRAAL_FOTO


def pas_toe(arr, r):
    """De pixelformule; static/bewerken.js moet precies hetzelfde rekenen. uint8 RGB in en uit."""
    b, c, sh, ld, s, w = (float(r.get(k, 0.0)) for k in ("belichting", "contrast", "schaduwen", "lichte_delen", "verzadiging", "warmte"))
    if not (b or c or sh or ld or s or w):
        return arr
    uit = np.empty_like(arr)
    maal = np.array([1 + 0.18 * w, 1, 1 - 0.18 * w], np.float32) * np.float32(2.0 ** b)
    lumw = np.array([0.2126, 0.7152, 0.0722], np.float32)
    for y in range(0, arr.shape[0], 512):                  # in stroken: ook 200 MP past in het geheugen
        a = arr[y:y + 512].astype(np.float32) / 255 * maal
        if sh or ld:
            x = np.clip(a @ lumw, 0.0, 1.0)
            g = np.exp2(np.float32(1.4 * sh) * (1.0 - x) ** 2 + np.float32(0.65 * ld) * (x ** 2))
            a = a * g[..., None]
        a = (a - 0.5) * np.float32(1 + c) + 0.5
        lum = (a @ lumw)[..., None]
        a = lum + (a - lum) * np.float32(1 + s)
        uit[y:y + 512] = np.rint(np.clip(a, 0, 1) * 255).astype(np.uint8)
    return uit


def kader(b, h, r):
    """Uitsnede in pixels (x, y, w, h) van het al gedraaide beeld van b x h."""
    u = r["uitsnede"]
    if u:
        x, y = round(u["x"] * b), round(u["y"] * h)
        return x, y, max(1, min(b - x, round(u["w"] * b))), max(1, min(h - y, round(u["h"] * h)))
    if not r["hoek"]:
        return 0, 0, b, h
    a = math.radians(abs(r["hoek"]))
    s = 1 / (math.cos(a) + max(b / h, h / b) * math.sin(a))
    w2, h2 = max(1, int(b * s) - 4), max(1, int(h * s) - 4)      # 2 px speling: geen donkere rand
    return (b - w2) // 2, (h - h2) // 2, w2, h2


def rechtop_srgb(im):
    """Rechtop volgens EXIF, kleuren naar sRGB, RGB of RGBA."""
    icc = im.info.get("icc_profile")
    im = ImageOps.exif_transpose(im)
    if im.mode.startswith("I;16"):
        im = Image.fromarray((np.asarray(im) >> 8).astype(np.uint8))
    alfa = im.convert("RGBA").getchannel("A") if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info else None
    if icc and im.mode != "CMYK":
        im = im.convert("RGB")
    rgb = None
    if icc:
        try:
            rgb = ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(icc)), ImageCms.createProfile("sRGB"), outputMode="RGB")
        except (ImageCms.PyCMSError, OSError):
            pass                                           # kapot of vreemd profiel: gewone omzetting
    rgb = rgb if rgb is not None else im.convert("RGB")
    if alfa is not None:
        rgb.putalpha(alfa)
    rgb.info.clear()
    return rgb


def render_foto(bron, doel, r):
    ext = os.path.splitext(doel)[1].lower()
    with Image.open(bron) as im0:
        if im0.format in ("WEBP", "PNG", "GIF") and getattr(im0, "n_frames", 1) > 1:
            raise ValueError("Bewegende plaatjes kun je niet bewerken")
        im = rechtop_srgb(im0)
    if r["draai"]:
        im = im.transpose({90: Image.Transpose.ROTATE_270, 180: Image.Transpose.ROTATE_180, 270: Image.Transpose.ROTATE_90}[r["draai"]])
    if r["hoek"]:
        im = im.rotate(-r["hoek"], Image.Resampling.BICUBIC)      # Pillow draait linksom; ons recept rechtsom
    x, y, w, h = kader(*im.size, r)
    if (x, y, w, h) != (0, 0, *im.size):
        im = im.crop((x, y, x + w, y + h))
    alfa = im.getchannel("A") if im.mode == "RGBA" else None
    uit = Image.fromarray(pas_toe(np.asarray(im.convert("RGB")), r))
    if alfa is not None and ext not in JPEG:
        uit.putalpha(alfa)
    if ext in JPEG:
        uit.save(doel, "JPEG", quality=92)
    elif ext == ".webp":
        uit.save(doel, "WEBP", quality=92)
    else:
        uit.save(doel, "PNG")


def voorbeeld(bron, doel, maat=1600):
    """Het origineel klein en in sRGB: de bron voor het live voorbeeld."""
    with Image.open(bron) as im:
        if im.format == "JPEG" and max(im.size) > 2 * maat:
            im.draft(None, (maat, maat))
        uit = rechtop_srgb(im)
    uit.thumbnail((maat, maat))
    if uit.mode == "RGBA":
        wit = Image.new("RGB", uit.size, "white")
        wit.paste(uit, mask=uit.getchannel("A"))
        uit = wit
    uit.save(doel, "JPEG", quality=92)


# ---- video ----

def _ff(args, timeout=1800):
    r = subprocess.run([kijken._exe(), "-hide_banner", "-v", "error", "-y", *args], capture_output=True, timeout=timeout,
                       stdin=subprocess.DEVNULL, creationflags=kijken._vlaggen())
    if r.returncode:
        raise RuntimeError("ffmpeg: " + r.stderr.decode("utf-8", "replace").strip()[-300:])
    return r.stdout.decode("utf-8", "replace")


def _rotatie(info):
    m = re.search(r"displaymatrix: rotation of (-?\d+(?:\.\d+)?)", info)
    return float(m.group(1)) if m else 0.0


def knippunt(pad, sec):
    """Waar een verliesvrije knip echt begint: het sleutelbeeld op of vóór `sec` (tijd zoals de speler hem toont)."""
    if sec <= 0:
        return 0.0
    info = kijken._info(pad)
    if sec >= (kijken._duur(info) or math.inf):
        raise ValueError("Het begin ligt na het einde van de video")
    m = re.search(r"Duration:.*?start: (-?\d+(?:\.\d+)?)", info)
    begin = float(m.group(1)) if m else 0.0
    uit = _ff(["-ss", f"{sec:.3f}", "-copyts", "-i", pad, "-map", "0:v:0", "-c", "copy", "-frames:v", "1", "-f", "framecrc", "-"], 60)
    tb = re.search(r"#tb 0: (\d+)/(\d+)", uit)
    regel = [l for l in uit.splitlines() if l and not l.startswith("#")]
    if not tb or not regel:
        raise ValueError("Op dat punt is geen beeld")
    return max(0.0, round(int(regel[0].split(",")[2]) * int(tb.group(1)) / int(tb.group(2)) - begin, 3))


def render_video(bron, doel, r):
    info = kijken._info(bron)
    if r["van"] is not None:
        knippunt(bron, r["van"])                              # begin na het eind van de video: nette melding
    a = []
    if r["draai"]:                                          # ffmpeg telt linksom, dus rechtsom is min
        a += ["-display_rotation", f"{(_rotatie(info) - r['draai'] + 180) % 360 - 180:g}"]
    if r["van"] is not None:
        a += ["-ss", f"{r['van']:.3f}"]
    if r["tot"] is not None:
        a += ["-to", f"{r['tot']:.3f}"]
    a += ["-i", bron, "-map", "0:v:0"] + ([] if r["stil"] else ["-map", "0:a?"]) + ["-c", "copy", "-map_metadata", "0"]
    if re.search(r"Video: hevc", info):
        a += ["-tag:v", "hvc1"]                             # anders speelt Apple/Windows hem niet
    _ff(a + ["-avoid_negative_ts", "make_zero", "-movflags", "+faststart", doel])


def beeld(bron, doel, sec):
    _ff(["-ss", f"{sec:.3f}", "-i", bron, "-map", "0:v:0", "-frames:v", "1", "-q:v", "2", doel], 120)
    if not os.path.exists(doel):
        raise ValueError("Op dat punt is geen beeld")


# ---- gegevens erin en een unieke grootte ----

def _schrijf(exiftool, pad, args):
    """ExifTool op een eigen tijdelijk bestand; namen gaan via het argumentbestand (Chinese/Arabische namen)."""
    b, e = os.path.splitext(pad)
    uit = f"{b}.x{e}"
    if os.path.exists(uit):
        os.remove(uit)                                      # eigen tijdelijk bestand in werkmap/bewerkingen/tmp
    p = media._exiftool(exiftool, ["-q", "-m"], [pad], 300, voor=[*args, "-o", uit])
    if not os.path.exists(uit):
        raise RuntimeError("Gegevens overnemen lukte niet: " + (p.stderr or p.stdout).decode("utf-8", "replace").strip()[-300:])
    if not media.vervang(uit, pad):
        raise RuntimeError("Tijdelijk bestand is in gebruik (virusscanner?)")


def maak(cfg, bron, huidig, doel, r, groottes, meta):
    """Bouwt de nieuwe versie in `doel`: beeld uit `bron` (origineel), gegevens uit `huidig`.
    `groottes`: alle eerdere groottes; Naar telefoon vergelijkt naam + grootte, dus de nieuwe moet anders zijn."""
    ext, bext = (os.path.splitext(p)[1].lower() for p in (doel, bron))
    video, args = ext in VIDEO, []
    meta_tags = ["-tagsFromFile", huidig, *(META_VIDEO if video else META_FOTO)]
    origineel = is_neutraal(r)
    if origineel:
        shutil.copyfile(bron, doel)
        args = meta_tags if meta else []
    elif video:
        render_video(bron, doel, r)
        args = meta_tags
    elif alleen_draaien(r) and ext in JPEG and bext in JPEG:            # verliesvrij: alleen de stand in EXIF
        shutil.copyfile(bron, doel)
        with Image.open(bron) as im:
            stand = im.getexif().get(274, 1)
        stand = stand if stand in KWART else 1
        for _ in range(r["draai"] // 90):
            stand = KWART[stand]
        args = (meta_tags if meta else []) + [f"-IFD0:Orientation#={stand}"]
    else:
        render_foto(bron, doel, r)
        with Image.open(doel) as im:
            b, h = im.size
        args = ["-tagsFromFile", huidig, "-all:all", "-IFD0:Orientation#=1", "-XMP-tiff:Orientation=", "-ThumbnailImage=", "-PreviewImage=",
                "-XMP-GCamera:all=", "-XMP-GContainer:all=", "-XMP-hdrgm:all=", "-ExifIFD:ColorSpace#=1",
                f"-ExifIFD:ExifImageWidth={b}", f"-ExifIFD:ExifImageHeight={h}"]
    if args:
        _schrijf(cfg["exiftool"], doel, args)
    n = 0
    while not (origineel and not meta) and os.path.getsize(doel) in groottes:
        n += 1
        if n > 200:
            raise RuntimeError("Geen eigen bestandsgrootte gelukt")
        _schrijf(cfg["exiftool"], doel, ["-XMP-dc:Source=ltc" + "x" * n])
    st = os.stat(huidig)
    os.utime(doel, ns=(st.st_atime_ns, st.st_mtime_ns))
