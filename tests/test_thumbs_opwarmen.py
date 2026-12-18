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


@pytest.fixture(autouse=True)
def rustig(monkeypatch):
    monkeypatch.setattr(appmod, "_LAATST_GEVRAAGD", [0.0])     # geen 'net gescrold' uit een vorige test
    monkeypatch.setattr(appmod, "MIN_PAUZE", 0.01)


def test_semafoor_max_twee_tegelijk(cfg, monkeypatch):
    nu, piek, slot = {"n": 0}, {"n": 0}, threading.Lock()

    def traag(pad, d, maat, t, **k):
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
    assert piek["n"] == 2                     # 18 dec: 3 maakte de laptop te heet


def test_opwarmen_maakt_ontbrekende_en_slaat_bestaande_over(cfg):
    bib = os.path.join(cfg["bibliotheek"], "2026", "map")
    eerste = os.path.join(bib, "IMG_20260100_120000.jpg")
    appmod._maak_thumb(cfg, eerste, achtergrond=True)                              # bestaat al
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


def test_opwarmen_wijkt_voor_scrollen(cfg, monkeypatch):
    """18 dec: vraagt het scherm net miniaturen (jij scrolt), dan wacht het opwarmen; jouw foto's gaan voor."""
    monkeypatch.setattr(appmod, "_LAATST_GEVRAAGD", [time.time()])
    monkeypatch.setattr(appmod, "RUST_NA_VRAAG", 0.6)
    gemaakt = []
    monkeypatch.setattr(appmod, "_bouw_thumb", lambda p, d, m, t, **k: (gemaakt.append(time.time()), open(t, "wb").write(b"x"), t)[2])
    t0 = time.time()
    appmod.thumbs_opwarmen(cfg, threading.Event())
    assert gemaakt and gemaakt[0] - t0 >= 0.5


def test_opwarmen_rustig_tempo(cfg, monkeypatch):
    """Na elk gemaakt beeld minstens even pauze (hooguit ~half een kern), zodat de laptop koel blijft."""
    monkeypatch.setattr(appmod, "MIN_PAUZE", 0.1)
    monkeypatch.setattr(appmod, "_bouw_thumb", lambda p, d, m, t, **k: (open(t, "wb").write(b"x"), t)[1])
    t0 = time.time()
    assert appmod.thumbs_opwarmen(cfg, threading.Event()) == 6
    assert time.time() - t0 >= 0.5


def test_videobeeld_klein_en_zuinig(monkeypatch):
    """ffmpeg schaalt zelf naar de miniatuurmaat en gebruikt een beperkt aantal threads (niet alle kernen)."""
    import subprocess
    gezien = []
    monkeypatch.setattr(subprocess, "run", lambda args, **k: (gezien.append(args), subprocess.CompletedProcess(args, 1, b"", b""))[1])
    assert appmod.videobeeld("x.mp4", maat=320, threads=1) is None
    a = gezien[0]
    assert a[a.index("-threads") + 1] == "1" and any("scale=" in x and "320" in x for x in a)
