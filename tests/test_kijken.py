"""Kijkstand: juiste bron per bestand (origineel, HEIC→JPEG, HEVC→H.264 op verzoek)."""
import os, shutil, subprocess, threading, time
import pytest
from PIL import Image
from kern import kijken

HIER = os.path.dirname(os.path.abspath(__file__))
SJABLOON = os.path.join(HIER, "sjabloon.mp4")


@pytest.fixture
def cfg(tmp_path):
    bib, werk = tmp_path / "bib", tmp_path / "werk"
    (bib / "2026").mkdir(parents=True); werk.mkdir()
    kijken._OMZET.clear()
    return {"bibliotheek": str(bib), "werkmap": str(werk)}


def _ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def hevc(doel):
    subprocess.run([_ffmpeg(), "-v", "error", "-y", "-i", SJABLOON, "-c:v", "libx265", "-x265-params", "log-level=error",
                    "-tag:v", "hvc1", doel], check=True)
    return doel


def test_buiten_bibliotheek_geweigerd(cfg, tmp_path):
    (tmp_path / "x.jpg").write_bytes(b"x")
    with pytest.raises(ValueError):
        kijken.in_bib(cfg, os.path.join(cfg["bibliotheek"], "..", "x.jpg"))


def test_jpg_is_origineel(cfg):
    p = os.path.join(cfg["bibliotheek"], "2026", "a.jpg")
    Image.new("RGB", (40, 30)).save(p)
    assert kijken.bron(cfg, p) == (os.path.realpath(p), "image/jpeg")


def test_heic_wordt_jpeg_volle_grootte(cfg):
    pytest.importorskip("pillow_heif")
    p = os.path.join(cfg["bibliotheek"], "2026", "b.heic")
    Image.new("RGB", (1200, 900), (200, 50, 50)).save(p, format="HEIF")
    voor = open(p, "rb").read()
    uit, mime = kijken.bron(cfg, p)
    assert mime == "image/jpeg" and uit.endswith(".jpg")
    assert os.path.dirname(uit) == os.path.join(cfg["werkmap"], "kijken")
    assert Image.open(uit).size == (1200, 900)
    t = os.stat(uit).st_mtime_ns
    time.sleep(0.02)
    assert kijken.bron(cfg, p)[0] == uit and os.stat(uit).st_mtime_ns == t
    assert open(p, "rb").read() == voor


def test_codec_hevc_en_h264(cfg):
    p = hevc(os.path.join(cfg["bibliotheek"], "2026", "v.mp4"))
    assert kijken.codec(p) == "hevc"
    assert kijken.codec(SJABLOON) == "h264"


def test_omzetten_maakt_h264_en_bron_wijst_ernaar(cfg):
    p = hevc(os.path.join(cfg["bibliotheek"], "2026", "v.mp4"))
    assert kijken.bron(cfg, p) == (os.path.realpath(p), "video/mp4")
    stappen = []
    uit = kijken.omzetten(cfg, p, stappen.append)
    assert uit == kijken.omgezet_pad(cfg, p) and kijken.codec(uit) == "h264"
    assert not [f for f in os.listdir(os.path.dirname(uit)) if ".part" in f]
    assert stappen and stappen[-1] == 100
    assert kijken.bron(cfg, p) == (uit, "video/mp4")
    assert kijken.omzet_status(cfg, p) == {"fase": "klaar", "procent": 100}


def test_halve_omzetting_telt_niet(cfg):
    p = hevc(os.path.join(cfg["bibliotheek"], "2026", "v.mp4"))
    d = os.path.join(cfg["werkmap"], "kijken"); os.makedirs(d)
    open(os.path.join(d, kijken.sleutel(p) + ".part.mp4"), "wb").close()
    assert kijken.omzet_status(cfg, p) == {"fase": "geen", "procent": 0}
    assert kijken.bron(cfg, p)[0] == os.path.realpath(p)


def test_dubbel_starten_een_proces(cfg, monkeypatch):
    p = os.path.join(cfg["bibliotheek"], "2026", "v.mp4"); shutil.copy(SJABLOON, p)
    gestart, los = [], threading.Event()

    def nep(cfg_, pad, voortgang=None):
        gestart.append(pad); los.wait(5)
        return kijken.omgezet_pad(cfg_, pad)
    monkeypatch.setattr(kijken, "omzetten", nep)
    a = kijken.start_omzetten(cfg, p)
    b = kijken.start_omzetten(cfg, p)
    time.sleep(0.1)
    los.set()
    assert len(gestart) == 1 and a["fase"] == "bezig" and b["fase"] == "bezig"


def test_mislukte_omzetting_geeft_fout(cfg, monkeypatch):
    p = os.path.join(cfg["bibliotheek"], "2026", "v.mp4"); shutil.copy(SJABLOON, p)
    monkeypatch.setattr(kijken, "omzetten", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("stuk")))
    kijken.start_omzetten(cfg, p)
    for _ in range(50):
        if kijken.omzet_status(cfg, p)["fase"] != "bezig":
            break
        time.sleep(0.02)
    assert kijken.omzet_status(cfg, p)["fase"] == "fout"
