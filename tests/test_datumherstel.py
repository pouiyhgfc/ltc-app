"""Datums herstellen (12 dec): datum in het bestand schrijven voor bestanden zonder datum erin."""
import os, threading, subprocess, json
from datetime import datetime, timezone
from PIL import Image
from kern import datumherstel as dh, media
from testdata import cfg_voor

TRIPS = [{"map": "2026/2026-12 Hongkong", "van": "2026-12-04", "tot": "2026-12-07", "tz": "Asia/Hong_Kong"}]


def _foto(p, exif_datum=None):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    Image.new("RGB", (16, 16), (200, 100, 50)).save(p, "JPEG")
    if exif_datum:
        subprocess.run(["exiftool", "-q", "-overwrite_original", f"-DateTimeOriginal={exif_datum}", p], check=True)
    os.utime(p, (1708041600, 1708041600))          # 16-02-2024: zoals na de oude back-up


def _lees(p):
    return json.loads(subprocess.run(["exiftool", "-j", "-n", "-DateTimeOriginal", "-CreateDate", "-OffsetTimeOriginal", p],
                                     capture_output=True).stdout)[0]


def test_kies_bronnen():
    t = int(datetime(2022, 7, 18, 14, 3, 9, tzinfo=timezone.utc).timestamp())      # 16:03 in Nederland (zomertijd)
    tijden = {("img-20220718-wa0005.jpg", 100): t, ("img-20220718-wa0006.jpg", 100): 1708041600}   # tweede: back-up-datum
    d, bron, _ = dh.kies("IMG-20220718-WA0005.jpg", 100, [], tijden)
    assert (d, bron) == (datetime(2022, 7, 18, 16, 3, 9), "telefoon")
    d, bron, _ = dh.kies("IMG-20220718-WA0006.jpg", 100, [], tijden)                # telefoon zegt 2024: niet gebruiken
    assert (d, bron) == (datetime(2022, 7, 18, 12, 0, 6), "naam (12:00)")
    d, bron, _ = dh.kies("IMG-20220718-WA0005.jpg", 999, [], tijden)                # andere grootte = ander bestand
    assert bron == "naam (12:00)"
    assert dh.kies("IMG_20220807_195130.jpg", 1, [], {})[:2] == (datetime(2022, 8, 7, 19, 51, 30), "naam")
    assert dh.kies("Snapchat-123.jpg", 1, [], {})[1] == "geen bron"


def test_plan_en_uitvoeren(tmp_path):
    cfg = cfg_voor(str(tmp_path))
    bib = cfg["bibliotheek"]
    wa, cam, wa2, snap, png = (os.path.join(bib, "2026", n) for n in
                               ("IMG-20261205-WA0012.jpg", "IMG_20261205_101010.jpg", "IMG-20220718-WA0005.jpg", "Snapchat-77.jpg", "IMG-20220718-WA0009.png"))
    _foto(wa); _foto(wa2); _foto(snap)
    _foto(cam, "2026:12:05 10:10:10")                                                 # heeft datum: niet aanraken
    Image.new("RGB", (8, 8)).save(png, "PNG")
    cam_voor = open(cam, "rb").read()
    t = int(datetime(2022, 7, 18, 14, 3, 9, tzinfo=timezone.utc).timestamp())
    tijden = {("img-20220718-wa0005.jpg", os.path.getsize(wa2)): t}
    plan = dh.maak_plan(cfg, TRIPS, tijden)
    s = plan["samenvatting"]
    assert s == {"al goed": 1, "uit telefoon": 1, "uit naam": 2, "uit bestandstijd (Snapchat)": 1, "geen bron": 0, "overgeslagen": 0}
    res = dh.voer_uit(cfg, TRIPS, plan, lambda *a: None, threading.Event())
    assert len(res["gedaan"]) == 4 and not res["fouten"]
    assert _lees(png)["DateTimeOriginal"].startswith("2022:07:18 12:00")                # png: datum in eXIf-blok
    assert _lees(wa)["DateTimeOriginal"] == "2026:12:05 12:00:12" and _lees(wa)["OffsetTimeOriginal"] == "+08:00"   # Hongkong-trip
    assert _lees(wa2)["DateTimeOriginal"] == "2022:07:18 16:03:09"
    assert datetime.fromtimestamp(os.path.getmtime(wa2), timezone.utc) == datetime(2022, 7, 18, 14, 3, 9, tzinfo=timezone.utc)
    assert open(cam, "rb").read() == cam_voor                                        # al goed: onaangeroerd
    kopie = os.path.join(cfg["quarantaine"], dh.BACKUP, "2026", "IMG-20261205-WA0012.jpg")
    assert os.path.exists(kopie) and "DateTimeOriginal" not in _lees(kopie)            # origineel bewaard
    assert dh.nacontrole(cfg, TRIPS, res) == []
    assert dh.maak_plan(cfg, TRIPS, {})["samenvatting"]["al goed"] == 5                # tweede keer: niets meer te doen


def test_video_utc_terug_te_lezen(tmp_path):
    cfg = cfg_voor(str(tmp_path))
    src = os.path.join(os.path.dirname(__file__), "sjabloon.mp4")
    v = os.path.join(cfg["bibliotheek"], "2026", "VID-20261205-WA0003.mp4")
    os.makedirs(os.path.dirname(v)); open(v, "wb").write(open(src, "rb").read())
    subprocess.run(["exiftool", "-q", "-overwrite_original", "-QuickTime:CreateDate=0000:00:00 00:00:00", v])
    plan = dh.maak_plan(cfg, TRIPS, {})
    assert plan["samenvatting"]["uit naam"] == 1
    res = dh.voer_uit(cfg, TRIPS, plan, lambda *a: None, threading.Event())
    assert dh.nacontrole(cfg, TRIPS, res) == []
    m = media.exif("exiftool", [v])[os.path.normcase(os.path.normpath(v))]
    assert str(m["CreateDate"]).startswith("2026:12:05 04:00:03")                     # 12:00:03 Hongkong = 04:00:03 UTC


def test_actie_met_telefoon(omgeving):
    """Via de app: telefoon aangesloten -> ontvangsttijd van hetzelfde bestand op de telefoon."""
    import time
    from conftest import telbestand
    from kern.taken import Taakbeheer
    from acties.alle import alle_acties
    ctx, d = omgeving
    p = os.path.join(ctx.cfg["bibliotheek"], "2022", "IMG-20220718-WA0005.jpg")
    _foto(p)
    t = int(datetime(2022, 7, 18, 14, 3, 9, tzinfo=timezone.utc).timestamp())
    telbestand(d, "DCIM/Camera/IMG-20220718-WA0005.jpg", open(p, "rb").read(), mtime=t)
    tb = Taakbeheer(ctx, alle_acties())
    tb.start_proef("datumherstel")
    eind = time.time() + 30
    while tb.status()["fase"] in ("controleren", "proef"):
        assert time.time() < eind
        time.sleep(0.05)
    s = tb.status()
    assert s["fase"] == "wacht", s
    assert s["samenvatting"]["uit telefoon"] == 1


def test_namen_zonder_sorteerregel():
    """15 dec: datums in namen die media.naamdatum niet kent (alleen voor Datums herstellen)."""
    assert dh.kies("20260928_181155_161.mp4", 1, [], {})[:2] == (datetime(2026, 9, 28, 18, 11, 55), "naam")
    assert dh.kies("20210730_221026.jpg", 1, [], {})[:2] == (datetime(2021, 7, 30, 22, 10, 26), "naam")
    d, bron, _ = dh.kies("1787631000423.jpg", 1, TRIPS, {})                         # LINE: ms sinds 1970, UTC
    utc = datetime.fromtimestamp(1787631000.423, timezone.utc)
    assert bron == "naam (tijdstempel)" and abs((d - utc.astimezone(dh.ZoneInfo("Europe/Amsterdam")).replace(tzinfo=None)).total_seconds()) < 1
    assert dh.kies("serverofdeen-20251125-0001.mp4", 1, [], {})[:2] == (datetime(2025, 11, 25, 12, 0, 1), "naam (12:00)")
    assert dh.kies("download.jpeg", 1, [], {})[1] == "geen bron"
    assert dh.kies("12345.jpg", 1, [], {})[1] == "geen bron"                       # kort getal: geen tijdstempel


def test_snapchat_bestandstijd_met_gps_tijdzone():
    t = datetime(2026, 12, 6, 3, 17, 23, tzinfo=timezone.utc).timestamp()
    assert dh.kies("Snapchat-1.jpg", 1, [], {}, t, "Asia/Hong_Kong")[:2] == (datetime(2026, 12, 6, 11, 17, 23), "bestandstijd (Snapchat)")
    assert dh.kies("Snapchat-1.jpg", 1, [], {}, t)[0] == datetime(2026, 12, 6, 4, 17, 23)              # geen GPS/trip: NL
    assert dh.kies("IMG-20261206-WA0001.jpg", 1, [], {}, t)[1] == "naam (12:00)"                       # bestandstijd alleen voor Snapchat
