"""Locaties aanvullen (15 dec): Snapchat-bestanden zonder GPS krijgen een plek uit de export of van een foto ernaast."""
import json, os, random, subprocess, threading, zipfile
from datetime import datetime, timezone
from PIL import Image
from kern import locaties as lo, media
from testdata import cfg_voor

MACAU = (22.1987, 113.5439)
TPE = (25.0330, 121.5654)


def _beeld(p, zaad):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    r = random.Random(zaad)
    im = Image.new("RGB", (64, 64))
    im.putdata([(r.randrange(256),) * 3 for _ in range(64 * 64)])
    im = im.resize((256, 256))
    im.save(p, "JPEG", quality=95)


def _exif(p, *tags):
    subprocess.run(["exiftool", "-q", "-overwrite_original", *tags, p], check=True)


def _mtime(p, d):
    t = d.timestamp()
    os.utime(p, (t, t))


def _lees(p):
    return json.loads(subprocess.run(["exiftool", "-j", "-n", "-GPSLatitude", "-GPSLongitude", "-GPSHPositioningError", p],
                                     capture_output=True).stdout)[0]


def _export(zpad, bron_jpg, utc, latlon):
    regels = {"Saved Media": [{"Date": f"{utc:%Y-%m-%d %H:%M:%S} UTC", "Media Type": "Image",
                               "Location": f"Latitude, Longitude: {latlon[0]}, {latlon[1]}", "Download Link": "", "Media Download Url": ""},
                              {"Date": "2026-12-06 20:00:00 UTC", "Media Type": "Video",           # zonder bestand: telt niet
                               "Location": "Latitude, Longitude: 1.0, 2.0", "Download Link": "", "Media Download Url": ""}]}
    with zipfile.ZipFile(zpad, "w") as z:
        z.writestr("json/memories_history.json", json.dumps(regels))
        info = zipfile.ZipInfo(f"memories/{utc:%Y-%m-%d}_abc-main.jpg", date_time=utc.timetuple()[:6])
        z.writestr(info, open(bron_jpg, "rb").read())
        z.writestr("memories/memories.html", "<html></html>")


def test_lees_export_koppelt_op_tijd(tmp_path):
    jpg = str(tmp_path / "a.jpg"); _beeld(jpg, 1)
    utc = datetime(2026, 12, 6, 3, 17, 22, tzinfo=timezone.utc)
    _export(str(tmp_path / "mydata.zip"), jpg, utc, MACAU)
    ex = lo.lees_export(str(tmp_path / "mydata.zip"))
    assert len(ex) == 1 and (ex[0]["lat"], ex[0]["lon"]) == MACAU and ex[0]["utc"] == utc


def test_plan_uitvoeren_nacontrole(tmp_path):
    cfg = cfg_voor(str(tmp_path))
    bib = cfg["bibliotheek"]
    j = lambda n: os.path.join(bib, "2026", n)
    t0 = datetime(2026, 12, 6, 3, 0, 0, tzinfo=timezone.utc)
    # camerafoto met echte GPS (Taipei, 11:00 lokale tijd = 03:00 UTC)
    _beeld(j("IMG_20261206_110000.jpg"), 2)
    _exif(j("IMG_20261206_110000.jpg"), "-DateTimeOriginal=2026:12:06 11:00:00", f"-GPSLatitude={TPE[0]}", "-GPSLatitudeRef=N",
          f"-GPSLongitude={TPE[1]}", "-GPSLongitudeRef=E")
    # snap die in de export zit (zelfde beeld) -> Macau-plek uit de export
    _beeld(j("Snapchat-111.jpg"), 3); _mtime(j("Snapchat-111.jpg"), t0.replace(hour=5))
    _beeld(str(tmp_path / "exp.jpg"), 3)
    os.makedirs(os.path.join(cfg["werkmap"], "snapchat-export"))
    zpad = os.path.join(cfg["werkmap"], "snapchat-export", "mydata_1.zip")
    _export(zpad, str(tmp_path / "exp.jpg"), t0.replace(hour=5), MACAU)
    # snap 6 uur na de camerafoto, niet in de export -> plek van de camerafoto (geschat)
    _beeld(j("Snapchat-222.jpg"), 4); _mtime(j("Snapchat-222.jpg"), t0.replace(hour=9))
    # snap 3 dagen later -> geen bron
    _beeld(j("Snapchat-333.jpg"), 5); _mtime(j("Snapchat-333.jpg"), datetime(2026, 12, 9, 12, tzinfo=timezone.utc))
    # snap die al een plek heeft, en een WhatsApp-foto zonder plek: blijven
    _beeld(j("Snapchat-444.jpg"), 6); _exif(j("Snapchat-444.jpg"), "-GPSLatitude=1", "-GPSLatitudeRef=N", "-GPSLongitude=2", "-GPSLongitudeRef=E")
    _beeld(j("IMG-20261206-WA0001.jpg"), 7); _mtime(j("IMG-20261206-WA0001.jpg"), t0)
    wa_voor = open(j("IMG-20261206-WA0001.jpg"), "rb").read()

    plan = lo.maak_plan(cfg, [], [zpad])
    assert plan["samenvatting"] == {"al goed": 1, "uit Snapchat-export": 1, "van foto ernaast": 1, "geen bron": 1, "overgeslagen": 0}
    per = {i["naam"]: i for i in plan["items"]}
    assert set(per) == {"Snapchat-111.jpg", "Snapchat-222.jpg", "Snapchat-333.jpg"}       # WhatsApp is geen kandidaat
    assert "6,0 uur ervoor" in per["Snapchat-222.jpg"]["reden"] and "IMG_20261206_110000.jpg" in per["Snapchat-222.jpg"]["reden"]

    mt = os.path.getmtime(j("Snapchat-222.jpg"))
    res = lo.voer_uit(cfg, plan, lambda *a: None, threading.Event())
    assert len(res["gedaan"]) == 2 and not res["fouten"]
    a, b = _lees(j("Snapchat-111.jpg")), _lees(j("Snapchat-222.jpg"))
    assert abs(a["GPSLatitude"] - MACAU[0]) < 1e-5 and abs(a["GPSLongitude"] - MACAU[1]) < 1e-5 and "GPSHPositioningError" not in a     # precies
    assert abs(b["GPSLatitude"] - TPE[0]) < 1e-5 and abs(b["GPSLongitude"] - TPE[1]) < 1e-5 and b["GPSHPositioningError"] == lo.SCHATTING
    assert os.path.getmtime(j("Snapchat-222.jpg")) == mt                    # bestandstijd (= opnametijd) blijft
    assert open(j("IMG-20261206-WA0001.jpg"), "rb").read() == wa_voor
    kopie = os.path.join(cfg["quarantaine"], lo.BACKUP, "2026", "Snapchat-222.jpg")
    assert os.path.exists(kopie) and "GPSLatitude" not in _lees(kopie)
    assert lo.nacontrole(cfg, res) == []

    # tweede ronde: niets meer te doen; een geschatte plek is nooit bron voor een volgende schatting
    _beeld(j("Snapchat-555.jpg"), 8); _mtime(j("Snapchat-555.jpg"), t0.replace(hour=9, minute=30))
    os.remove(os.path.join(bib, "2026", "IMG_20261206_110000.jpg"))
    plan2 = lo.maak_plan(cfg, [], [zpad])
    per2 = {i["naam"]: i for i in plan2["items"]}
    assert set(per2) == {"Snapchat-333.jpg", "Snapchat-555.jpg"}
    # 222 (geschat, 30 min ervoor) telt niet; 111 (precies uit de export, 4,5 uur ervoor) wel
    assert per2["Snapchat-555.jpg"]["bron"] == "foto ernaast" and "Snapchat-111.jpg (4,5 uur ervoor)" in per2["Snapchat-555.jpg"]["reden"]


def test_geschatte_video_is_geen_bron(tmp_path):
    """15 dec, fout uit de praktijk: een video met een geschatte plek werd bron voor 50 andere snaps (tot 17 uur verderop).
    Nu: XMP-markering in de video én het register; een geschatte plek is nooit bron."""
    import shutil
    cfg = cfg_voor(str(tmp_path))
    j = lambda n: os.path.join(cfg["bibliotheek"], "2026", n)
    t0 = datetime(2026, 12, 6, 3, 0, 0, tzinfo=timezone.utc)
    _beeld(j("IMG_20261206_110000.jpg"), 2)
    _exif(j("IMG_20261206_110000.jpg"), "-DateTimeOriginal=2026:12:06 11:00:00", f"-GPSLatitude={TPE[0]}", "-GPSLatitudeRef=N",
          f"-GPSLongitude={TPE[1]}", "-GPSLongitudeRef=E")
    shutil.copy(os.path.join(os.path.dirname(__file__), "sjabloon.mp4"), j("Snapchat-900.mp4"))
    _mtime(j("Snapchat-900.mp4"), t0.replace(hour=4))                       # 1 uur na de camerafoto
    plan = lo.maak_plan(cfg, [], [])
    assert {i["naam"]: i["bron"] for i in plan["items"]} == {"Snapchat-900.mp4": "foto ernaast"}
    res = lo.voer_uit(cfg, plan, lambda *a: None, threading.Event())
    assert not res["fouten"] and lo.nacontrole(cfg, res) == []
    assert _lees(j("Snapchat-900.mp4")).get("GPSHPositioningError") == lo.SCHATTING           # markering in de video
    assert "Snapchat-900.mp4" in lo.geschat_register(cfg)                                    # en in het register
    # nieuwe snap vlak bij de video, ver (>1 dag) van de camerafoto: de video mag geen bron zijn
    _beeld(j("Snapchat-901.jpg"), 9); _mtime(j("Snapchat-901.jpg"), datetime(2026, 12, 7, 6, tzinfo=timezone.utc))
    _mtime(j("Snapchat-900.mp4"), datetime(2026, 12, 7, 5, tzinfo=timezone.utc))
    per = {i["naam"]: i for i in lo.maak_plan(cfg, [], [])["items"]}
    assert per["Snapchat-901.jpg"]["bron"] == "geen bron"


def test_register_leest_eerdere_rondes(tmp_path):
    from kern.bestanden import schrijf_json_atomair
    cfg = cfg_voor(str(tmp_path))
    os.makedirs(os.path.join(cfg["werkmap"], "taken"))
    schrijf_json_atomair(os.path.join(cfg["werkmap"], "taken", "oud.json"), {"actie": "locaties", "fase": "klaar", "items": str([
        {"naam": "Snapchat-1.mp4", "bron": "foto ernaast", "uitkomst": "plek zetten"},
        {"naam": "Snapchat-2.jpg", "bron": "Snapchat-export", "uitkomst": "plek zetten"},
        {"naam": "Snapchat-3.jpg", "bron": "geen bron", "uitkomst": "geen bron"}])})
    assert lo.geschat_register(cfg) == {"Snapchat-1.mp4"}
