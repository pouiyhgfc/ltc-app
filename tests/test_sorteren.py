import os, threading, pytest
import testdata
from kern import sorteren


@pytest.fixture(scope="module")
def omgeving(tmp_path_factory):
    root = str(tmp_path_factory.mktemp("sort"))
    V = testdata.maak(root)
    cfg = testdata.cfg_voor(root)
    os.makedirs(cfg["werkmap"], exist_ok=True)
    return root, cfg, V


def test_plan_klopt_met_verwachting_zonder_dagmappen(omgeving):
    root, cfg, V = omgeving
    plan = sorteren.maak_plan(cfg, testdata.TRIPS)
    fout = []
    for it in plan["items"]:
        v = V[it["naam"]]
        if it["uitkomst"] not in v[0].split("|"):
            fout.append((it["naam"], it["uitkomst"], it["reden"]))
            continue
        if it["uitkomst"] == "sorteer" and v[0] == "sorteer":
            rel = os.path.relpath(it["doel"], cfg["bibliotheek"]).replace("\\", "/")
            if rel != v[1] or (len(v) > 2 and v[2].startswith("20") and not it["datum"].startswith(v[2])):
                fout.append((it["naam"], rel, it["datum"], v))
    assert not fout, fout


def test_uitvoeren_niets_kwijt_en_nacontrole_schoon(omgeving):
    root, cfg, V = omgeving
    plan = sorteren.maak_plan(cfg, testdata.TRIPS)
    from kern import datumherstel
    kopieen = os.path.join(cfg["quarantaine"], datumherstel.BACKUP)
    tel = lambda: sum(len([x for x in f if not x.endswith((".json", ".tsv"))]) for d, _, f in os.walk(root) if not d.startswith(kopieen))
    voor = tel()
    res = sorteren.voer_uit(cfg, plan, lambda *a: None, threading.Event(), os.path.join(root, "log.tsv"))
    assert sorteren.nacontrole(cfg, plan, res) == []
    assert tel() == voor                                                  # niets kwijt, niets dubbel in de bibliotheek
    n_kopie = sum(len(f) for _, _, f in os.walk(kopieen))
    assert res["datums"] == plan["samenvatting"]["datum erin zetten"] and not res["fouten"]
    assert n_kopie == sum(1 for i in plan["items"] if i.get("zet_datum") or i.get("geo"))        # 31 dec: ook vóór een geschatte plek eerst een kopie
    assert not os.listdir(cfg["import"])


def test_bijna_dubbel_met_ver_uiteenliggende_datum_is_twijfel(tmp_path):
    """11 dec: mistige Macau-foto werd 'bijna dezelfde' als een Portugal-foto van 2 jaar eerder -> nooit automatisch dubbel."""
    from datetime import datetime
    from PIL import Image, ImageDraw
    from kern import sorteren, media
    im = Image.new("RGB", (200, 150), (120, 160, 200)); ImageDraw.Draw(im).rectangle([20, 20, 120, 100], fill=(30, 90, 40))
    a, b = str(tmp_path / "nieuw.jpg"), str(tmp_path / "bib.jpg")
    im.save(a, quality=95); im.save(b, quality=60)                      # zelfde beeld, andere compressie
    h, br = media.dhash(b)
    libdh = [(h, br, b)]
    datums = {a: datetime(2026, 12, 6), b: datetime(2024, 11, 22)}
    r = sorteren._dubbel(a, "sha-a", {}, {}, libdh, str(tmp_path), datum_van=datums.get)
    assert r["uitkomst"] == "twijfel" and "datum" in r["reden"]
    datums[b] = datetime(2026, 12, 5)                                  # binnen 2 dagen: wel dubbel
    r = sorteren._dubbel(a, "sha-a", {}, {}, libdh, str(tmp_path), datum_van=datums.get)
    assert r["uitkomst"] == "quarantaine"


def test_whatsapp_kopie_dagen_later_blijft_dubbel(tmp_path):
    from datetime import datetime
    from PIL import Image
    from kern import sorteren, media
    im = Image.new("RGB", (200, 150), (200, 120, 60))
    a, b = str(tmp_path / "IMG-20260929-WA0078.jpg"), str(tmp_path / "IMG_20260926_101500.jpg")
    im.save(a, quality=50); im.save(b, quality=95)
    h, br = media.dhash(b)
    r = sorteren._dubbel(a, "x", {}, {}, [(h, br, b)], str(tmp_path),
                         datum_van={a: datetime(2026, 9, 29), b: datetime(2026, 9, 26)}.get)
    assert r["uitkomst"] == "quarantaine"


def test_whatsapp_zonder_trip_los_in_jaarmap(tmp_path):
    """12 dec: alles los in de jaarmap, ook WhatsApp (geen aparte WhatsApp-map)."""
    import os
    from datetime import datetime
    from kern.sorteren import doelmap
    bib = str(tmp_path)
    assert doelmap(bib, None, "IMG-20250301-WA0001.jpg", datetime(2025, 3, 1)) == os.path.join(bib, "2025")
    assert doelmap(bib, None, "IMG_20250301_120000.jpg", datetime(2025, 3, 1)) == os.path.join(bib, "2025")


def test_alles_in_jaarmappen(tmp_path):
    """Plat maken: submappen van jaren naar de jaarmap; Albums blijft; lege mappen weg; systeembestand houdt map vast."""
    import os, threading
    from kern import dagmappen
    bib = tmp_path / "bib"
    for rel in ["2022/2022-07 Oostenrijk/a.jpg", "2022/2022-07 Oostenrijk/2022-07-18/b.jpg", "2022/los.jpg",
                "2026/2026-08 Singapore verblijf/2026-09-19 Sentosa/c.mp4", "2026/Oud/d.jpg", "2026/Oud/Thumbs.db",
                "Albums/Stage/e.jpg"]:
        p = bib / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(rel.encode())
    plan = dagmappen.vind_plat(str(bib))
    assert plan["samenvatting"] == {"mappen": 3, "bestanden": 4}
    res = dagmappen.voer_uit(plan, lambda *a: None, threading.Event(), str(tmp_path / "log.tsv"))
    assert sorted(os.listdir(bib / "2022")) == ["a.jpg", "b.jpg", "los.jpg"]
    assert sorted(os.listdir(bib / "2026")) == ["Oud", "c.mp4", "d.jpg"]      # Oud blijft door Thumbs.db
    assert (bib / "Albums/Stage/e.jpg").exists()
    assert res["mappen_over"] == [str(bib / "2026" / "Oud")]
    assert len(open(tmp_path / "log.tsv", encoding="utf-8").read().strip().splitlines()) == 4   # logboek voor terugdraaien
    assert dagmappen.vind_plat(str(bib))["samenvatting"]["bestanden"] == 0


def test_indeling_jaar_sorteert_in_eigen_trips(tmp_path):
    """16 dec: de lijst in het Trips-scherm is van jezelf; Sorteren zet nieuwe foto's ook bij 'jaar' in die trips."""
    import json
    from app import App
    cfgp = tmp_path / "config.json"
    (tmp_path / "trips.json").write_text(json.dumps([{"map": "2025/2025-05 Portugal", "van": "2025-05-01", "tot": "2025-05-10"}]))
    from kern.config import laad_config
    cfgp.write_text(json.dumps({"werkmap": str(tmp_path / "w"), "indeling": "jaar"}))
    app = App(laad_config(str(cfgp)))
    assert app.ctx.sorteer_trips() == app.ctx.trips() and len(app.ctx.trips()) == 1


def test_sorteren_zet_meteen_de_datum_erin(tmp_path):
    """15 dec: Datums herstellen hoort bij Sorteren. De proef laat zien welke bestanden een datum krijgen; Uitvoeren
    verplaatst en zet de datum (kopie eerst naar de quarantaine). Tijdzone uit de trips, ook als er niet in trips gesorteerd wordt."""
    import json, subprocess
    from PIL import Image
    from kern import datumherstel
    cfg = testdata.cfg_voor(str(tmp_path))
    for d in (cfg["bibliotheek"], cfg["import"], cfg["werkmap"]):
        os.makedirs(d, exist_ok=True)
    wa = os.path.join(cfg["import"], "IMG-20261205-WA0012.jpg")
    cam = os.path.join(cfg["import"], "IMG_20261205_101010.jpg")
    Image.new("RGB", (8, 8), (200, 10, 10)).save(wa)
    Image.new("RGB", (8, 8), (10, 200, 10)).save(cam)
    subprocess.run(["exiftool", "-q", "-overwrite_original", "-DateTimeOriginal=2026:12:05 10:10:10", cam])
    plan = sorteren.maak_plan(cfg, [], tz_trips=testdata.TRIPS)                 # indeling jaar: geen sorteertrips
    it = {i["naam"]: i for i in plan["items"]}
    assert it["IMG-20261205-WA0012.jpg"]["zet_datum"] == "2026-12-05 12:00:12"
    assert it["IMG-20261205-WA0012.jpg"]["tz"] == "Asia/Singapore"                 # Singapore-trip
    assert "datum wordt erin gezet" in it["IMG-20261205-WA0012.jpg"]["reden"]
    assert not it["IMG_20261205_101010.jpg"].get("zet_datum")                    # heeft al een datum: niet aanraken
    assert plan["samenvatting"]["datum erin zetten"] == 1
    res = sorteren.voer_uit(cfg, plan, lambda *a: None, threading.Event(), str(tmp_path / "log.tsv"))
    assert sorteren.nacontrole(cfg, plan, res) == []
    dst = os.path.join(cfg["bibliotheek"], "2026", "IMG-20261205-WA0012.jpg")
    m = json.loads(subprocess.run(["exiftool", "-j", "-DateTimeOriginal", "-OffsetTimeOriginal", dst], capture_output=True).stdout)[0]
    assert m["DateTimeOriginal"] == "2026:12:05 12:00:12" and m["OffsetTimeOriginal"] == "+08:00"
    kopie = os.path.join(cfg["quarantaine"], datumherstel.BACKUP, "2026", "IMG-20261205-WA0012.jpg")
    assert os.path.exists(kopie)                                                 # origineel bewaard
    assert res["datums"] == 1


def test_bibliotheekindex_herkent_verplaatste_bestanden(tmp_path):
    """15 dec: na verplaatsen (Alles in jaarmappen, Bibliotheek-scherm) hoeft de index niet alles opnieuw te lezen:
    zelfde naam + grootte + tijd = zelfde bestand, ook in een andere map."""
    from PIL import Image
    cfg = testdata.cfg_voor(str(tmp_path))
    bib = cfg["bibliotheek"]
    os.makedirs(os.path.join(bib, "2026", "2026-08 Noorwegen"), exist_ok=True); os.makedirs(cfg["werkmap"])
    for i in range(3):
        Image.new("RGB", (8, 8), (i * 80, 0, 0)).save(os.path.join(bib, "2026", "2026-08 Noorwegen", f"f{i}.jpg"))
    idx, gelezen = sorteren.bib_index(cfg)
    assert gelezen == 3
    for i in range(3):                                                    # plat maken: naar de jaarmap
        os.rename(os.path.join(bib, "2026", "2026-08 Noorwegen", f"f{i}.jpg"), os.path.join(bib, "2026", f"f{i}.jpg"))
    idx2, gelezen = sorteren.bib_index(cfg)
    assert gelezen == 0 and sorted(idx2.values()) == sorted(idx.values())
    assert all(k.startswith("2026" + os.sep + "f") or k.startswith("2026/f") for k in idx2)


def test_bibliotheekindex_bewaart_tussendoor(tmp_path, monkeypatch):
    """Een onderbroken eerste keer (venster dicht) begint niet weer bij nul."""
    from PIL import Image
    import json, pytest
    cfg = testdata.cfg_voor(str(tmp_path))
    os.makedirs(os.path.join(cfg["bibliotheek"], "2026")); os.makedirs(cfg["werkmap"])
    for i in range(5):
        Image.new("RGB", (8, 8), (i * 50, 0, 0)).save(os.path.join(cfg["bibliotheek"], "2026", f"f{i}.jpg"))
    monkeypatch.setattr(sorteren, "BEWAAR_ELKE", 2)
    echt, n = sorteren.media.sha, [0]
    def breekt(p):
        n[0] += 1
        if n[0] == 4:
            raise KeyboardInterrupt
        return echt(p)
    monkeypatch.setattr(sorteren.media, "sha", breekt)
    with pytest.raises(KeyboardInterrupt):
        sorteren.bib_index(cfg)
    monkeypatch.setattr(sorteren.media, "sha", echt)
    assert len(json.load(open(os.path.join(cfg["werkmap"], "sorteer_cache.json")))) >= 2
    assert sorteren.bib_index(cfg)[1] <= 3
