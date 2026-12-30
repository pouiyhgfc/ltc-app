import os, subprocess, threading
from kern import datumcheck, dagmappen
from testdata import TRIPS, plaatje, exif

KUCHING = "2026/2026-09 Maleisië (Kuching)"


def foto(p, exifdatum=None, mtime=None):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    plaatje(hash(p) % 1000).save(p, quality=80)
    if exifdatum:
        exif(p, f"-DateTimeOriginal={exifdatum}")
    if mtime:
        os.utime(p, (mtime, mtime))


def test_categorieen(tmp_path):
    bib = tmp_path / "Fotobibliotheek"
    cfg = {"bibliotheek": str(bib), "exiftool": "exiftool", "quarantaine": str(tmp_path / "q")}
    foto(str(bib / KUCHING / "IMG_20260928_143000.jpg"), "2026:09:28 14:30:00")                # klopt
    foto(str(bib / "2025" / "IMG_20260927_101010.jpg"), "2026:09:27 10:10:10")                # auto: hoort in Kuching
    foto(str(bib / KUCHING / "IMG_20260929_120000.jpg"))                                        # auto_meta: naam heeft tijd, exif leeg
    foto(str(bib / "2026" / "IMG-20261005-WA0001.jpg"))                                       # voorstel: 4 dagen na Kuching
    foto(str(bib / KUCHING / "Gedeeld via WhatsApp" / "IMG-20261003-WA0002.jpg"))              # voorstel: datum na trip -> laatste dag
    foto(str(bib / KUCHING / "Gedeeld via WhatsApp" / "IMG-20260926-WA0003.jpg"))              # klopt
    foto(str(bib / "2026" / "onbekend.jpg"))                                                  # handmatig
    foto(str(bib / "Albums" / "Stage" / "x.jpg"))                                             # overgeslagen
    r = datumcheck.controleer(cfg, TRIPS)
    cat = {it["naam"]: it["categorie"] for it in r["items"]}
    assert cat == {"IMG_20260927_101010.jpg": "auto", "IMG_20260929_120000.jpg": "auto_meta",
                   "IMG-20261005-WA0001.jpg": "voorstel", "IMG-20261003-WA0002.jpg": "voorstel", "onbekend.jpg": "handmatig"}, cat
    assert r["samenvatting"]["klopt"] == 2
    wa = next(i for i in r["items"] if i["naam"] == "IMG-20261005-WA0001.jpg")
    assert wa["doel"].endswith(KUCHING.replace("/", os.sep)) and wa["zet_datum"] == "2026-10-01 12:00"   # 16 dec: geen WA-submap

    res = datumcheck.voer_auto_uit(cfg, r, lambda *a: None, threading.Event(), str(tmp_path / "log.tsv"))
    assert len(res["gedaan"]) == 2
    assert (bib / KUCHING / "IMG_20260927_101010.jpg").exists()
    # handmatig toewijzen met laatste tripdag
    gedaan, fouten = datumcheck.toewijzen(cfg, TRIPS, [str(bib / "2026" / "onbekend.jpg")], KUCHING, "laatste_dag", str(tmp_path / "log.tsv"))
    assert not fouten and gedaan[0].endswith(os.path.join("Maleisië (Kuching)", "onbekend.jpg"))
    out = subprocess.run(["exiftool", "-s3", "-DateTimeOriginal", gedaan[0]], capture_output=True, text=True).stdout.strip()
    assert out == "2026:10:01 12:00:00"
    r2 = datumcheck.controleer(cfg, TRIPS)
    assert r2["samenvatting"]["automatisch"] == 0


def test_dagmappen_opheffen_met_conflict(tmp_path):
    bib = tmp_path / "Fotobibliotheek"
    trip = bib / KUCHING
    foto(str(trip / "a.jpg"))
    foto(str(trip / "2026-09-27 Bako" / "a.jpg"))
    foto(str(trip / "2026-09-27 Bako" / "b.jpg"))
    foto(str(trip / "2026-09-28" / "Gedeeld via WhatsApp" / "IMG-20260928-WA0001.jpg"))
    foto(str(bib / "Albums" / "2026-01-01 feest" / "z.jpg"))
    plan = dagmappen.vind(str(bib))
    assert plan["samenvatting"] == {"dagmappen": 2, "bestanden": 3}
    dagmappen.voer_uit(plan, lambda *a: None, threading.Event(), str(tmp_path / "log.tsv"))
    assert sorted(os.listdir(trip)) == ["Gedeeld via WhatsApp", "a (2).jpg", "a.jpg", "b.jpg"]
    assert (bib / "Albums" / "2026-01-01 feest" / "z.jpg").exists()
