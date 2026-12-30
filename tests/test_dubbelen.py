"""30 dec: dubbele foto's in de bibliotheek. Liever één dubbele missen dan twee verschillende foto's gelijk noemen."""
import os, shutil, time
import pytest
from PIL import Image, ImageDraw
import testdata
from testdata import plaatje, exif
from kern import bibliotheek, dubbelen as db


@pytest.fixture
def bib(tmp_path):
    cfg = testdata.cfg_voor(str(tmp_path)); b = cfg["bibliotheek"]

    def p(rel):
        q = os.path.join(b, *rel.split("/")); os.makedirs(os.path.dirname(q), exist_ok=True)
        return q
    return cfg, p


def groepen(cfg):
    g = db.zoek(cfg, [])
    return {tuple(sorted(i["naam"] for i in x["items"])): x for x in g}


def test_soorten_dubbel(bib):
    cfg, p = bib
    im = plaatje(1, w=1600, h=1200)
    im.save(p("2026/IMG_20260301_120000.jpg"), quality=95); exif(p("2026/IMG_20260301_120000.jpg"), "-GPSLatitude=10", "-GPSLatitudeRef=N", "-GPSLongitude=20", "-GPSLongitudeRef=E")
    im.resize((1066, 800)).save(p("2026/IMG-20260305-WA0001.jpg"), quality=55)
    im.resize((1066, 800)).save(p("2026/IMG-20260305-WA0002.jpg"), quality=55)              # zelfde bestand nog eens
    # staand opgenomen (alleen een draaivlag) en een rechtop gezette WhatsApp-versie
    st = plaatje(2, w=1200, h=900); st.save(p("2026/IMG_20260302_120000.jpg"), quality=95); exif(p("2026/IMG_20260302_120000.jpg"), "-n", "-Orientation=6")
    st.rotate(-90, expand=True).resize((600, 800)).save(p("2026/IMG-20260302-WA0009.jpg"), quality=60)
    import imageio_ffmpeg, subprocess
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x240:d=2", "-c:v", "libx264", "-pix_fmt", "yuv420p", p("2026/VID_a.mp4")], check=True)
    shutil.copy(p("2026/VID_a.mp4"), p("2025/VID_b.mp4")); exif(p("2025/VID_b.mp4"), "-Keys:GPSCoordinates#=1 2 0")
    plaatje(3).save(p("2026/IMG_20260303_120000.jpg"))
    g = groepen(cfg)
    a = g[("IMG-20260305-WA0001.jpg", "IMG-20260305-WA0002.jpg", "IMG_20260301_120000.jpg")]
    assert not a["precies"] and a["items"][0]["naam"] == "IMG_20260301_120000.jpg" and a["items"][0]["gps"]
    assert [i["weg"] for i in a["items"]] == [False, False, True]                              # alleen de precieze kopie vanzelf
    assert ("IMG-20260302-WA0009.jpg", "IMG_20260302_120000.jpg") in g
    v = g[("VID_a.mp4", "VID_b.mp4")]
    assert v["precies"] and v["items"][0]["naam"] == "VID_b.mp4" and [i["weg"] for i in v["items"]] == [False, True]   # die met plek blijft
    assert len(g) == 3


def test_opnieuw_ingepakte_video(bib):
    """Snapchat: zelfde stukjes beeld en geluid, andere volgorde en andere inhoudsopgave."""
    import struct
    cfg, p = bib
    a, b, c = (os.urandom(9000) for _ in range(3))
    doos = lambda naam, x: struct.pack(">I", len(x) + 8) + naam + x
    for n, voor, x in (("Snapchat-1.mp4", b"", a + b + c), ("Snapchat-1 (2).mp4", doos(b"moov", b"x" * 40), b + a + c), ("Snapchat-3.mp4", b"", a + b + os.urandom(9000))):
        os.makedirs(os.path.dirname(p("2026/" + n)), exist_ok=True)
        open(p("2026/" + n), "wb").write(doos(b"ftyp", b"isom") + voor + doos(b"mdat", x))
    g = groepen(cfg)
    assert list(g) == [("Snapchat-1 (2).mp4", "Snapchat-1.mp4")]
    x = g[("Snapchat-1 (2).mp4", "Snapchat-1.mp4")]
    assert x["precies"] and [(i["naam"], i["weg"]) for i in x["items"]] == [("Snapchat-1.mp4", False), ("Snapchat-1 (2).mp4", True)]


def test_wat_niet_dubbel_is(bib):
    cfg, p = bib
    im = plaatje(5, w=1200, h=900)
    im.save(p("2026/IMG_20260401_120000.jpg"), quality=95); im.save(p("2026/IMG_20260401_120004.jpg"), quality=94)       # vlak na elkaar
    t = im.copy(); ImageDraw.Draw(t).rectangle((100, 600, 1100, 760), fill=(255, 255, 255)); t.save(p("2026/IMG-20260401-WA0003.jpg"))    # met een tekstbalk erop
    for i, n in enumerate(("mist1", "mist2")):
        Image.new("RGB", (900, 600), (200, 200, 201 + i)).save(p(f"2026/{n}.jpg"))
    for i in range(2):
        plaatje(9).save(p(f"Screenshots & app-afbeeldingen/Screenshots/Screenshot_2026-01-0{i + 1}-10-00-00.png"), compress_level=i + 1)
    Image.new("RGB", (4, 4)).save(p("2026/klein.jpg")); open(p("2026/kapot.jpg"), "wb").write(b"geen foto")
    assert groepen(cfg) == {}


def test_album_nooit_vanzelf_en_er_blijft_altijd_een(bib):
    cfg, p = bib
    plaatje(7).save(p("2026/a.jpg")); shutil.copy(p("2026/a.jpg"), p("Albums/Mooi/a.jpg"))
    db._UIT["groepen"] = db.zoek(cfg, [])
    g = db.uitkomst()["groepen"]
    assert len(g) == 1 and g[0]["precies"] and not any(i["weg"] for i in g[0]["items"])
    with pytest.raises(ValueError):
        db.controleer_weg([p("2026/a.jpg"), p("Albums/Mooi/a.jpg")])
    for fout in ([], [p("2026/iets-anders.jpg")]):
        with pytest.raises(ValueError):
            db.controleer_weg(fout)
    db.controleer_weg([p("2026/a.jpg")])
    log = None
    bibliotheek.weggooien(cfg, [p("2026/a.jpg")], log)
    assert db.uitkomst()["groepen"] == []
    bibliotheek.ongedaan(cfg, log)
    assert len(db.uitkomst()["groepen"]) == 1


def test_tweede_keer_leest_niets_opnieuw(bib, monkeypatch):
    cfg, p = bib
    for i in range(4):
        plaatje(20 + i).save(p(f"2026/x{i}.jpg"))
    db.zoek(cfg, [])
    monkeypatch.setattr(db, "maak_vinger", lambda q: pytest.fail("opnieuw gelezen: " + q))
    assert db.zoek(cfg, []) == []


def test_groot_aantal_blijft_snel():
    import numpy as np
    r = np.random.default_rng(1); items = []
    for i in range(9000):
        v = (4000, 3000, r.integers(0, 255, 1024, np.uint8).tobytes(), r.integers(0, 255, 8, np.uint8).tobytes())
        items.append({"pad": f"/b/{i}.jpg", "naam": f"{i}.jpg", "map": "2026", "grootte": 1000 + i, "video": False, "v": v, "sleutel": None, "dt": None, "gps": False, "b": 4000, "h": 3000})
    items.append({**items[0], "pad": "/b/kopie.jpg", "naam": "kopie.jpg"})
    t = time.time(); g = db.groepeer(items)
    assert len(g) == 1 and time.time() - t < 30
