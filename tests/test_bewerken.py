"""Bewerkmodus (22 dec): recepten, renderen, veilig opslaan, Ctrl+Z en de wachtrij."""
import datetime, io, os, re, shutil, subprocess, threading, time
import numpy as np
import pytest
from PIL import Image, ImageCms, ImageDraw, ImageOps
import testdata
from kern import bewerken as bw, bibliotheek as bb, kijken, media, render
from kern.bestanden import lees_json


@pytest.fixture
def cfg(tmp_path):
    c = testdata.cfg_voor(str(tmp_path))
    for k in ("bibliotheek", "import", "twijfel", "quarantaine", "werkmap"):
        os.makedirs(c[k], exist_ok=True)
    c["log"] = str(tmp_path / "log.tsv")
    bw._CFGS.clear(); bw.registreer(c)
    bw._RIJ.clear(); bw._KLAAR.clear(); bw._FOUTEN.clear(); bw._HERNOEMD.clear()
    yield c
    assert bw.wacht_klaar(60)
    bw._CFGS.clear()


def hoeken(b=400, h=300):
    """Rood linksboven, groen rechtsboven, blauw linksonder, wit rechtsonder."""
    im = Image.new("RGB", (b, h), "white")
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, b // 2, h // 2), fill=(200, 30, 30)); d.rectangle((b // 2, 0, b, h // 2), fill=(30, 200, 30))
    d.rectangle((0, h // 2, b // 2, h), fill=(30, 30, 200))
    return im


def foto(cfg, rel="2026/a.jpg", im=None, stand=None, datum="2026:09:14 08:30:00", gps=True, **kw):
    p = os.path.join(cfg["bibliotheek"], rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    (im or hoeken()).save(p, **({"quality": 90} if not p.endswith(".png") else {}), **kw)
    tags = [f"-DateTimeOriginal={datum}"] + (["-GPSLatitude=7.07", "-GPSLatitudeRef=N", "-GPSLongitude=125.6", "-GPSLongitudeRef=E"] if gps else [])
    testdata.exif(p, *tags, *([f"-IFD0:Orientation#={stand}"] if stand else []))
    os.utime(p, (1_790_000_000, 1_790_000_000))
    return p


def ff(*a):
    subprocess.run([kijken._exe(), "-v", "error", "-y", *a], check=True)


def film(cfg, rel="2026/v.mp4", sec=10):
    p = os.path.join(cfg["bibliotheek"], rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    ff("-f", "lavfi", "-i", f"color=red:s=160x240:r=30:d={sec}", "-f", "lavfi", "-i", f"color=blue:s=160x240:r=30:d={sec}",
       "-f", "lavfi", "-i", f"sine=d={sec}", "-filter_complex", "[0][1]hstack", "-c:v", "libx264", "-pix_fmt", "yuv420p",
       "-g", "60", "-keyint_min", "60", "-sc_threshold", "0", "-c:a", "aac", p)
    testdata.exif(p, "-QuickTime:CreateDate=2026:09:14 00:30:00", "-Keys:GPSCoordinates#=7.07 125.6 0")
    os.utime(p, (1_790_000_000, 1_790_000_000))
    return p


def meta(cfg, p):
    m = media.meta_van(media.exif(cfg["exiftool"], [p]), p)
    return m.get("DateTimeOriginal") or m.get("CreateDate"), media.gps(m)


def rechtop(p):
    with Image.open(p) as im:
        return ImageOps.exif_transpose(im).convert("RGB")


def stand(p):
    with Image.open(p) as im:
        return im.getexif().get(274, 1)


def kleur(px):
    return "wit" if min(px) > 150 else "RGB"[max(range(3), key=lambda i: px[i])]


def vier(im):
    b, h = im.size
    return "".join(kleur(im.getpixel(q)) for q in ((b // 8, h // 8), (b * 7 // 8, h // 8), (b // 8, h * 7 // 8), (b * 7 // 8, h * 7 // 8)))


def vol(**k):
    return {**render.NEUTRAAL_FOTO, **k}


def duur(p):
    return kijken._duur(kijken._info(p))


# ---- recept en versielijst ----

def test_schoon_begrenst():
    assert bw.schoon({"belichting": 9}, False)["belichting"] == 2
    assert bw.schoon({"schaduwen": 9}, False)["schaduwen"] == 1
    assert bw.schoon({"schaduwen": -9}, False)["schaduwen"] == -1
    assert bw.schoon({"lichte_delen": 9}, False)["lichte_delen"] == 1
    assert bw.schoon({"lichte_delen": -9}, False)["lichte_delen"] == -1
    for fout in ({"x": 1}, {"draai": 45}, {"belichting": "1"}, {"belichting": float("nan")}, {"uitsnede": {"x": 0}}, [], None):
        with pytest.raises(ValueError):
            bw.schoon(fout, False)
    with pytest.raises(ValueError):
        bw.schoon({"van": 5, "tot": 4}, True)
    u = bw.schoon({"uitsnede": {"x": 0.9, "y": -1, "w": 5, "h": 0.5}}, False)["uitsnede"]
    assert u["x"] + u["w"] <= 1 and u["y"] == 0


def test_zoek_volgt_verplaatste_foto(cfg):
    p = foto(cfg)
    bw.opslaan(cfg, p, {"contrast": 0.2}, cfg["log"])
    n = os.path.join(cfg["bibliotheek"], "Albums", "ander.jpg"); os.makedirs(os.path.dirname(n)); os.rename(p, n)
    assert bw.zoek(cfg, n)["recept"]["contrast"] == 0.2
    foto(cfg, im=Image.new("RGB", (90, 80), "red"))                       # andere foto op dezelfde plek
    assert bw.zoek(cfg, p) is None


def test_metadata_schrijven_houdt_recept_en_nieuwe_datum(cfg):
    p = foto(cfg)
    bw.opslaan(cfg, p, {"contrast": 0.2}, cfg["log"])
    assert media.schrijf_metadata(cfg["exiftool"], p, datum=datetime.datetime(2025, 1, 2, 3, 4, 5))
    z = bw.zoek(cfg, p)
    assert z["recept"]["contrast"] == 0.2 and z["meta"] is True
    bw.opslaan(cfg, p, {"belichting": 0.5}, cfg["log"])
    assert meta(cfg, p)[0].startswith("2025:01:02")
    bw.herstel(cfg, p, cfg["log"])
    assert meta(cfg, p)[0].startswith("2025:01:02") and meta(cfg, p)[1][0] == pytest.approx(7.07)
    assert np.array_equal(np.asarray(rechtop(p)), np.asarray(rechtop(bw.zoek(cfg, p)["origineel"])))


# ---- renderen ----

def test_pixelformule():
    a = np.full((600, 3, 3), 100, np.uint8)
    assert render.pas_toe(a, vol()) is a
    assert (render.pas_toe(a, vol(belichting=1)) == 200).all()
    w = render.pas_toe(a, vol(warmte=1))[0, 0]
    assert list(w) == [118, 100, 82]
    g = render.pas_toe(np.array([[[200, 50, 50]]], np.uint8), vol(verzadiging=-1))[0, 0]
    assert g[0] == g[1] == g[2]


def test_schaduwen_en_lichte_delen_formule():
    rng = np.random.default_rng(1)
    a = rng.integers(0, 256, (64, 64, 3), dtype=np.uint8)
    # Met 0 exact hetzelfde beeld, ook als de twee velden in het recept ontbreken (oud recept)
    oud = {"draai": 0, "hoek": 0.0, "uitsnede": None, "belichting": 0.2, "contrast": 0.1, "verzadiging": -0.1, "warmte": 0.15}
    assert np.array_equal(render.pas_toe(a, vol(schaduwen=0, lichte_delen=0)), a)
    assert np.array_equal(render.pas_toe(a, oud), render.pas_toe(a, {**oud, "schaduwen": 0.0, "lichte_delen": 0.0}))

    donker = np.array([[[30, 45, 25]]], np.uint8)
    licht = np.array([[[220, 210, 195]]], np.uint8)
    assert int(render.pas_toe(donker, vol(schaduwen=0.8)).mean()) > int(donker.mean()) + 15
    assert int(render.pas_toe(donker, vol(schaduwen=-0.8)).mean()) < int(donker.mean()) - 10
    assert int(render.pas_toe(licht, vol(lichte_delen=-0.8)).mean()) < int(licht.mean()) - 30
    assert int(render.pas_toe(licht, vol(lichte_delen=0.8)).mean()) > int(licht.mean()) + 20

    # Kleurverhouding (tint) blijft gelijk: zelfde schaalfactor op R, G en B
    d_uit = render.pas_toe(np.array([[[40, 80, 60]]], np.uint8), vol(schaduwen=0.6))[0, 0].astype(float)
    assert abs((d_uit[1] / d_uit[0]) - 2.0) < 0.08
    assert abs((d_uit[2] / d_uit[0]) - 1.5) < 0.08


def test_oud_recept_zonder_nieuwe_velden_geen_nieuwe_versie(cfg):
    p = foto(cfg)
    bw.opslaan(cfg, p, {"contrast": 0.2}, cfg["log"])
    z = bw.zoek(cfg, p)
    # Boots een oud opgeslagen recept na zonder 'schaduwen' en 'lichte_delen'
    jp = os.path.join(bw._map(cfg), z["id"] + ".json")
    data = lees_json(jp)
    for v in data["versies"]:
        if v["recept"]:
            v["recept"].pop("schaduwen", None)
            v["recept"].pop("lichte_delen", None)
    bw._schrijf(cfg, data)
    aantal_voor = len(lees_json(jp)["versies"])
    sha_voor = media.sha(p)
    # Zelfde recept met de nieuwe velden op 0 mag geen nieuwe versie opleveren
    r_nieuw = {**render.NEUTRAAL_FOTO, "contrast": 0.2, "schaduwen": 0.0, "lichte_delen": 0.0}
    bw.opslaan(cfg, p, r_nieuw, cfg["log"])
    assert len(lees_json(jp)["versies"]) == aantal_voor
    assert media.sha(p) == sha_voor


@pytest.mark.parametrize("begin", range(1, 9))
def test_jpeg_draaien_verliesvrij_en_rechtsom(cfg, begin):
    p = foto(cfg, stand=begin)
    voor = rechtop(p); ruw = np.asarray(Image.open(p))
    bw.opslaan(cfg, p, {"draai": 90}, cfg["log"])
    assert np.array_equal(np.asarray(Image.open(p)), ruw)                  # pixels in het bestand onveranderd
    assert np.array_equal(np.asarray(rechtop(p)), np.asarray(voor.transpose(Image.Transpose.ROTATE_270)))


def test_draaien_geeft_altijd_andere_grootte(cfg):
    p = foto(cfg, stand=1)
    maten = [os.path.getsize(p)]
    for d in (90, 180, 270):
        bw.opslaan(cfg, p, {"draai": d}, cfg["log"])
        maten.append(os.path.getsize(p))
    assert len(set(maten)) == 4


@pytest.mark.parametrize("naam", ["a.jpg", "b.heic", "c.png", "d.webp"])
def test_datum_gps_mtime_blijven(cfg, naam):
    p = foto(cfg, "2026/照片 مرحبا/" + naam)
    n = bw.opslaan(cfg, p, {"belichting": 0.3, "draai": 90}, cfg["log"])["pad"]
    d, (la, lo) = meta(cfg, n)
    assert d.startswith("2026:09:14 08:30:00") and la == pytest.approx(7.07) and lo == pytest.approx(125.6)
    assert os.path.getmtime(n) == 1_790_000_000
    assert vier(rechtop(n)) == "BR" + "witG"


def test_niet_dubbel_gedraaid(cfg):
    p = foto(cfg, stand=6)
    voor = rechtop(p)
    bw.opslaan(cfg, p, {"belichting": 0.2}, cfg["log"])
    assert stand(p) == 1 and rechtop(p).size == voor.size and vier(rechtop(p)) == vier(voor)


def test_kleurprofiel_naar_srgb(tmp_path):
    lab = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    # profiel met verwisselde rood/blauw-kleurpunten: zonder omzetting zou rood gewoon rood blijven
    b = bytearray(lab)
    tags = {bytes(b[132 + i * 12:136 + i * 12]): 132 + i * 12 for i in range(int.from_bytes(b[128:132], "big"))}
    r, bl = tags[b"rXYZ"], tags[b"bXYZ"]
    b[r + 4:r + 12], b[bl + 4:bl + 12] = b[bl + 4:bl + 12], b[r + 4:r + 12]
    p, uit = str(tmp_path / "p.png"), str(tmp_path / "u.png")
    Image.new("RGB", (50, 50), (220, 20, 20)).save(p, icc_profile=bytes(b))
    render.render_foto(p, uit, vol(belichting=0.001))
    with Image.open(uit) as im:
        assert kleur(im.convert("RGB").getpixel((25, 25))) == "B" and "icc_profile" not in im.info


def test_png_houdt_alfa_en_rechtzetten_zonder_zwarte_hoeken(tmp_path):
    p, uit = str(tmp_path / "p.png"), str(tmp_path / "u.png")
    Image.new("RGBA", (300, 200), (255, 255, 255, 77)).save(p)
    render.render_foto(p, uit, vol(contrast=0.1))
    assert Image.open(uit).getpixel((5, 5))[3] == 77
    for maat in ((300, 200), (200, 300), (250, 250)):
        for hoek in (10, -3, 45):
            Image.new("RGB", maat, "white").save(p)
            render.render_foto(p, uit, vol(hoek=hoek))
            assert np.asarray(Image.open(uit)).min() == 255


def test_hoek_positief_is_rechtsom(tmp_path):
    im = Image.new("RGB", (301, 301), "black"); ImageDraw.Draw(im).rectangle((140, 20, 160, 60), fill="white")     # streep op 12 uur
    p, uit = str(tmp_path / "p.png"), str(tmp_path / "u.png"); im.save(p)
    render.render_foto(p, uit, vol(hoek=30, uitsnede={"x": 0, "y": 0, "w": 0.999, "h": 1}))
    a = np.asarray(Image.open(uit).convert("L"))
    assert np.nonzero(a > 128)[1].mean() > 170                             # nu rechts van het midden


def test_uitsnede_en_miniatuur_weg(cfg):
    p = foto(cfg)
    klein = os.path.join(cfg["werkmap"], "t.jpg"); Image.new("RGB", (80, 60), "red").save(klein)
    testdata.exif(p, f"-ThumbnailImage<={klein}")
    bw.opslaan(cfg, p, {"uitsnede": {"x": 0.5, "y": 0, "w": 0.5, "h": 0.5}}, cfg["log"])
    assert rechtop(p).size == (200, 150) and kleur(rechtop(p).getpixel((100, 70))) == "G"
    assert subprocess.run([cfg["exiftool"], "-b", "-ThumbnailImage", p], capture_output=True).stdout == b""


def boven(p, cfg):
    f = os.path.join(cfg["werkmap"], "b.png"); ff("-i", p, "-frames:v", "1", f)
    im = Image.open(f).convert("RGB")
    return im.size, kleur(im.getpixel((im.width // 2, 5))), kleur(im.getpixel((5, im.height // 2)))


def test_video_rechtsom_en_optellen(cfg, tmp_path):
    p = film(cfg, sec=2)
    uit, uit2 = str(tmp_path / "1.mp4"), str(tmp_path / "2.mp4")
    render.render_video(p, uit, {**render.NEUTRAAL_VIDEO, "draai": 90})
    assert boven(uit, cfg) == ((240, 320), "R", "B") or boven(uit, cfg)[:2] == ((240, 320), "R")
    render.render_video(uit, uit2, {**render.NEUTRAAL_VIDEO, "draai": 90})
    assert boven(uit2, cfg)[0] == (320, 240) and boven(uit2, cfg)[2] == "B"      # 180: blauw nu links


def test_knippunt_inkorten_stil_en_gegevens(cfg):
    p = film(cfg)
    assert render.knippunt(p, 5.3) == 4.0 and render.knippunt(p, 0) == 0
    bw.opslaan(cfg, p, {"van": 5.3, "tot": 8, "stil": True, "draai": 90}, cfg["log"])
    assert duur(p) == pytest.approx(4, abs=0.2) and "Audio:" not in kijken._info(p) and boven(p, cfg)[:2] == ((240, 320), "R")
    d, (la, lo) = meta(cfg, p)
    assert d.startswith("2026:09:14 00:30:00") and la == pytest.approx(7.07) and os.path.getmtime(p) == 1_790_000_000
    with pytest.raises((ValueError, RuntimeError)):
        bw.opslaan(cfg, p, {"van": 60}, cfg["log"])
    bw.opslaan(cfg, p, {"van": 1}, cfg["log"])                             # opnieuw vanaf het origineel, met geluid
    assert duur(p) == pytest.approx(10, abs=0.2) and "Audio:" in kijken._info(p)


# ---- veilig opslaan ----

def test_opslaan_en_ctrl_z(cfg):
    p = foto(cfg); voor = media.sha(p)
    bw.opslaan(cfg, p, {"belichting": 0.5}, cfg["log"])
    kopie = os.path.join(cfg["quarantaine"], "Bewerkt-origineel", "2026", "a.jpg")
    assert media.sha(p) != voor and media.sha(kopie) == voor
    assert bb.ongedaan(cfg, cfg["log"]) == {"teruggezet": 1, "overgeslagen": 0}
    assert media.sha(p) == voor and bw.huidig(cfg, p)["kan_terug"] is False
    assert os.path.exists(kopie) and os.path.exists(os.path.join(cfg["quarantaine"], "Ongedaan bewerkt", "2026", "a.jpg"))
    assert [f for f in os.listdir(os.path.dirname(p))] == ["a.jpg"]         # geen .part-restjes


def test_twee_keer_bewerken_vanaf_origineel(cfg):
    p = foto(cfg, "2026/a.png")
    kaal = os.path.join(cfg["werkmap"], "kaal.png"); render.render_foto(p, kaal, vol(contrast=0.1))
    bw.opslaan(cfg, p, {"belichting": 2.0}, cfg["log"]); eerste = media.sha(p)
    bw.opslaan(cfg, p, {"contrast": 0.1}, cfg["log"])
    assert np.array_equal(np.asarray(Image.open(p)), np.asarray(Image.open(kaal)))
    bb.ongedaan(cfg, cfg["log"])
    assert media.sha(p) == eerste and bw.zoek(cfg, p)["recept"]["belichting"] == 2.0
    voor = lees_json(os.path.join(cfg["werkmap"], bb.BATCHES))
    bw.opslaan(cfg, p, {"belichting": 2.0}, cfg["log"])                     # zelfde recept: niets doen
    assert lees_json(os.path.join(cfg["werkmap"], bb.BATCHES)) == voor and media.sha(p) == eerste


def test_herstel_exact_origineel_en_zelf_terug_te_draaien(cfg):
    p = foto(cfg); voor = media.sha(p)
    bw.opslaan(cfg, p, {"belichting": 0.5}, cfg["log"]); bew = media.sha(p)
    bw.herstel(cfg, p, cfg["log"])
    assert media.sha(p) == voor
    bb.ongedaan(cfg, cfg["log"])
    assert media.sha(p) == bew and bw.zoek(cfg, p)["recept"]["belichting"] == 0.5


def test_heic_wordt_jpg_en_terug(cfg):
    p = foto(cfg, "2026/a.heic"); voor = media.sha(p)
    ander = foto(cfg, "2026/a.jpg", im=Image.new("RGB", (50, 50), "red")); a_sha = media.sha(ander)
    n = bw.opslaan(cfg, p, {"belichting": 0.2}, cfg["log"])["pad"]
    assert os.path.basename(n) == "a (2).jpg" and not os.path.exists(p) and media.sha(ander) == a_sha
    bb.ongedaan(cfg, cfg["log"])
    assert media.sha(p) == voor and not os.path.exists(n)
    n = bw.opslaan(cfg, p, {"belichting": 0.2}, cfg["log"])["pad"]
    assert media.sha(bw.herstel(cfg, n, cfg["log"])["pad"]) == voor and os.path.exists(p)


def test_weggegooid_tijdens_opslaan(cfg, monkeypatch):
    p = foto(cfg); echt = render.maak

    def maak(*a, **k):
        echt(*a, **k); bb.weggooien(cfg, [p], cfg["log"])
    monkeypatch.setattr(render, "maak", maak)
    with pytest.raises(RuntimeError, match="ondertussen"):
        bw.opslaan(cfg, p, {"belichting": 0.5}, cfg["log"])
    assert not os.path.exists(p) and os.path.exists(os.path.join(cfg["quarantaine"], "Weggegooid", "2026", "a.jpg"))


def test_vervangen_mislukt(cfg, monkeypatch):
    p = foto(cfg); voor = media.sha(p); echt = media.vervang
    monkeypatch.setattr(media, "vervang", lambda a, b, **k: False if b == p else echt(a, b))
    with pytest.raises(RuntimeError, match="in gebruik"):
        bw.opslaan(cfg, p, {"belichting": 0.5}, cfg["log"])
    assert media.sha(p) == voor and not lees_json(os.path.join(cfg["werkmap"], bb.BATCHES)) and bw.huidig(cfg, p)["kan_terug"] is False
    assert os.listdir(os.path.dirname(p)) == ["a.jpg"]


def test_frame_en_ctrl_z(cfg):
    p = film(cfg)
    f = bw.frame(cfg, p, 5, cfg["log"])["pad"]
    assert os.path.basename(f) == "v (beeld 0m05s).jpg" and Image.open(f).size == (320, 240)
    d, (la, _) = meta(cfg, f)
    assert d[14:19] == "30:05" and la == pytest.approx(7.07)
    bb.ongedaan(cfg, cfg["log"])
    assert not os.path.exists(f) and os.path.exists(p)


def test_quarantaine_geleegd(cfg):
    p = foto(cfg)
    bw.opslaan(cfg, p, {"belichting": 0.5}, cfg["log"])
    shutil.rmtree(cfg["quarantaine"]); os.makedirs(cfg["quarantaine"])
    h = bw.huidig(cfg, p)
    assert h["kan_terug"] is False and h["origineel_weg"] is True and h["recept"] == vol()
    with pytest.raises(ValueError, match="quarantaine"):
        bw.herstel(cfg, p, cfg["log"])
    nu = media.sha(p)
    bw.opslaan(cfg, p, {"contrast": 0.1}, cfg["log"])
    assert bw.huidig(cfg, p)["kan_terug"] and media.sha(bw.zoek(cfg, p)["origineel"]) == nu


def test_niet_bewerkbaar_en_buiten_bibliotheek(cfg, tmp_path):
    x = os.path.join(cfg["bibliotheek"], "f.mkv"); open(x, "wb").write(b"x")
    with pytest.raises(ValueError, match="type"):
        bw.zet_in_rij(cfg, x, {}, None)
    y = str(tmp_path / "b.jpg"); hoeken().save(y)
    with pytest.raises(ValueError):
        bw.opslaan(cfg, y, {"belichting": 1}, None)


# ---- wachtrij ----

def test_nieuwste_wint_en_heic_hernoemd(cfg, monkeypatch):
    p = foto(cfg, "2026/a.heic"); echt, n = render.maak, []

    def traag(*a):
        n.append(1); time.sleep(0.5); echt(*a)
    monkeypatch.setattr(render, "maak", traag)
    bw.zet_in_rij(cfg, p, {"belichting": 0.1}, cfg["log"]); time.sleep(0.2)
    for b in (0.2, 0.3, 0.4):
        bw.zet_in_rij(cfg, p, {"belichting": b}, cfg["log"])
    assert bw.huidig(cfg, p)["recept"]["belichting"] == 0.4                 # ook als het nog wacht
    assert bw.wacht_klaar(60)
    s = bw.stand()
    assert len(n) == 2 and not s["fouten"] and s["wacht"] == 0
    assert bw.zoek(cfg, bw.volg(p))["recept"]["belichting"] == 0.4 and bw.volg(p).endswith("a.jpg")


def test_ongedaan_en_weggooien_annuleren(cfg, monkeypatch):
    p, p2 = foto(cfg), foto(cfg, "2026/b.jpg"); echt = render.maak
    monkeypatch.setattr(render, "maak", lambda *a: (time.sleep(0.5), echt(*a)))
    bw.zet_in_rij(cfg, p, {"belichting": 0.1}, cfg["log"]); time.sleep(0.2)
    bw.zet_in_rij(cfg, p2, {"belichting": 0.1}, cfg["log"]); voor = media.sha(p2)
    assert bw.voor_ongedaan() == p2
    bw.zet_in_rij(cfg, p2, {"belichting": 0.1}, cfg["log"])
    bw.vrij_map(cfg, "2026")
    assert bw.stand()["wacht"] == 0 and media.sha(p2) == voor and bw.zoek(cfg, p)["recept"]


def test_fout_komt_in_stand(cfg):
    p = os.path.join(cfg["bibliotheek"], "stuk.jpg"); open(p, "wb").write(b"geen foto")
    bw.zet_in_rij(cfg, p, {"belichting": 0.1}, cfg["log"])
    assert bw.wacht_klaar(60) and bw.stand()["fouten"][-1]["pad"] == p and open(p, "rb").read() == b"geen foto"


def test_venster_sluiten_slaat_tussenstand_op(cfg):
    p = foto(cfg)
    bw._CONCEPT.update(nr=0, werk=None)
    bw.concept(cfg, p, {"contrast": 0.2}, cfg["log"], nr=5)
    bw.concept(cfg, p, {"contrast": 0.1}, cfg["log"], nr=4)               # ingehaald bericht telt niet
    assert bw.sluit_af(60) and bw.zoek(cfg, p)["recept"]["contrast"] == 0.2
    bw.concept(cfg, p, {"contrast": 0.9}, cfg["log"], nr=6)
    bw.vrij(p)                                                             # weggegooid of hersteld
    assert bw.sluit_af(60) and bw.zoek(cfg, p)["recept"]["contrast"] == 0.2
