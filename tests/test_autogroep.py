"""Auto op veel foto's (27 dec): originelen blijven bewaard, één stap terug, en wat je zelf deed gaat voor."""
import os, threading, time
import pytest
from test_bewerken import cfg, film, foto, hoeken       # noqa: F401  (cfg is een fixture)
from kern import bewerken as bw, bibliotheek as bb, media

LICHT = {"belichting": 0.4, "contrast": 0.1}


def _groep(cfg, paden, recept=LICHT):
    return bw.groep_start(cfg, [{"pad": p, "recept": recept} for p in paden], cfg["log"])


def _fotos(cfg, n):
    return [foto(cfg, f"2026/f{i}.jpg", hoeken(200 + i, 150), gps=False) for i in range(n)]


@pytest.fixture
def traag(monkeypatch):
    """Houdt de wachtrij vast na de eerste foto, tot `door` gezet wordt."""
    echt, begonnen, door = bw.opslaan, threading.Event(), threading.Event()

    def opslaan(*a, **k):
        begonnen.set()
        assert door.wait(30)
        return echt(*a, **k)
    monkeypatch.setattr(bw, "opslaan", opslaan)
    yield begonnen, door
    door.set()


def test_groep_en_in_een_keer_terug(cfg):
    ps = _fotos(cfg, 4)
    voor = {p: media.sha(p) for p in ps}
    id_ = _groep(cfg, ps)
    assert bw.wacht_klaar(60)
    s = bw.groep_stand(cfg)
    assert (s["totaal"], s["klaar"], s["fout"], s["bezig"]) == (4, 4, 0, False)
    assert s["laatste"]["id"] == id_ and s["laatste"]["aantal"] == 4
    assert all(media.sha(p) != voor[p] and bw.huidig(cfg, p)["recept"]["belichting"] == 0.4 for p in ps)
    kopie = os.path.join(cfg["quarantaine"], bw.ORIGINEEL, "2026")
    assert sorted(media.sha(os.path.join(kopie, f)) for f in os.listdir(kopie)) == sorted(voor.values())
    assert bb.ongedaan(cfg, cfg["log"]) == {"teruggezet": 4, "overgeslagen": 0}       # gewone Ctrl+Z: één stap
    assert {p: media.sha(p) for p in ps} == voor
    assert bw.groep_stand(cfg)["laatste"] is None


def test_later_zelf_veranderd_blijft_staan(cfg):
    ps = _fotos(cfg, 3)
    voor = {p: media.sha(p) for p in ps}
    id_ = _groep(cfg, ps)
    assert bw.wacht_klaar(60)
    bw.opslaan(cfg, ps[1], {**LICHT, "warmte": 0.3}, cfg["log"])
    eigen = media.sha(ps[1])
    assert bb.ongedaan(cfg, cfg["log"], id_) == {"teruggezet": 2, "overgeslagen": 1}
    assert [media.sha(p) for p in ps] == [voor[ps[0]], eigen, voor[ps[2]]]
    assert bb.ongedaan(cfg, cfg["log"]) == {"teruggezet": 1, "overgeslagen": 0}       # je eigen bewerking kan daarna nog terug


def test_vooraf_slaat_video_en_eigen_werk_over(cfg, tmp_path):
    ps = _fotos(cfg, 2)
    v = film(cfg, sec=1)
    bw.opslaan(cfg, ps[0], {"warmte": 0.2}, cfg["log"])
    buiten = tmp_path / "x.jpg"; hoeken().save(buiten)
    r = bw.groep_vooraf(cfg, [*ps, v, str(buiten), None])
    assert [f["pad"] for f in r["foto"]] == [ps[1]] and r["foto"][0]["bytes"] == os.path.getsize(ps[1])
    assert (r["bewerkt"], r["video"], r["anders"]) == (1, 1, 2)
    eigen = media.sha(ps[0])
    _groep(cfg, ps)                                     # ook als hij toch wordt meegestuurd: eraf blijven
    assert bw.wacht_klaar(60)
    assert media.sha(ps[0]) == eigen


def test_weigert_onzin(cfg, tmp_path, monkeypatch):
    buiten = tmp_path / "x.jpg"; hoeken().save(buiten)
    p, = _fotos(cfg, 1)
    for werk in (None, [], [{"pad": str(buiten), "recept": LICHT}], [{"pad": p, "recept": {}}], [{"recept": LICHT}], ["x"]):
        with pytest.raises(ValueError):
            bw.groep_start(cfg, werk, cfg["log"])
    import collections
    monkeypatch.setattr(bw.shutil, "disk_usage", lambda d: collections.namedtuple("u", "free")(1000))
    with pytest.raises(ValueError, match="ruimte"):
        _groep(cfg, [p])


def test_stoppen_en_ctrl_z_halverwege(cfg, traag):
    begonnen, door = traag
    ps = _fotos(cfg, 4)
    voor = {p: media.sha(p) for p in ps}
    _groep(cfg, ps)
    assert begonnen.wait(30)
    with pytest.raises(ValueError, match="loopt nog"):
        _groep(cfg, ps)
    assert bw.groep_vooraan()
    threading.Timer(0.3, door.set).start()
    id_ = bw.groep_stop()                                # maakt alleen de foto af die bezig was
    s = bw.groep_stand(cfg)
    assert (s["klaar"], s["gestopt"], s["bezig"]) == (1, True, False)
    assert [media.sha(p) != voor[p] for p in ps] == [True, False, False, False]
    assert bb.ongedaan(cfg, cfg["log"], id_)["teruggezet"] == 1
    assert {p: media.sha(p) for p in ps} == voor


def test_eigen_bewerking_gaat_voor_en_sluiten_stopt_de_groep(cfg, traag):
    begonnen, door = traag
    ps = _fotos(cfg, 4)
    zelf = foto(cfg, "2026/zelf.jpg", hoeken(300, 150), gps=False)
    voor = {p: media.sha(p) for p in [*ps, zelf]}
    _groep(cfg, ps)
    assert begonnen.wait(30)
    bw.zet_in_rij(cfg, zelf, {"warmte": 0.3}, cfg["log"])
    assert not bw.groep_vooraan()
    threading.Timer(0.3, door.set).start()
    assert bw.sluit_af(60)                               # venster dicht: eigen werk nog opslaan, de rest van de groep niet
    assert media.sha(zelf) != voor[zelf]
    assert [media.sha(p) != voor[p] for p in ps] == [True, False, False, False]


def test_in_gebruik_houdt_de_rest_niet_tegen(cfg, monkeypatch):
    ps = _fotos(cfg, 3)
    voor = {p: media.sha(p) for p in ps}
    id_ = _groep(cfg, ps)
    assert bw.wacht_klaar(60)
    echt = bw._zet_neer
    monkeypatch.setattr(bw, "_zet_neer", lambda b, d: (_ for _ in ()).throw(RuntimeError("in gebruik")) if d == ps[1] else echt(b, d))
    assert bb.ongedaan(cfg, cfg["log"], id_) == {"teruggezet": 2, "overgeslagen": 0, "in_gebruik": 1}
    monkeypatch.setattr(bw, "_zet_neer", echt)
    assert bb.ongedaan(cfg, cfg["log"], id_)["teruggezet"] == 1
    assert {p: media.sha(p) for p in ps} == voor
