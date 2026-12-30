"""Kijkstand 'LTC Foto's' (18 dec): welk bestand het venster krijgt. Alleen lezen; originelen worden nooit geschreven.
HEIC/HEIF -> JPEG op volle grootte in de cache; HEVC-video -> H.264 in de cache, alleen als je erom vraagt."""
import hashlib, mimetypes, os, re, subprocess, threading
from . import media

MAP = "kijken"                                   # <werkmap>/kijken: cache, mag altijd weg
HEIF = {".heic", ".heif"}
LAAGSTE = 0x00000040                             # Windows IDLE_PRIORITY_CLASS: omzetten mag de laptop niet laten blazen
_OMZET = {}                                      # sleutel -> {"fase", "procent"}
_LOCK = threading.Lock()
_FFMPEG = threading.BoundedSemaphore(1)          # één omzetting tegelijk


def in_bib(cfg, pad):
    bib = os.path.normcase(os.path.realpath(cfg["bibliotheek"]))
    p = os.path.realpath(pad)
    if not os.path.normcase(p).startswith(bib + os.sep) or not os.path.isfile(p):
        raise ValueError("Alleen bestanden uit je bibliotheek")
    return p


def zonder_datum(cfg, paden):
    """Welke van deze bestanden hebben zelf geen opnamedatum? (De app schat die dan uit de naam of de bestandstijd.)"""
    from . import datumherstel, metacache
    bib = os.path.normcase(os.path.abspath(cfg["bibliotheek"])) + os.sep
    paden = [p for p in (paden if isinstance(paden, list) else []) if isinstance(p, str) and os.path.normcase(os.path.abspath(p)).startswith(bib) and media.is_media(p) and os.path.isfile(p)]
    metas = metacache.lees(cfg, paden)
    return [p for p in paden if not datumherstel.heeft_datum(p, media.meta_van(metas, p))]


def sleutel(pad):
    p = os.path.realpath(pad)
    st = os.stat(p)
    return hashlib.sha1(f"{os.path.normcase(p)}|{st.st_size}|{st.st_mtime_ns}".encode("utf-8")).hexdigest()[:20]


def _map(cfg):
    d = os.path.join(cfg["werkmap"], MAP)
    os.makedirs(d, exist_ok=True)
    return d


def _exe():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def _vlaggen(laag=False):
    v = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return v | LAAGSTE if (laag and os.name == "nt") else v


def _info(pad):
    r = subprocess.run([_exe(), "-hide_banner", "-i", pad], capture_output=True, timeout=30, creationflags=_vlaggen())
    return r.stderr.decode("utf-8", "replace")


def codec(pad):
    m = re.search(r"Video: (\w+)", _info(pad))
    return m.group(1) if m else None


def _duur(tekst):
    m = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", tekst)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0


def heic_jpeg(cfg, pad):
    uit = os.path.join(_map(cfg), sleutel(pad) + ".jpg")
    if not os.path.exists(uit):
        from PIL import Image, ImageOps
        tmp = uit + ".part"
        with Image.open(pad) as im:
            ImageOps.exif_transpose(im).convert("RGB").save(tmp, "JPEG", quality=92)
        os.replace(tmp, uit)
    return uit


def omgezet_pad(cfg, pad):
    return os.path.join(cfg["werkmap"], MAP, sleutel(pad) + ".mp4")


def bron(cfg, pad):
    p = os.path.realpath(pad)
    ext = os.path.splitext(p)[1].lower()
    if ext in HEIF:
        return heic_jpeg(cfg, p), "image/jpeg"
    if ext in media.VIDEO and os.path.exists(omgezet_pad(cfg, p)):
        return omgezet_pad(cfg, p), "video/mp4"
    soort = {".mov": "video/quicktime", ".mp4": "video/mp4"}.get(ext) or mimetypes.guess_type(p)[0] or "application/octet-stream"
    return p, soort


def omzetten(cfg, pad, voortgang=None):
    """Synchroon: H.264 (max 1920 breed) naar <sleutel>.part.mp4, daarna pas de echte naam."""
    uit = omgezet_pad(cfg, pad)
    _map(cfg)
    tmp = f"{uit[:-4]}.{os.getpid()}.part.mp4"            # de andere app kan dezelfde video aan het omzetten zijn
    duur = _duur(_info(pad)) or 1.0
    cmd = [_exe(), "-v", "error", "-y", "-i", pad, "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
           "-vf", "scale='min(1920,iw)':-2", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
           "-movflags", "+faststart", "-threads", "2", "-progress", "pipe:1", "-nostats", tmp]
    with _FFMPEG:
        pr = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=_vlaggen(laag=True))
        for regel in pr.stdout:
            m = re.match(rb"out_time_us=(\d+)", regel)
            if m and voortgang:
                voortgang(min(99, int(int(m.group(1)) / 1e6 / duur * 100)))
        fout = pr.stderr.read().decode("utf-8", "replace")
        if pr.wait() != 0 or not os.path.exists(tmp):
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)                       # half cachebestand (nooit een origineel)
                except OSError:
                    pass
            raise RuntimeError(f"ffmpeg: {fout.strip()[-300:]}")
        os.replace(tmp, uit)
    if voortgang:
        voortgang(100)
    return uit


def omzet_status(cfg, pad):
    if os.path.exists(omgezet_pad(cfg, pad)):
        return {"fase": "klaar", "procent": 100}
    with _LOCK:
        return dict(_OMZET.get(sleutel(pad)) or {"fase": "geen", "procent": 0})


def start_omzetten(cfg, pad):
    k = sleutel(pad)
    if os.path.exists(omgezet_pad(cfg, pad)):
        return {"fase": "klaar", "procent": 100}
    with _LOCK:
        if (_OMZET.get(k) or {}).get("fase") == "bezig":
            return dict(_OMZET[k])
        _OMZET[k] = {"fase": "bezig", "procent": 0}

    def zet(procent):
        with _LOCK:
            _OMZET[k] = {"fase": "bezig", "procent": procent}

    def werk():
        try:
            omzetten(cfg, pad, zet)
            st = {"fase": "klaar", "procent": 100}
        except Exception:
            st = {"fase": "fout", "procent": 0}
        with _LOCK:
            _OMZET[k] = st
    threading.Thread(target=werk, daemon=True, name="omzetten").start()
    return {"fase": "bezig", "procent": 0}
