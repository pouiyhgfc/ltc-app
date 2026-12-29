"""30 dec: na een export haalde de app WhatsApp-foto's opnieuw op, omdat de laptop er een datum in had gezet."""
import os, random, shutil, subprocess
import imageio_ffmpeg, pytest
import testdata
from kern import media, zelfde
from conftest import telbestand
from test_vangnet import proef

WA = "Android/media/com.whatsapp/WhatsApp/Media/WhatsApp Images/"


def _foto(pad, seed):
    from PIL import Image
    os.makedirs(os.path.dirname(pad), exist_ok=True)
    Image.frombytes("RGB", (160, 120), random.Random(seed).randbytes(160 * 120 * 3)).save(pad, quality=80)
    return open(pad, "rb").read()


def test_whatsapp_met_datum_erin_komt_niet_nog_eens(omgeving):
    ctx, d = omgeving
    naam = "IMG-20261211-WA0055.jpg"
    lap = os.path.join(ctx.cfg["bibliotheek"], "2026", naam)
    b = _foto(lap, 1)
    telbestand(d, WA + naam, b)
    testdata.exif(lap, "-DateTimeOriginal=2026:12:11 12:00:55", "-XMP:City=Ergens")
    assert os.path.getsize(lap) != len(b)
    # zelfde naam en ongeveer even groot, maar een andere foto: wel ophalen
    ander = "IMG-20261212-WA0001.jpg"
    _foto(os.path.join(ctx.cfg["bibliotheek"], "2026", ander), 2)
    telbestand(d, WA + ander, _foto(os.path.join(d, "los", ander), 3))
    # op de laptop hernoemd omdat de naam al bestond
    drie = "IMG-20261213-WA0002.jpg"
    c = _foto(os.path.join(ctx.cfg["bibliotheek"], "2026", "IMG-20261213-WA0002 (2).jpg"), 4)
    testdata.exif(os.path.join(ctx.cfg["bibliotheek"], "2026", "IMG-20261213-WA0002 (2).jpg"), "-DateTimeOriginal=2026:12:13 12:00:02")
    telbestand(d, WA + drie, c)
    tb, s = proef(ctx, "ophalen")
    assert [i["naam"] for i in s["items"]] == [ander]
    # onthouden: ook als de laptopfoto daarna weg is
    os.remove(lap)
    tb, s = proef(ctx, "ophalen")
    assert [i["naam"] for i in s["items"]] == [ander]


@pytest.mark.parametrize("vooraan", [[], ["-movflags", "+faststart"]])       # gegevens achteraan of vooraan in het bestand
def test_video_met_plek_erin(omgeving, vooraan):
    ctx, d = omgeving
    naam = "Snapchat-700000009.mp4"
    lap = os.path.join(ctx.cfg["bibliotheek"], "2026", naam)
    os.makedirs(os.path.dirname(lap), exist_ok=True)
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x240:d=2", "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", *vooraan, lap], check=True)
    b = open(lap, "rb").read()
    telbestand(d, "DCIM/Camera/" + naam, b)
    ok, _ = media.schrijf_tags("exiftool", lap, ["-Keys:GPSCoordinates#=25.03 121.56 0", "-UserData:GPSCoordinates#=25.03 121.56 0"])
    assert ok and os.path.getsize(lap) != len(b)
    tb, s = proef(ctx, "ophalen")
    assert s["items"] == []
    assert b"\xa9xyz" in open(lap, "rb").read()                              # zo leest Android de plek


def test_quarantaine_leeg_en_toch_niet_opnieuw(omgeving):
    ctx, d = omgeving
    q = os.path.join(ctx.cfg["quarantaine"], "Weggegooid", "IMG-20261201-WA0003.jpg")
    b = _foto(q, 5)
    telbestand(d, WA + "IMG-20261201-WA0003.jpg", b)
    tb, s = proef(ctx, "ophalen")
    assert s["items"] == []
    shutil.rmtree(os.path.join(ctx.cfg["quarantaine"], "Weggegooid"))
    tb, s = proef(ctx, "ophalen")
    assert s["items"] == []


def test_kale_naam():
    assert zelfde.kale_naam("IMG-20261213-WA0002 (2).JPG") == "img-20261213-wa0002.jpg" and zelfde.kale_naam("a (b).jpg") == "a (b).jpg"
