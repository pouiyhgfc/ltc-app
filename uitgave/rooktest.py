"""Draait met de meegeleverde Python: doet de app het, inclusief ExifTool, ffmpeg, miniaturen, zoeken en het venster-onderdeel?"""
import json, os, shutil, subprocess, sys, tempfile, time, urllib.parse, urllib.request

app = os.path.abspath(sys.argv[1])
tmp = tempfile.mkdtemp()
os.environ.update(LOCALAPPDATA=os.path.join(tmp, "local"), USERPROFILE=os.path.join(tmp, "thuis"), HOME=os.path.join(tmp, "thuis"))
sys.path.insert(0, app)
os.chdir(tmp)
from PIL import Image
from kern import plek
fotos = os.path.join(tmp, "Foto's van Jan")
os.makedirs(os.path.join(fotos, "Vakantie"))
for i, n in enumerate(("los.jpg", "Vakantie/IMG_20250715_120000.jpg", "Vakantie/IMG_20250716_120000.heic")):
    im = Image.new("RGB", (800, 600), (200, 60 * i, 40))
    if n.endswith("heic"):
        import pillow_heif
        pillow_heif.from_pillow(im).save(os.path.join(fotos, *n.split("/")))
    else:
        im.save(os.path.join(fotos, *n.split("/")))
import imageio_ffmpeg
subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-f", "lavfi", "-i", "testsrc=d=2:s=320x240", "-pix_fmt", "yuv420p", os.path.join(fotos, "Vakantie", "film.mp4")], check=True)
pad = plek.maak_config(app, fotos)
assert json.load(open(pad, encoding="utf-8"))["bibliotheek"] == fotos and plek.maak_config(app, "X:\\anders") == pad
map_ = plek.voorbereiden(app)
exif = shutil.which("exiftool")
assert exif and exif.lower().startswith(app.lower()), exif
subprocess.run([exif, "-q", "-overwrite_original", "-GPSLatitude=35.03", "-GPSLatitudeRef=N", "-GPSLongitude=135.73", "-GPSLongitudeRef=E",
                os.path.join(fotos, "Vakantie", "IMG_20250715_120000.jpg")], check=True)
import app as appmod
from kern.config import laad_config
a, srv = appmod.start(laad_config(pad), 0, browser=False, kijken=True)
import threading
threading.Thread(target=srv.serve_forever, daemon=True).start()
u = f"http://127.0.0.1:{srv.server_address[1]}"
haal = lambda p: urllib.request.urlopen(u + p, timeout=60).read()
boom = json.loads(haal("/api/bib/boom"))
print("mappen:", boom)
m = json.loads(haal("/api/bib/map?rel=Vakantie"))
items = [i for d in m["dagen"] for i in d["items"]]
assert len(items) == 3, items
assert len([i for d in json.loads(haal("/api/bib/map?rel=."))["dagen"] for i in d["items"]]) == 1
for i in items:
    b = haal("/api/thumb?pad=" + urllib.parse.quote(i["pad"]))
    assert b[:2] == b"\xff\xd8", (i["naam"], b[:40])
r = json.loads(haal("/api/zoek?q=kyoto"))
assert r["aantal"] == 1, r
print("versie:", json.loads(haal("/api/versie")))
import webview, clr                                             # het venster-onderdeel laadt
print("rooktest goed")
srv.shutdown()
os._exit(0)
