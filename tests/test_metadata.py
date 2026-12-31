"""17 dec: metadata aanpassen in Bibliotheek (datum/tijd/plek), proef -> uitvoeren -> Ctrl+Z."""
import json, os, shutil, subprocess
import pytest
import testdata
from kern import bibliotheek as bb, media, metadata as md

TZ_TRIPS = [{"van": "2026-09-14", "tot": "2026-09-20", "tz": "Asia/Kuching", "map": "2026/2026-09 Maleisië (Kuching)"}]


def _cfg(tmp_path):
    cfg = testdata.cfg_voor(str(tmp_path))
    for k in ("bibliotheek", "import", "twijfel", "quarantaine", "werkmap"):
        os.makedirs(cfg[k], exist_ok=True)
    return cfg, str(tmp_path / "log.tsv")


def _foto(cfg, rel, datum=None, gps=None):
    p = os.path.join(cfg["bibliotheek"], rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    testdata.plaatje(len(rel)).save(p, quality=80)
    tags = [f"-DateTimeOriginal={datum}"] if datum else []
    if gps:
        tags += [f"-GPSLatitude={gps[0]}", "-GPSLatitudeRef=N", f"-GPSLongitude={gps[1]}", "-GPSLongitudeRef=E"]
    if tags:
        testdata.exif(p, *tags)
    return p


def _video(cfg, rel):
    p = os.path.join(cfg["bibliotheek"], rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    shutil.copy(testdata.SJABLOON, p)
    testdata.exif(p, "-QuickTime:CreateDate=2026:09:16 03:00:00")       # DJI-tijd: niet te vertrouwen
    return p


def _lees(p):
    return json.loads(subprocess.run(["exiftool", "-j", "-n", "-DateTimeOriginal", "-OffsetTimeOriginal", "-GPSLatitude",
                                      "-GPSLongitude", "-XMP:City", "-XMP:Country", p], capture_output=True).stdout)[0]


def test_proef_tijd_houden_en_volgorde(tmp_path):
    cfg, _ = _cfg(tmp_path)
    a = _foto(cfg, "2026/a.jpg", "2026:09:10 08:30:00")
    b = _foto(cfg, "2026/b.jpg")                                          # geen datum
    c = _foto(cfg, "2026/c.jpg")
    plan = md.proef(cfg, TZ_TRIPS, [c, a, b], datum="2026-09-14")
    n = {i["naam"]: i for i in plan["items"]}
    assert n["a.jpg"]["oud"] == "2026-09-10 08:30" and n["a.jpg"]["nieuw"] == "2026-09-14 08:30"
    assert n["b.jpg"]["oud"] is None and n["b.jpg"]["nieuw"] == "2026-09-14 12:00"
    assert n["c.jpg"]["nieuw"] == "2026-09-14 12:01"
    assert n["a.jpg"]["tz"] == "Asia/Kuching"
    plan = md.proef(cfg, TZ_TRIPS, [a, b], datum="2026-09-14", tijd="09:00")
    assert [i["nieuw"] for i in plan["items"]] == ["2026-09-14 09:00", "2026-09-14 09:00"]
    assert [i["zet"] for i in plan["items"]] == ["2026-09-14T09:00:00", "2026-09-14T09:00:01"]


def test_weigert(tmp_path):
    cfg, _ = _cfg(tmp_path)
    a = _foto(cfg, "2026/a.jpg")
    buiten = str(tmp_path / "x.jpg"); shutil.copy(a, buiten)
    with pytest.raises(ValueError):
        md.proef(cfg, TZ_TRIPS, [a])                                      # niets te doen
    with pytest.raises(ValueError):
        md.proef(cfg, TZ_TRIPS, [buiten], datum="2026-09-14")
    with pytest.raises(ValueError):
        md.proef(cfg, TZ_TRIPS, [a], datum="14-09-2026")
    with pytest.raises(ValueError):
        md.proef(cfg, TZ_TRIPS, [a], datum="2026-09-14", tijd="25:00")


def test_uitvoeren_foto_kopie_en_ongedaan(tmp_path):
    cfg, log = _cfg(tmp_path)
    p = _foto(cfg, "2026/x/a.jpg", "2026:01:01 10:00:00", gps=(52.0, 4.0))
    origineel = open(p, "rb").read()
    plan = md.proef(cfg, TZ_TRIPS, [p], datum="2026-09-15", tijd="14:20",
                    plek={"lat": 1.55, "lon": 110.33}, plaats="Kuching", land="Maleisië")
    res = md.uitvoeren(cfg, plan, log)
    assert res["gedaan"] == 1 and res["fouten"] == []
    m = _lees(p)
    assert m["DateTimeOriginal"] == "2026:09:15 14:20:00" and m["OffsetTimeOriginal"] == "+08:00"
    assert abs(m["GPSLatitude"] - 1.55) < 1e-4 and abs(m["GPSLongitude"] - 110.33) < 1e-4    # bewust overschreven
    assert m["City"] == "Kuching" and m["Country"] == "Maleisië"
    kopie = os.path.join(cfg["quarantaine"], md.BACKUP, "2026", "x", "a.jpg")
    assert open(kopie, "rb").read() == origineel
    assert bb.ongedaan(cfg, log) == {"teruggezet": 1, "overgeslagen": 0}
    assert open(p, "rb").read() == origineel
    assert not os.path.exists(kopie)
    assert os.path.exists(os.path.join(cfg["quarantaine"], md.ONGEDAAN, "2026", "x", "a.jpg"))


def test_twee_keer_aanpassen_en_twee_keer_ongedaan(tmp_path):
    cfg, log = _cfg(tmp_path)
    p = _foto(cfg, "2026/a.jpg", "2026:01:01 10:00:00")
    origineel = open(p, "rb").read()
    md.uitvoeren(cfg, md.proef(cfg, TZ_TRIPS, [p], datum="2026-09-15"), log)
    md.uitvoeren(cfg, md.proef(cfg, TZ_TRIPS, [p], datum="2026-09-16"), log)
    assert _lees(p)["DateTimeOriginal"] == "2026:09:16 10:00:00"
    assert len(os.listdir(os.path.join(cfg["quarantaine"], md.BACKUP, "2026"))) == 2
    bb.ongedaan(cfg, log)
    assert _lees(p)["DateTimeOriginal"] == "2026:09:15 10:00:00"
    bb.ongedaan(cfg, log)
    assert open(p, "rb").read() == origineel


def test_veranderd_sinds_proef_overgeslagen(tmp_path):
    cfg, log = _cfg(tmp_path)
    p = _foto(cfg, "2026/a.jpg")
    plan = md.proef(cfg, TZ_TRIPS, [p], datum="2026-09-15")
    with open(p, "ab") as f:
        f.write(b"\0" * 10)
    res = md.uitvoeren(cfg, plan, log)
    assert res["gedaan"] == 0 and len(res["fouten"]) == 1
    assert not os.path.exists(os.path.join(cfg["quarantaine"], md.BACKUP))


def test_alleen_plek_houdt_datum(tmp_path):
    cfg, log = _cfg(tmp_path)
    p = _foto(cfg, "2026/a.jpg", "2026:03:03 11:00:00")
    plan = md.proef(cfg, TZ_TRIPS, [p], plek={"lat": 1.55, "lon": 110.33})
    assert plan["items"][0]["nieuw"] == plan["items"][0]["oud"] == "2026-03-03 11:00"
    md.uitvoeren(cfg, plan, log)
    m = _lees(p)
    assert m["DateTimeOriginal"] == "2026:03:03 11:00:00" and abs(m["GPSLatitude"] - 1.55) < 1e-4


def test_drone_video_datum_terug_te_lezen(tmp_path):
    cfg, log = _cfg(tmp_path)
    v = _video(cfg, "2026/Kopie van DJI_0001.mp4")
    m = media.exif("exiftool", [v])
    assert media.datum(v, media.meta_van(m, v), [])[0] is None          # drone: niet vertrouwd
    plan = md.proef(cfg, TZ_TRIPS, [v], datum="2026-09-14")
    assert plan["items"][0]["nieuw"] == "2026-09-14 11:00" and plan["items"][0]["tz"] == "Asia/Kuching"   # 03:00 UTC
    assert md.uitvoeren(cfg, plan, log)["gedaan"] == 1
    m = media.exif("exiftool", [v])
    d, bron = media.datum(v, media.meta_van(m, v), [])                    # geen trips nodig: offset staat erin
    assert d.strftime("%Y-%m-%d %H:%M") == "2026-09-14 11:00" and bron == "video-lokaal"


def test_drone_foto_datum_wel_vertrouwd(tmp_path):
    """Drone-foto's hebben de lokale cameratijd in EXIF (gecontroleerd op DJI_0425/0490/0503); alleen video is wereldtijd."""
    cfg, _ = _cfg(tmp_path)
    p = _foto(cfg, "2026/Kopie van DJI_0425.JPG", "2026:09:28 10:52:10")
    d, bron = media.datum(p, media.meta_van(media.exif("exiftool", [p]), p), [])
    assert d.strftime("%Y-%m-%d %H:%M") == "2026-09-28 10:52" and bron == "exif"


def test_inhoud_geeft_tijd_en_gps(tmp_path):
    cfg, _ = _cfg(tmp_path)
    _foto(cfg, "2026/a.jpg", "2026:09:15 08:05:00", gps=(1.55, 110.33))
    it = bb.inhoud(cfg, "2026", [])["dagen"][0]["items"][0]
    assert it["tijd"] == "08:05" and abs(it["gps"][0] - 1.55) < 1e-4


def test_huidig_toont_gemeenschappelijke_waarden(tmp_path):
    """19 dec: het paneel vult in wat er al in zit; verschilt het per foto, dan leeg + in 'verschilt'."""
    cfg, _ = _cfg(tmp_path)
    a = _foto(cfg, "2026/a.jpg", "2026:09:28 08:44:00", gps=(1.55, 110.33))
    b = _foto(cfg, "2026/b.jpg", "2026:09:28 10:15:00", gps=(1.55, 110.33))
    for p in (a, b):
        testdata.exif(p, "-XMP:City=Kuching", "-XMP:Country=Maleisië")
    h = md.huidig(cfg, TZ_TRIPS, [a, b])
    assert h["datum"] == "2026-09-28" and h["tijd"] is None
    assert h["plaats"] == "Kuching" and h["land"] == "Maleisië"
    assert h["gps"] == [1.55, 110.33] and h["met_gps"] == 2 and h["aantal"] == 2
    assert h["verschilt"] == ["tijd"]
    een = md.huidig(cfg, TZ_TRIPS, [a])
    assert een["tijd"] == "08:44" and een["verschilt"] == []


def test_huidig_verschillende_datums_en_leeg(tmp_path):
    cfg, _ = _cfg(tmp_path)
    a = _foto(cfg, "2026/a.jpg", "2026:09:28 08:44:00")
    b = _foto(cfg, "2026/b.jpg", "2026:10:01 09:00:00")
    h = md.huidig(cfg, TZ_TRIPS, [a, b])
    assert h["datum"] is None and h["plaats"] is None and h["land"] is None and h["gps"] is None
    assert h["met_gps"] == 0 and set(h["verschilt"]) == {"datum", "tijd"}
    with pytest.raises(ValueError):
        md.huidig(cfg, TZ_TRIPS, [os.path.join(cfg["bibliotheek"], "..", "x.jpg")])


def test_proef_maakt_plaats_en_land_netjes_en_waarschuwt(tmp_path):
    """19 dec: tikfouten in plaats/land: nette schrijfwijze en een waarschuwing met suggestie."""
    from kern import plaatsen as pl
    cfg, log = _cfg(tmp_path)
    a = _foto(cfg, "2026/a.jpg", "2026:09:28 08:44:00")
    plan = md.proef(cfg, TZ_TRIPS, [a], plaats="kuching", land="maleisië")
    assert plan["items"][0]["plaats"] == "Kuching" and plan["items"][0]["land"] == "Maleisië"
    assert plan["waarschuwingen"] == [] and "Kuching" in plan["melding"]
    md.uitvoeren(cfg, plan, log)
    assert "Kuching" in pl.bekend(cfg)["plaatsen"]
    w = md.proef(cfg, TZ_TRIPS, [a], plaats="Kuchign", land="Maleisi")["waarschuwingen"]
    assert any("Kuching" in x for x in w) and any("Maleisië" in x for x in w)


def test_proef_standaardiseert_plaats_met_land(tmp_path):
    cfg, _ = _cfg(tmp_path)
    a = _foto(cfg, "2026/a.jpg", "2026:09:28 08:44:00")
    it = md.proef(cfg, TZ_TRIPS, [a], plaats="Munich", land="Germany")["items"][0]
    assert (it["plaats"], it["land"]) == ("München", "Duitsland")


def test_getypte_plaats_geeft_punt_op_de_kaart(tmp_path):
    """31 dec: alleen foto's zonder echte locatie krijgen het midden van de plaats, gemerkt als schatting; een echt punt blijft staan."""
    from kern.locaties import SCHATTING
    cfg, log = _cfg(tmp_path)
    kaal, echt = _foto(cfg, "2026/kaal.jpg", "2026:10:01 10:00:00"), _foto(cfg, "2026/echt.jpg", "2026:10:01 11:00:00", gps=(41.15, 8.61))
    film = _video(cfg, "2026/film.mp4")
    fout = lambda p: float(media.meta_van(media.exif(cfg["exiftool"], [p]), p).get("GPSHPositioningError") or 0)
    plek = lambda p: media.gps(media.meta_van(media.exif(cfg["exiftool"], [p]), p))
    voor = open(kaal, "rb").read()
    plan = md.proef(cfg, [], [kaal, echt, film], plaats="Lisbon")
    assert plan["waarschuwingen"] == [] and "2 komen op de kaart bij Lissabon (Portugal)" in plan["melding"], plan["melding"]
    r = md.uitvoeren(cfg, plan, log); assert r["gedaan"] == 3 and "op de kaart" in r["melding"], r
    for p in (kaal, film):
        assert plek(p) == pytest.approx((38.72, -9.13), abs=.05) and fout(p) == SCHATTING
    assert plek(echt) == pytest.approx((41.15, 8.61), abs=.001) and fout(echt) == 0
    md.uitvoeren(cfg, md.proef(cfg, [], [kaal, echt], plaats="Porto", land="Portugal"), log)      # plaats verbeterd: de schatting schuift mee
    assert plek(kaal) == pytest.approx((41.15, -8.61), abs=.05) and plek(echt) == pytest.approx((41.15, 8.61), abs=.001)
    assert md.proef(cfg, [], [kaal], plaats="Porto")["items"][0]["punt"] is None                       # staat er al
    bibliotheek_terug = [bb.ongedaan(cfg, log) for _ in range(2)]; assert open(kaal, "rb").read() == voor, bibliotheek_terug


def test_plek_overnemen_gaat_voor_getypte_plaats(tmp_path):
    cfg, log = _cfg(tmp_path); a = _foto(cfg, "2026/a.jpg", "2026:10:01 10:00:00")
    md.uitvoeren(cfg, md.proef(cfg, [], [a], plek={"lat": 38.7, "lon": -9.42}, plaats="Lissabon"), log)
    m = _lees(a); assert (m["GPSLatitude"], m["GPSLongitude"]) == pytest.approx((38.7, -9.42), abs=1e-4)


def test_geen_punt_bij_twijfel(tmp_path):
    """Onbekende plaats, of een plaats in een ander land dan er bij de foto staat: liever geen punt dan een verkeerd punt."""
    cfg, _ = _cfg(tmp_path); a = _foto(cfg, "2026/a.jpg", "2026:10:01 10:00:00")
    for vraag in ({"plaats": "Qwertydorp"}, {"plaats": "Lissabon", "land": "Japan"}, {"plaats": "Lissabon", "land_nu": "Japan"}, {"land": "Portugal"}):
        plan = md.proef(cfg, [], [a], **vraag); assert not plan["items"][0].get("punt"), vraag
    es = md.proef(cfg, [], [a], plaats="Valencia", land_nu="Spanje")["items"][0]                     # land dat al in de foto staat telt mee
    assert es["punt"] == pytest.approx((39.47, -0.38), abs=.05) and es["land"] == ""


def test_aangepast_bestand_houdt_nooit_dezelfde_grootte(tmp_path):
    """Naar telefoon vergelijkt op naam en grootte; even groot = de telefoon houdt de oude plek."""
    cfg, log = _cfg(tmp_path); a, b = _foto(cfg, "2026/a.jpg", "2026:10:01 10:00:00"), _video(cfg, "2026/b.mp4")
    beeld = subprocess.run(["exiftool", "-ImageDataHash", "-s3", a], capture_output=True).stdout
    for p in (a, b):
        maten = [os.path.getsize(p)]
        for plaats in ("Porto", "Wenen", "Tokio", "Dakar"):
            md.uitvoeren(cfg, md.proef(cfg, [], [p], plaats=plaats), log); maten.append(os.path.getsize(p))
            assert media.gps(media.meta_van(media.exif(cfg["exiftool"], [p]), p))[0] is not None
        assert all(x != y for x, y in zip(maten, maten[1:])), maten
    assert _lees(a)["City"] == "Dakar" and subprocess.run(["exiftool", "-ImageDataHash", "-s3", a], capture_output=True).stdout == beeld
    assert sorted(os.listdir(os.path.dirname(a))) == ["a.jpg", "b.mp4"]                                 # geen restjes
    c = _foto(cfg, "2026/c.jpg", "2026:10:01 10:00:00"); n = os.path.getsize(c)                        # alleen een andere datum
    md.uitvoeren(cfg, md.proef(cfg, [], [c], datum="2026-10-02"), log); assert os.path.getsize(c) != n
    n = os.path.getsize(c); md.uitvoeren(cfg, md.proef(cfg, [], [c], datum="2026-10-03"), log); assert os.path.getsize(c) != n
