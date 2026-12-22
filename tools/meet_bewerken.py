"""Meetscript voor de bewerkmodus in LTC Foto's (alleen tijdelijke testbestanden).
Gebruik: python tools/meet_bewerken.py
Raakt nooit de echte Fotobibliotheek, data*/ of config*.json."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

import imageio_ffmpeg
import numpy as np
import pillow_heif
from PIL import Image, ImageEnhance

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HIER))
from kern import media  # noqa: E402

pillow_heif.register_heif_opener()

FLAGS = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if os.name == "nt" else {}
DATUM_ORIG = "2026:09:27 14:30:00"
GPS_LAT = 7.0731
GPS_LON = 125.6128
VIDEO_CT = "2026-09-27T06:30:00Z"


def meet(label, fn):
    t0 = time.perf_counter()
    res = fn()
    dt = time.perf_counter() - t0
    return label, dt, res


def mb(pad):
    return os.path.getsize(pad) / (1024 * 1024)


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, **FLAGS)
    if r.returncode != 0:
        raise RuntimeError(f"Commando faalde ({r.returncode}): {' '.join(cmd[:6])}...\n{r.stderr[-400:]}")
    return r


def maak_12mp_beeld():
    """4000x3000 RGB met verloop + subtiele ruis (realistische JPEG/HEIC-compressie)."""
    rng = np.random.default_rng(42)
    h, w = 3000, 4000
    y = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    x = np.linspace(0, 1, w, dtype=np.float32)[None, :]
    r = np.clip(0.15 + 0.70 * x + 0.10 * np.sin(y * 12), 0, 1)
    g = np.clip(0.20 + 0.55 * y + 0.12 * np.cos(x * 10), 0, 1)
    b = np.clip(0.35 + 0.45 * (1 - x) + 0.08 * np.sin((x + y) * 18), 0, 1)
    arr = np.stack([r, g, b], axis=-1) * 255.0
    ruis = rng.normal(0, 6.0, size=arr.shape).astype(np.float32)
    return Image.fromarray(np.clip(arr + ruis, 0, 255).astype(np.uint8), mode="RGB")


def pas_shader_formule_toe(im, belichting=0.25, contrast=0.15, verzadiging=0.20, warmte=0.10):
    """Referentie-implementatie in float32 — zelfde wiskunde als de WebGL2-previewshader."""
    arr = np.asarray(im, dtype=np.float32) / 255.0
    # 1. Belichting (stops: 2^ev)
    arr *= 2.0 ** belichting
    # 2. Warmte (subtiele R/B-verschuiving)
    arr[..., 0] *= 1.0 + 0.18 * warmte
    arr[..., 2] *= 1.0 - 0.18 * warmte
    # 3. Contrast rond 0.5
    c_f = 1.0 + contrast
    arr = (arr - 0.5) * c_f + 0.5
    # 4. Verzadiging t.o.v. luminantie (Rec.709)
    lum = (0.2126 * arr[..., 0] + 0.7152 * arr[..., 1] + 0.0722 * arr[..., 2])[..., None]
    arr = lum + (arr - lum) * (1.0 + verzadiging)
    return Image.fromarray((np.clip(arr, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8), mode="RGB")


def crop_en_rechtzetten(im, hoek=2.0, marge=0.10):
    w, h = im.size
    dx, dy = int(w * marge), int(h * marge)
    gec = im.crop((dx, dy, w - dx, h - dy))
    return gec.rotate(hoek, resample=Image.BICUBIC, expand=False)


def lees_foto_tags(exiftool, pad):
    r = run([exiftool, "-j", "-n", "-DateTimeOriginal", "-GPSLatitude", "-GPSLongitude", "-Orientation", pad])
    return json.loads(r.stdout or "[]")[0]


def lees_video_ct(ffmpeg, pad):
    r = subprocess.run([ffmpeg, "-hide_banner", "-i", pad], capture_output=True, text=True, **FLAGS)
    for regel in (r.stderr or "").splitlines():
        if "creation_time" in regel.lower():
            return regel.strip()
    return "(ontbreekt)"


def bouw_testbestanden(tmp, ffmpeg, exiftool):
    print("Testbestanden genereren in tijdelijke map...")
    im = maak_12mp_beeld()
    jpg = os.path.join(tmp, "foto_12mp.jpg")
    heic = os.path.join(tmp, "foto_12mp.heic")
    im.save(jpg, "JPEG", quality=92)
    im.save(heic, "HEIF", quality=90)
    tags = [
        f"-DateTimeOriginal={DATUM_ORIG}",
        f"-CreateDate={DATUM_ORIG}",
        f"-GPSLatitude={abs(GPS_LAT)}", "-GPSLatitudeRef=N",
        f"-GPSLongitude={abs(GPS_LON)}", "-GPSLongitudeRef=E",
        "-Orientation=1", "-overwrite_original",
    ]
    run([exiftool, "-q", "-m", *tags, jpg, heic])

    vid_h264 = os.path.join(tmp, "video_h264_60s.mp4")
    vid_hevc = os.path.join(tmp, "video_hevc_60s.mp4")
    run([
        ffmpeg, "-v", "error", "-y",
        "-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=30:duration=60",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=60",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k",
        "-metadata", f"creation_time={VIDEO_CT}",
        vid_h264,
    ])
    run([
        ffmpeg, "-v", "error", "-y",
        "-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=30:duration=60",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=60",
        "-c:v", "libx265", "-preset", "ultrafast", "-crf", "28", "-tag:v", "hvc1",
        "-x265-params", "log-level=error", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k",
        "-metadata", f"creation_time={VIDEO_CT}",
        vid_hevc,
    ])
    print(f"  foto_12mp.jpg:      {mb(jpg):.2f} MB")
    print(f"  foto_12mp.heic:     {mb(heic):.2f} MB")
    print(f"  video_h264_60s.mp4: {mb(vid_h264):.2f} MB")
    print(f"  video_hevc_60s.mp4: {mb(vid_hevc):.2f} MB\n")
    return jpg, heic, vid_h264, vid_hevc


def main():
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    exiftool = shutil.which("exiftool")
    if not exiftool:
        print("FOUT: exiftool niet gevonden op PATH", file=sys.stderr)
        sys.exit(1)

    tmp = tempfile.mkdtemp(prefix="ltc_meet_")
    resultaten = []
    try:
        jpg, heic, vid_h264, vid_hevc = bouw_testbestanden(tmp, ffmpeg, exiftool)

        # ---- FOTO 12 MP JPEG ----
        def preview_1600():
            with Image.open(jpg) as src:
                src.draft("RGB", (1600, 1600))
                src.thumbnail((1600, 1600))
                out = pas_shader_formule_toe(src.convert("RGB"))
                uit = os.path.join(tmp, "preview_1600.jpg")
                out.save(uit, "JPEG", quality=85)
                return uit

        def jpg_pillow():
            with Image.open(jpg) as src:
                im = crop_en_rechtzetten(src.convert("RGB"))
                im = ImageEnhance.Brightness(im).enhance(1.18)
                im = ImageEnhance.Contrast(im).enhance(1.15)
                im = ImageEnhance.Color(im).enhance(1.20)
                uit = os.path.join(tmp, "uit_jpg_pillow.jpg")
                im.save(uit, "JPEG", quality=92)
                return uit

        def jpg_numpy():
            with Image.open(jpg) as src:
                im = crop_en_rechtzetten(src.convert("RGB"))
                im = pas_shader_formule_toe(im)
                uit = os.path.join(tmp, "uit_jpg_numpy.jpg")
                im.save(uit, "JPEG", quality=92)
                return uit

        resultaten.append(meet("Foto 12MP JPG -> preview 1600px (draft+NumPy)", preview_1600))
        resultaten.append(meet("Foto 12MP JPG -> crop+2°+ImageEnhance (q=92)", jpg_pillow))
        lbl, dt, uit_jpg_np = meet("Foto 12MP JPG -> crop+2°+NumPy shader (q=92)", jpg_numpy)
        resultaten.append((lbl, dt, uit_jpg_np))

        # ExifTool -tagsFromFile los vs -stay_open
        resultaten.append(meet(
            "ExifTool -tagsFromFile (losse aanroep)",
            lambda: (run([exiftool, "-q", "-m", "-tagsFromFile", jpg, "-all:all", "-Orientation=1", "-overwrite_original", uit_jpg_np]), uit_jpg_np)[1],
        ))
        with media.sessie(exiftool) as s:
            # Opwarmen zodat we het echte hergebruik meten
            s.voer_uit(["-ver"])
            uit_sess = os.path.join(tmp, "uit_jpg_sess.jpg")
            shutil.copyfile(uit_jpg_np, uit_sess)
            resultaten.append(meet(
                "ExifTool -tagsFromFile (kern.media.sessie)",
                lambda: (s.voer_uit(["-q", "-m", "-tagsFromFile", jpg, "-all:all", "-Orientation=1", "-overwrite_original", uit_sess]), uit_sess)[1],
            ))
            # Verliesvrij draaien via EXIF Orientation
            rot_los = os.path.join(tmp, "rot_los.jpg")
            rot_sess = os.path.join(tmp, "rot_sess.jpg")
            shutil.copyfile(jpg, rot_los)
            shutil.copyfile(jpg, rot_sess)
            resultaten.append(meet(
                "JPEG 90° draaien EXIF Orientation (los)",
                lambda: (run([exiftool, "-q", "-m", "-Orientation#=6", "-overwrite_original", rot_los]), rot_los)[1],
            ))
            resultaten.append(meet(
                "JPEG 90° draaien EXIF Orientation (sessie)",
                lambda: (s.voer_uit(["-q", "-m", "-Orientation#=6", "-overwrite_original", rot_sess]), rot_sess)[1],
            ))

        tags_na = lees_foto_tags(exiftool, uit_jpg_np)

        # ---- FOTO 12 MP HEIC ----
        def heic_naar_heic():
            with Image.open(heic) as src:
                im = pas_shader_formule_toe(crop_en_rechtzetten(src.convert("RGB")))
                uit = os.path.join(tmp, "uit_heic.heic")
                im.save(uit, "HEIF", quality=90)
                run([exiftool, "-q", "-m", "-tagsFromFile", heic, "-all:all", "-Orientation=1", "-overwrite_original", uit])
                return uit

        def heic_naar_jpg():
            with Image.open(heic) as src:
                im = pas_shader_formule_toe(crop_en_rechtzetten(src.convert("RGB")))
                uit = os.path.join(tmp, "uit_heic_naar_jpg.jpg")
                im.save(uit, "JPEG", quality=92)
                run([exiftool, "-q", "-m", "-tagsFromFile", heic, "-all:all", "-Orientation=1", "-overwrite_original", uit])
                return uit

        resultaten.append(meet("Foto 12MP HEIC -> crop+2°+NumPy -> HEIC q=90 + EXIF", heic_naar_heic))
        resultaten.append(meet("Foto 12MP HEIC -> crop+2°+NumPy -> JPG q=92 + EXIF", heic_naar_jpg))

        # ---- VIDEO 60 s 1080p ----
        def ff(uitnaam, args):
            uit = os.path.join(tmp, uitnaam)
            run([ffmpeg, "-v", "error", "-y", *args, uit])
            return uit

        resultaten.append(meet("Video 60s H.264 -> inkorten 10-40s (-c copy)",
                               lambda: ff("h264_copy.mp4", ["-ss", "10", "-to", "40", "-i", vid_h264, "-c", "copy", "-map_metadata", "0", "-movflags", "+faststart"])))
        resultaten.append(meet("Video 60s HEVC -> inkorten 10-40s (-c copy)",
                               lambda: ff("hevc_copy.mp4", ["-ss", "10", "-to", "40", "-i", vid_hevc, "-c", "copy", "-map_metadata", "0", "-movflags", "+faststart"])))
        resultaten.append(meet("Video 60s H.264 -> inkorten 10-40s (hercodeer, 2 thr)",
                               lambda: ff("h264_re2.mp4", ["-ss", "10", "-to", "40", "-i", vid_h264, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "copy", "-map_metadata", "0", "-movflags", "+faststart", "-threads", "2"])))
        resultaten.append(meet("Video 60s H.264 -> inkorten 10-40s (hercodeer, auto thr)",
                               lambda: ff("h264_rea.mp4", ["-ss", "10", "-to", "40", "-i", vid_h264, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "copy", "-map_metadata", "0", "-movflags", "+faststart"])))
        resultaten.append(meet("Video 60s H.264 -> geluid uit (-c:v copy -an)",
                               lambda: ff("h264_mute.mp4", ["-i", vid_h264, "-c:v", "copy", "-an", "-map_metadata", "0", "-movflags", "+faststart"])))
        resultaten.append(meet("Video 60s H.264 -> 90° draaien (display_rotation copy)",
                               lambda: ff("h264_rot_copy.mp4", ["-display_rotation", "90", "-i", vid_h264, "-c", "copy", "-map_metadata", "0", "-movflags", "+faststart"])))
        resultaten.append(meet("Video 60s H.264 -> 90° draaien (transpose, 2 thr)",
                               lambda: ff("h264_rot_re.mp4", ["-i", vid_h264, "-vf", "transpose=1", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "copy", "-map_metadata", "0", "-movflags", "+faststart", "-threads", "2"])))

        def frame_opslaan():
            uit = os.path.join(tmp, "frame_15s.jpg")
            run([ffmpeg, "-v", "error", "-y", "-ss", "15", "-i", vid_h264, "-frames:v", "1", "-q:v", "2", uit])
            run([exiftool, "-q", "-m", "-tagsFromFile", vid_h264, "-DateTimeOriginal<CreateDate", "-overwrite_original", uit])
            return uit

        resultaten.append(meet("Video 60s H.264 -> frame opslaan (15s) + EXIF", frame_opslaan))

        # ---- RAPPORT ----
        print("=== MEETRESULTATEN ===")
        print(f"{'Bewerking':<56} {'Tijd (s)':>9} {'Grootte':>10}")
        print("-" * 77)
        for label, dt, uit in resultaten:
            g = f"{mb(uit):.2f} MB" if uit and os.path.exists(uit) else "-"
            print(f"{label:<56} {dt:>9.2f} {g:>10}")

        print("\n=== METADATA-CONTROLE ===")
        print(f"JPG na edit + tagsFromFile: DateTimeOriginal={tags_na.get('DateTimeOriginal')} | "
              f"GPS=({tags_na.get('GPSLatitude')}, {tags_na.get('GPSLongitude')}) | Orientation={tags_na.get('Orientation')}")
        for naam in ("h264_copy.mp4", "hevc_copy.mp4", "h264_re2.mp4", "h264_rot_copy.mp4"):
            print(f"{naam}: {lees_video_ct(ffmpeg, os.path.join(tmp, naam))}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        print("\nTijdelijke map opgeruimd.")


if __name__ == "__main__":
    main()
