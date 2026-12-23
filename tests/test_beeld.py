"""23 dec: zoeken op wat er op de foto staat en op tekst en getallen erin."""
import json, os, shutil, sqlite3, subprocess, sys, threading, time
import numpy as np
import pytest
import testdata
from test_zoeken import basis, namen, soorten, NU          # noqa: F401  (zelfde testbibliotheek)
from kern import beeld, beeld_werker, zoeken as zk

ASSEN = {"strand": 0, "hond": 1, "honden": 1, "kat": 2, "mensen": 3, "rode auto": 4, "strand hond": 0}
KYOTO1, KYOTO2, VIDEO = "IMG_20261028_101500.jpg", "IMG_20261028_203000.jpg", "VID_20261028_110000.mp4"
JIUFEN, WA, ROTTERDAM = "IMG_20261015_090000.jpg", "IMG-20261028-WA0007.jpg", "IMG_20251015_120000.jpg"
ZIET = {KYOTO1: [(None, {0: .14, 3: .12})], JIUFEN: [(None, {0: .12})], ROTTERDAM: [(None, {0: .08})], WA: [(None, {0: .11, 1: .13})],
        VIDEO: [(2.0, {2: .05}), (6.0, {2: .13, 0: .11})]}
TEKST = {KYOTO2: "Totaal € 12,50\nTafel 15", JIUFEN: "九份老街\nTrein 2580", ROTTERDAM: "BOARDING PASS\nROTTERDAM 2026\nstrandweg", WA: "bon 125809"}


@pytest.fixture()
def ziend(basis, monkeypatch):
    st = zk.rijen(basis, [])
    sl = {r.naam: r.sleutel for r in st["rijen"]}
    c = beeld_werker.maak_db(beeld._db(basis))
    with c:
        c.execute("DELETE FROM beeld"); c.execute("DELETE FROM tekst")
        for n, momenten in ZIET.items():
            for sec, w in momenten:
                v = np.zeros(768, "f2")
                for a, x in w.items():
                    v[a] = x
                c.execute("INSERT INTO beeld VALUES(?,?,?)", (sl[n], sec, v.tobytes()))
        c.executemany("INSERT INTO tekst VALUES(?,?)", [(sl[n], t) for n, t in TEKST.items()])
    c.close()
    beeld._M.clear()
    monkeypatch.setattr(beeld, "geinstalleerd", lambda cfg: True)
    monkeypatch.setattr(beeld, "voorladen", lambda cfg: None)

    def vec(cfg, q):
        v = np.zeros(768, "f4")
        if q.lower() in ASSEN:
            v[ASSEN[q.lower()]] = 1
        return v
    monkeypatch.setattr(beeld, "woordvector", vec)
    yield basis
    beeld._M.clear()


def koppen(r):
    return [(d.get("kop"), [i["naam"] for i in d["items"]]) for d in r["dagen"]]


def test_beste_eerst_en_misschien_apart(ziend):
    r = namen(ziend, "strand")[1]
    # Rotterdam: 'strand' staat in de tekst (strandweg), dus zeker; reden zichtbaar
    assert koppen(r) == [("Past goed", [KYOTO1, ROTTERDAM, JIUFEN, VIDEO, WA])] or [(k, sorted(x)) for k, x in koppen(r)] == \
        [("Past goed", sorted([KYOTO1, ROTTERDAM, JIUFEN, VIDEO, WA]))] and koppen(r)[0][1][-2:] in ([VIDEO, WA], [WA, VIDEO])
    assert soorten(r) == [("beeld", "strand")] and r["rest"] == [] and r["best"]
    d = {i["naam"]: i for x in r["dagen"] for i in x["items"]}
    assert d[ROTTERDAM]["waarom"] == "strandweg" and d[VIDEO]["sec"] == 6.0 and "waarom" not in d[KYOTO1]


def test_misschien_krijgt_een_eigen_kopje(ziend):
    c = sqlite3.connect(beeld._db(ziend))
    with c:
        c.execute("DELETE FROM tekst")
    c.close(); beeld._M.clear()
    assert [k for k, _ in koppen(namen(ziend, "strand")[1])] == ["Past goed", "Misschien"]
    assert koppen(namen(ziend, "strand")[1])[1] == ("Misschien", [ROTTERDAM])


def test_samen_met_plaats_en_datum(ziend):
    assert set(namen(ziend, "strand japan")[0]) == {KYOTO1, VIDEO}
    assert namen(ziend, "strand taiwan oktober")[0] == [JIUFEN]
    assert namen(ziend, "kat video")[0] == [VIDEO]
    n, r = namen(ziend, "strand kyoto", ruim=True)
    assert WA in n and r["ruim"] == 1


def test_volgorde_op_datum_kan_ook(ziend):
    r = zk.zoek(ziend, [], "strand", nu=NU, volgorde="oud")
    assert [d["dag"] for d in r["dagen"]] == sorted(d["dag"] for d in r["dagen"]) and "kop" not in r["dagen"][0]


def test_onbekend_blijft_eerlijk_en_afmaken_werkt_nog(ziend):
    r = namen(ziend, "qwertz ")[1]
    assert r["aantal"] == 0 and r["rest"][0]["woord"] == "qwertz"
    assert soorten(namen(ziend, "kaoh")[1]) == [("plaats", "Kaohsiung")]
    assert soorten(namen(ziend, "okto")[1]) == [("maand", "oktober")]


def test_zonder_iets_in_beeld(ziend):
    n, r = namen(ziend, "strand zonder mensen")
    assert KYOTO1 not in n and JIUFEN in n and [t["niet"] for t in r["termen"]] == [False, True]


def test_getallen(ziend):
    n, r = namen(ziend, "2580")
    assert koppen(r) == [("In de tekst op de foto", [JIUFEN, WA])] and soorten(r) == [("getal", "2580")]     # precies vóór deel
    assert r["dagen"][0]["items"][0]["waarom"] == "Trein 2580"
    assert namen(ziend, "12,50")[0] == [KYOTO2] == namen(ziend, "12.50")[0]
    n, r = namen(ziend, "15")
    assert n == [KYOTO2] and r["termen"][0]["alt"][0]["tekst"] == "dag 15"
    assert namen(ziend, "dag 15")[0] == sorted([JIUFEN, ROTTERDAM])
    r = namen(ziend, "2026")[1]                                    # jaar, met de tekst als ander voorstel
    assert soorten(r) == [("jaar", "2026")] and r["termen"][0]["alt"][0]["tekst"] == '"2026"'
    assert namen(ziend, '"2026"')[0] == [ROTTERDAM]
    r = namen(ziend, "77")[1]
    assert r["aantal"] == 0 and r["rest"][0]["getal"]
    assert namen(ziend, "trein 2580")[0] == [JIUFEN]
    assert WA in namen(ziend, "wa0007")[0]


def test_tellen_belooft_niets(ziend):
    n, r = namen(ziend, "2 honden")
    assert n == [WA] and r["rest"][0]["tel"] and soorten(r) == [("beeld", "honden")]


def test_andere_schriften_en_losse_spaties(ziend):
    assert namen(ziend, "老街")[0] == [JIUFEN] and namen(ziend, "boardingpass")[0] == [ROTTERDAM]


def test_zonder_onderdeel_werkt_zoeken_als_voorheen(basis):
    r = namen(basis, "strand kyoto")[1]
    assert r["aantal"] == 3 and r["rest"][0]["woord"] == "strand" and r["ziet"] is False and r["beeld"] is None


def test_verplaatst_bestand_hoeft_niet_opnieuw(ziend, tmp_path):
    p = os.path.join(ziend["bibliotheek"], "2026", KYOTO1)
    st = os.stat(p)
    assert beeld.sleutel(p, st.st_size, st.st_mtime) == beeld.sleutel(os.path.join("x", "2026-10 Japan", KYOTO1), st.st_size, st.st_mtime)


def test_plat_en_getallen():
    p = beeld.plat("¥258O\n06-1234 5678\n２５\nمَطْعَم ٢٥٨٠")
    assert [beeld.getal_past(q, p) for q in ("2580", "0612345678", "25", "99")] == [2, 2, 2, 0]
    assert beeld.woorden_passen("مطعم", p) and not beeld.woorden_passen("", p)
    assert beeld_werker.momenten(3) == [1.5] and len(beeld_werker.momenten(12)) == 3 and len(beeld_werker.momenten(600)) == 8


PY = os.environ.get("LTC_BEELD_PYTHON")


@pytest.mark.skipif(not PY, reason="LTC_BEELD_PYTHON: Python met onnxruntime, tokenizers en rapidocr")
def test_echte_werker_met_nepmodellen(basis, tmp_path):
    """Splitsen, woorden, inlezen, pauze, stoppen en verder gaan; foto's blijven gelijk."""
    cfg = testdata.cfg_voor(str(tmp_path / "k"))
    shutil.copytree(basis["bibliotheek"], cfg["bibliotheek"])
    shutil.copy(os.environ["LTC_BEELD_BORD"], os.path.join(cfg["bibliotheek"], "2026", "IMG_20261201_100000.jpg"))
    open(os.path.join(cfg["bibliotheek"], "2026", "IMG_20261202_100000.jpg"), "wb").write(b"kapot")
    mm = os.path.join(beeld.map_(cfg), "modellen"); os.makedirs(mm)
    for f in ("vision_model.onnx", "tokenizer.json"):
        shutil.copy(os.path.join(os.environ["LTC_BEELD_MODELLEN"], f), mm)
    cfg["beeld_python"] = PY
    assert not beeld.geinstalleerd(cfg)
    k = os.path.join(os.path.dirname(beeld.__file__))
    subprocess.run([PY, "-c", f"import sys; sys.path.insert(0, {k!r}); import beeld_werker as b; b.splits({os.environ['LTC_BEELD_MODELLEN']!r} + '/text_model_int8.onnx', {mm!r})"], check=True)
    assert beeld.geinstalleerd(cfg)
    beeld._VEC.clear()
    v = beeld.woordvector(cfg, "strand")
    assert v is not None and v.shape == (768,) and abs(float(v @ v) - 1) < 1e-3
    from kern import media
    voor = {p: os.stat(p).st_mtime_ns for p in media.alle_media(cfg["bibliotheek"])}
    zk.bijwerken(cfg, [])
    rr = zk.rijen(cfg, [])["rijen"]
    # halverwege stoppen
    stop = threading.Event()
    t = threading.Thread(target=beeld.lees_in, args=(cfg, rr, stop)); t.start()
    for _ in range(200):
        s = beeld.stand(cfg)
        if s and s["klaar"] >= 1:
            break
        time.sleep(.1)
    stop.set(); t.join(30)
    assert not t.is_alive() and beeld.stand(cfg) is None
    assert beeld.lees_in(cfg, rr, threading.Event()) in (True, False)          # verder tot het af is
    c = sqlite3.connect(beeld._db(cfg))
    af = dict(c.execute("SELECT fase,count(*) FROM af GROUP BY fase").fetchall())
    fout = c.execute("SELECT count(*) FROM af WHERE fout IS NOT NULL").fetchone()[0]
    c.close()
    assert af == {"beeld": 13, "tekst": 12} and fout == 2
    assert beeld.lees_in(cfg, rr, threading.Event()) is False                  # niets meer te doen
    beeld._M.clear(); zk._ST[zk._db(cfg)]["t"] = 0
    assert namen(cfg, "402")[0] == ["IMG_20261201_100000.jpg"] and namen(cfg, "850")[1]["aantal"] >= 0
    assert "IMG_20261201_100000.jpg" in namen(cfg, "台北")[0]
    assert voor == {p: os.stat(p).st_mtime_ns for p in media.alle_media(cfg["bibliotheek"])}
    beeld.sluit_alles()
    assert beeld._W["proces"] is None
