"""23 dec: zoeken in de hele bibliotheek (plaats, datum, soort, app, toestel, map, naam)."""
import datetime, json, os, shutil
import pytest
import testdata
from testdata import plaatje, exif
from kern import media, metadata, plekken, zoeken as zk

NU = datetime.date(2026, 12, 23)


def gps(la, lo):
    return [f"-GPSLatitude={abs(la)}", f"-GPSLatitudeRef={'N' if la >= 0 else 'S'}", f"-GPSLongitude={abs(lo)}", f"-GPSLongitudeRef={'E' if lo >= 0 else 'W'}"]


FOTOS = {
    "2026/IMG_20261028_101500.jpg": gps(35.039, 135.729) + ["-Make=Google", "-Model=Pixel 9 Pro"],   # Kyoto (Kamigyo-ku)
    "2026/IMG_20261028_203000.jpg": gps(35.012, 135.768),
    "2026/IMG-20261028-WA0007.jpg": [],                                                                       # zelfde dag, geen plek
    "2026/IMG_20261103_120000.jpg": gps(35.659, 139.7005),                                                    # Shibuya, Tokio
    "2026/IMG_20261015_090000.jpg": gps(25.109, 121.845),                                                     # Jiufen
    "2026/IMG_20261016_090000.jpg": gps(22.62, 120.30),                                                       # Kaohsiung
    "2026/Snapchat-123456.jpg": ["-DateTimeOriginal=2026:10:16 23:30:00"],
    "2025/IMG_20251015_120000.jpg": gps(52.15, 4.53),                                                         # Leiden (Leiderdorp)
    "2025/3fafe123-abcd-4e5f-8a9b-cafe12345678.jpg": ["-DateTimeOriginal=2025:01:02 10:00:00"],
    "Albums/Stage foto's/IMG_20240305_080000.jpg": [],
}


@pytest.fixture(scope="module")
def basis(tmp_path_factory):
    root = tmp_path_factory.mktemp("zoek")
    cfg = testdata.cfg_voor(str(root))
    for i, (rel, tags) in enumerate(FOTOS.items()):
        p = os.path.join(cfg["bibliotheek"], *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        plaatje(i, w=200, h=150).save(p)
        if tags:
            exif(p, *tags)
    v = os.path.join(cfg["bibliotheek"], "2026", "VID_20261028_110000.mp4")
    testdata.video(v, utc="2026-10-28T02:00:00Z", gps=(35.01, 135.76))
    os.makedirs(cfg["werkmap"], exist_ok=True)
    zk.bijwerken(cfg, [])
    zk.extra(cfg, rust=False)
    return cfg


def namen(cfg, q, **k):
    r = zk.zoek(cfg, [], q, nu=NU, **k)
    return sorted(i["naam"] for d in r["dagen"] for i in d["items"]), r


def soorten(r):
    return [(t["soort"], t["label"]) for t in r["termen"]]


KYOTO = ["IMG_20261028_101500.jpg", "IMG_20261028_203000.jpg", "VID_20261028_110000.mp4"]


@pytest.mark.parametrize("q", ["kyoto", "Kioto", "KYOTO ", "foto's en video's uit kyoto"])
def test_stad_ook_als_de_foto_in_een_wijk_is(basis, q):
    assert namen(basis, q)[0] == KYOTO


def test_streek_land_en_schrijfwijzen(basis):
    assert len(namen(basis, "japan")[0]) == 4 and namen(basis, "Japan")[1]["termen"][0]["label"] == "Japan"
    assert namen(basis, "tokio")[0] == namen(basis, "tokyo")[0] == namen(basis, "shibuya")[0] == ["IMG_20261103_120000.jpg"]
    assert namen(basis, "jiufen")[0] == ["IMG_20261015_090000.jpg"]
    assert namen(basis, "leiden")[0] == namen(basis, "leiderdorp")[0] == namen(basis, "zuid-holland")[0] == ["IMG_20251015_120000.jpg"]
    assert len(namen(basis, "taiwan")[0]) == 2


def test_soort_en_datum(basis):
    assert namen(basis, "video's kyoto")[0] == ["VID_20261028_110000.mp4"]
    assert namen(basis, "kyoto zonder video")[0] == KYOTO[:2] == namen(basis, "kyoto -video")[0]
    assert namen(basis, "oktober 2025")[0] == ["IMG_20251015_120000.jpg"]
    assert namen(basis, "15 oktober")[0] == ["IMG_20251015_120000.jpg", "IMG_20261015_090000.jpg"]
    assert namen(basis, "15 oktober 2026")[0] == namen(basis, "2026-10-15")[0] == namen(basis, "15-10-2026")[0] == ["IMG_20261015_090000.jpg"]
    assert len(namen(basis, "15 tot 16 oktober 2026")[0]) == 3
    assert len(namen(basis, "2025 tot 2026 leiden")[0]) == 1
    assert namen(basis, "vorig jaar leiden")[0] == ["IMG_20251015_120000.jpg"]
    assert namen(basis, "'s avonds kyoto")[0] == ["IMG_20261028_203000.jpg"]
    assert namen(basis, "31 februari 2026")[1]["aantal"] == 0


def test_of_binnen_een_soort_en_daarbuiten(basis):
    assert len(namen(basis, "jiufen kaohsiung")[0]) == 2          # twee plaatsen die niet samen kunnen: of
    assert namen(basis, "japan tokio")[0] == ["IMG_20261103_120000.jpg"]   # overlapt: en
    assert namen(basis, "japan taiwan oktober")[1]["aantal"] == 5
    assert namen(basis, "leiden kyoto 2025")[0] == ["IMG_20251015_120000.jpg"]


def test_app_toestel_map_naam(basis):
    assert namen(basis, "whatsapp")[0] == ["IMG-20261028-WA0007.jpg"] and namen(basis, "snapchat")[0] == ["Snapchat-123456.jpg"]
    n, r = namen(basis, "pixel")
    assert n == ["IMG_20261028_101500.jpg"] and soorten(r) == [("toestel", "Pixel")]
    assert namen(basis, "stage")[0] == namen(basis, "stage foto's")[0] == ["IMG_20240305_080000.jpg"]
    assert namen(basis, "wa0007")[0] == ["IMG-20261028-WA0007.jpg"]
    assert "3fafe123-abcd-4e5f-8a9b-cafe12345678.jpg" not in namen(basis, "cafe")[0]     # letters uit een code tellen niet


def test_onbekend_woord_en_tikfout(basis):
    n, r = namen(basis, "strand kyoto")
    assert n == KYOTO and [x["woord"] for x in r["rest"]] == ["strand"]
    r = namen(basis, "strand ")[1]
    assert r["aantal"] == 0 and r["dagen"] == [] and r["rest"][0]["tip"] is None
    assert namen(basis, "kaosiung ")[1]["rest"][0]["tip"] == "Kaohsiung"
    r = namen(basis, "sun moon lake ")[1]["rest"]                       # echte plaats, maar geen foto's daar
    assert [(x["woord"], x["plaats"]) for x in r] == [("Sun Moon Lake", True)] and namen(basis, "londen ")[1]["rest"][0]["plaats"]
    assert namen(basis, "")[1]["aantal"] == 0 and namen(basis, "  de het ")[1]["aantal"] == 0


def test_afmaken_tijdens_typen(basis):
    n, r = namen(basis, "kaoh")
    assert n == ["IMG_20261016_090000.jpg"] and soorten(r) == [("plaats", "Kaohsiung")]
    assert soorten(namen(basis, "okto")[1]) == [("maand", "oktober")] and soorten(namen(basis, "whats")[1]) == [("app", "WhatsApp")]
    assert namen(basis, "kaoh ")[1]["aantal"] == 0                 # met spatie: woord is af
    r = namen(basis, "k")[1]
    assert r["aantal"] == 0


def test_kruisje_haalt_precies_dat_stuk_weg(basis):
    q = "zonder video in kyoto oktober"
    t = namen(basis, q)[1]["termen"]
    assert [q[x["van"]:x["tot"]] for x in t] == ["zonder video", "kyoto", "oktober"] and t[0]["niet"] is True


def test_zonder_locatie_en_zelfde_dagen(basis):
    assert namen(basis, "zonder locatie oktober")[0] == ["IMG-20261028-WA0007.jpg", "Snapchat-123456.jpg"]
    n, r = namen(basis, "kyoto")
    assert r["ruim"] == 1 and "IMG-20261028-WA0007.jpg" not in n
    n, r = namen(basis, "kyoto", ruim=True)
    assert "IMG-20261028-WA0007.jpg" in n and [i["naam"] for d in r["dagen"] for i in d["items"] if i.get("vermoed")] == ["IMG-20261028-WA0007.jpg"]
    assert namen(basis, "kyoto video", ruim=True)[0] == ["VID_20261028_110000.mp4"]


def test_volgorde(basis):
    def dagen(**k):
        return [d["dag"] for d in zk.zoek(basis, [], "japan taiwan", nu=NU, **k)["dagen"]]
    assert dagen() == sorted(dagen(), reverse=True) and dagen(oudste=True) == sorted(dagen())


def test_begin(basis):
    b = zk.begin(basis, [])
    assert b["totaal"] == 11 and b["zonder_locatie"] == 4 and ["Japan", 4] in b["landen"] and ["Kyoto", 3] in b["plaatsen"]
    assert b["jaren"][0][0] == "2026" and ["video's", 1] in b["soorten"] and b["bezig"] is None


def test_elke_snelkeuze_vindt_wat_erbij_staat(basis):
    b = zk.begin(basis, [])
    for groep in ("landen", "plaatsen", "jaren", "soorten", "toestellen"):
        for naam, n in b[groep]:
            r = zk.zoek(basis, [], naam + " ", nu=NU)
            assert r["aantal"] >= max(n, 1) and not r["rest"], (naam, n, r["aantal"], r["rest"])
    assert zk.zoek(basis, [], "zonder locatie ")["aantal"] == b["zonder_locatie"]


def test_nieuw_weg_en_gegevens_aanpassen(basis, tmp_path):
    cfg = testdata.cfg_voor(str(tmp_path / "k"))
    shutil.copytree(basis["bibliotheek"], cfg["bibliotheek"]); os.makedirs(cfg["werkmap"])
    zk.koppel(cfg)
    zk.bijwerken(cfg, []); zk.extra(cfg, rust=False)
    p = os.path.join(cfg["bibliotheek"], "2026", "IMG-20261028-WA0007.jpg")
    assert namen(cfg, "kuching")[1]["aantal"] == 0
    # zelf plaats en land invullen: mtime blijft gelijk, toch meteen vindbaar (na de achtergrondronde)
    st = os.stat(p)
    assert media.schrijf_tags("exiftool", p, ["-XMP:City=Kuching", "-XMP:Country=Maleisië"])[0]
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))
    zk._vergeet(p)
    zk.rijen(cfg, []); zk.extra(cfg, rust=False)
    assert namen(cfg, "kuching")[0] == namen(cfg, "maleisië")[0] == ["IMG-20261028-WA0007.jpg"]
    # weg en nieuw
    zk._ST[zk._db(cfg)]["t"] = 0
    os.replace(p, str(tmp_path / "weg.jpg"))
    assert namen(cfg, "kuching")[1]["aantal"] == 0
    zk._ST[zk._db(cfg)]["t"] = 0
    plaatje(99, w=200, h=150).save(os.path.join(cfg["bibliotheek"], "2026", "IMG_20261222_120000.jpg"))
    assert namen(cfg, "december 2026")[0] == ["IMG_20261222_120000.jpg"]


def test_veel_nieuw_gaat_op_de_achtergrond_en_kapot_bestand(basis, tmp_path, monkeypatch):
    cfg = testdata.cfg_voor(str(tmp_path / "k"))
    shutil.copytree(basis["bibliotheek"], cfg["bibliotheek"]); os.makedirs(cfg["werkmap"])
    monkeypatch.setattr(zk, "DIRECT", 3)
    r = namen(cfg, "kyoto")[1]
    assert r["aantal"] == 0 and r["bezig"] == {"klaar": 0, "totaal": 11}
    import threading
    zk.achtergrond(cfg, lambda: [], threading.Event())
    r = namen(cfg, "kyoto")[1]
    assert r["aantal"] == 3 and r["bezig"] is None
    with open(zk._db(cfg), "wb") as f:                              # kapot: opzij en opnieuw, geen fout
        f.write(b"kapot" * 1000)
    for e in ("-wal", "-shm"):
        if os.path.exists(zk._db(cfg) + e):
            os.remove(zk._db(cfg) + e)
    monkeypatch.setattr(zk, "DIRECT", 300); zk._ST[zk._db(cfg)]["t"] = 0
    assert namen(cfg, "kyoto")[1]["aantal"] == 3 and os.path.exists(zk._db(cfg) + ".kapot")


def test_schrijft_niets_in_de_bibliotheek(basis):
    voor = {p: (os.path.getsize(p), os.stat(p).st_mtime_ns) for p in media.alle_media(basis["bibliotheek"])}
    for q in ("kyoto", "japan video", "zonder locatie", "2026"):
        zk.zoek(basis, [], q, ruim=True)
    assert voor == {p: (os.path.getsize(p), os.stat(p).st_mtime_ns) for p in media.alle_media(basis["bibliotheek"])}


def test_plekken_op_zee_en_grens():
    assert plekken.bij(0.0, -30.0)["namen"] == {} and plekken.bij(25.7, 122.52)["cc"] is None
    assert plekken.bij(35.17, -2.93)["cc"] == "MA" and "taipei" in plekken.bij(25.017, 121.54)["namen"]


def test_dichtstbij_klopt_met_alles_nalopen():
    """De snelle strook geeft dezelfde stad als alle plaatsen langsgaan."""
    import numpy as np
    d = plekken._laad()
    for la, lo in ((35.039, 135.729), (51.94, 4.47), (22.28, 114.18), (21.42, 39.83), (42.51, 1.54), (-33.86, 151.2), (64.14, -21.9)):
        beste = d["klein"][int(plekken._km(d["klein_xy"], la, lo).argmin())]
        i, km = plekken._strook(d["klein_xy"], la, lo, plekken.KLEIN_KM)
        assert d["klein"][i[km.argmin()]] == beste
    assert np.all(np.diff(d["steden_xy"][:, 0]) >= 0)


def test_dagen_voor_de_kalender(basis, tmp_path):
    cfg = basis[0] if isinstance(basis, tuple) else basis
    d = zk.dagen(cfg)
    assert d["2026-10-28"] == 4 and d["2026-11-03"] == 1 and "2026-10-29" not in d
    leeg = {**cfg, "werkmap": str(tmp_path / "nieuw")}
    assert zk.dagen(leeg) == {} and not os.path.exists(leeg["werkmap"])           # kijken maakt niets aan
