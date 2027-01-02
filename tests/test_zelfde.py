"""30 dec: na een export haalde de app WhatsApp-foto's opnieuw op, omdat de laptop er een datum in had gezet."""
import os, random, shutil, struct, subprocess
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


def _zet_index_achteraan(pad):
    """Zoals veel telefoons opnemen: ftyp, free, mdat (beeld), moov (inhoudsopgave)."""
    b, i, d = open(pad, "rb").read(), 0, {}
    while i + 8 <= len(b):
        n = struct.unpack(">I", b[i:i + 4])[0]
        d[b[i + 4:i + 8]] = (i, b[i:i + n]); i += n
    voor = d[b"ftyp"][1] + d.get(b"free", (0, b""))[1]
    schuif, moov = len(voor) - d[b"mdat"][0], bytearray(d[b"moov"][1])
    k = moov.find(b"stco")
    while k > 0:
        for q in range(k + 12, k + 12 + 4 * struct.unpack(">I", moov[k + 8:k + 12])[0], 4):
            moov[q:q + 4] = struct.pack(">I", struct.unpack(">I", moov[q:q + 4])[0] + schuif)
        k = moov.find(b"stco", k + 4)
    open(pad, "wb").write(voor + d[b"mdat"][1] + moov)


@pytest.mark.parametrize("achteraan", [False, True])
@pytest.mark.parametrize("tags", [["-Keys:GPSCoordinates#=25.03 121.56 0", "-UserData:GPSCoordinates#=25.03 121.56 0"],
                                  ["-QuickTime:CreateDate=2026:01:01 10:00:00", "-UserData:GPSCoordinates#=25.03 121.56 0", "-XMP:City=X"]])
def test_video_met_plek_erin(omgeving, achteraan, tags):
    ctx, d = omgeving
    naam = "Snapchat-700000009.mp4"
    lap = os.path.join(ctx.cfg["bibliotheek"], "2026", naam)
    os.makedirs(os.path.dirname(lap), exist_ok=True)
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x240:d=2", "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", lap], check=True)
    if achteraan:
        _zet_index_achteraan(lap)
    b = open(lap, "rb").read()
    telbestand(d, "DCIM/Camera/" + naam, b)
    ok, _ = media.schrijf_tags("exiftool", lap, tags)
    assert ok and os.path.getsize(lap) != len(b)
    tb, s = proef(ctx, "ophalen")
    assert s["items"] == []
    assert b"\xa9xyz" in open(lap, "rb").read()                              # zo leest Android de plek


@pytest.mark.parametrize("inhoud", [b"", b"abc", b"\0" * 40, b"\0\0\0\x01mdat", b"\0\0\0\x20ftyp" + b"x" * 500])
def test_begin_zonder_index_van_kapotte_video(tmp_path, inhoud):
    p = tmp_path / "a.mp4"; p.write_bytes(inhoud)
    assert zelfde.begin_zonder_index(str(p)) is None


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


def test_al_op_laptop_geeft_laptoppaden(omgeving):
    ctx, d = omgeving
    inhoud = bytes(i % 251 for i in range(12_000))
    een = os.path.join(ctx.cfg["bibliotheek"], "2026", "A", "cam.jpg")
    twee = os.path.join(ctx.cfg["bibliotheek"], "2026", "B", "cam.jpg")
    os.makedirs(os.path.dirname(een), exist_ok=True)
    os.makedirs(os.path.dirname(twee), exist_ok=True)
    open(een, "wb").write(inhoud)
    open(twee, "wb").write(b"EXTRA" + inhoud)
    tpad1 = telbestand(d, "Pictures/Fotobibliotheek/2026/Barbecue/cam.jpg", inhoud)
    tel_root = ctx.cfg["telefoon_root"]
    tel_p = f"{tel_root}/Pictures/Fotobibliotheek/2026/Barbecue/cam.jpg"
    kandidaten = [{"pad": tel_p, "grootte": len(inhoud)}]
    al1 = zelfde.al_op_laptop(ctx.telefoon, kandidaten, {"cam.jpg": [(een, os.path.getsize(een))]})
    assert al1 == {tel_p: [een]}
    al2 = zelfde.al_op_laptop(ctx.telefoon, kandidaten, {"cam.jpg": [(een, os.path.getsize(een)), (twee, os.path.getsize(twee))]})
    assert al2 == {tel_p: [een, twee]}
    assert os.path.exists(tpad1)

