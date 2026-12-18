"""Sneller laden, taak 2: miniaturen maken met maximaal 3 tegelijk en opwarmen op de achtergrond."""
import os, threading, time, pytest
import testdata
import app as appmod


@pytest.fixture
def cfg(tmp_path):
    c = testdata.cfg_voor(str(tmp_path))
    bib = os.path.join(c["bibliotheek"], "2026", "map")
    os.makedirs(bib)
    os.makedirs(c["werkmap"])
    for i in range(6):
        testdata.plaatje(i, w=400, h=300).save(os.path.join(bib, f"IMG_2026010{i}_120000.jpg"), quality=90)
    return c


def test_semafoor_max_drie_tegelijk(cfg, monkeypatch):
    nu, piek, slot = {"n": 0}, {"n": 0}, threading.Lock()

    def traag(pad, d, maat, t):
        with slot:
            nu["n"] += 1
            piek["n"] = max(piek["n"], nu["n"])
        time.sleep(0.15)
        with slot:
            nu["n"] -= 1
        open(t, "wb").write(b"x")
        return t
    monkeypatch.setattr(appmod, "_bouw_thumb", traag)
    bib = os.path.join(cfg["bibliotheek"], "2026", "map")
    paden = [os.path.join(bib, f) for f in sorted(os.listdir(bib))]
    ts = [threading.Thread(target=appmod._maak_thumb, args=(cfg, p)) for p in paden]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert piek["n"] == 3


def test_opwarmen_maakt_ontbrekende_en_slaat_bestaande_over(cfg):
    bib = os.path.join(cfg["bibliotheek"], "2026", "map")
    eerste = os.path.join(bib, "IMG_20260100_120000.jpg")
    appmod._maak_thumb(cfg, eerste)                                # bestaat al
    assert appmod.thumbs_opwarmen(cfg, threading.Event()) == 5
    assert appmod.thumbs_opwarmen(cfg, threading.Event()) == 0
    for f in os.listdir(bib):
        assert os.path.exists(appmod._thumb_pad(cfg, os.path.join(bib, f))[2])


def test_opwarmen_stopt_en_wacht(cfg):
    stop = threading.Event(); stop.set()
    assert appmod.thumbs_opwarmen(cfg, stop) == 0
    stop2 = threading.Event()
    n = {"n": 0}

    def bezig():
        n["n"] += 1
        if n["n"] > 1:
            stop2.set()
        return True
    assert appmod.thumbs_opwarmen(cfg, stop2, bezig) == 0
