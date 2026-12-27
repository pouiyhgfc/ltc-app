"""Tijdschatting (27 dec): vooraf in de proef, tijdens het uitvoeren, en leren van de vorige keer."""
import os, threading, time
from kern import tijdschatting as ts
from kern.taken import Actie, Taakbeheer


def _cfg(tmp_path):
    return {"werkmap": str(tmp_path)}


def test_kosten_volgen_de_volgorde_van_het_werk(tmp_path):
    items = [{"uitkomst": "nieuw", "grootte": 18_000_000}, {"uitkomst": "alleen op telefoon", "grootte": 1}, {"uitkomst": "verplaatsen op telefoon", "grootte": 90_000_000}]
    k = ts.kosten(_cfg(tmp_path), "bijwerken", items)
    assert [round(x, 2) for x in k] == [0.03, 1.05]                     # eerst verplaatsen (grootte telt niet), dan erop
    assert ts.kosten(_cfg(tmp_path), "sorteren", items) is None


def test_leert_van_de_vorige_keer(tmp_path):
    cfg, items = _cfg(tmp_path), [{"uitkomst": "ophalen", "grootte": 30_000_000}] * 100
    a = sum(ts.kosten(cfg, "ophalen", items))
    ts.leer(cfg, "ophalen", a, 2 * a)
    b = sum(ts.kosten(cfg, "ophalen", items))
    assert abs(b - 2 * a) < 0.1
    ts.leer(cfg, "ophalen", b, b)                                       # klopte nu: blijft zo
    assert abs(sum(ts.kosten(cfg, "ophalen", items)) - b) < 0.1
    ts.leer(cfg, "ophalen", 5, 500)                                     # te kort om iets van te leren
    assert abs(sum(ts.kosten(cfg, "ophalen", items)) - b) < 0.1
    ts.bewaar_tarief(cfg, {"ophalen": (0, 60)})
    assert abs(sum(ts.kosten(cfg, "ophalen", items)) - 50) < 0.1


def test_kapot_bestand_is_geen_ramp(tmp_path):
    (tmp_path / ts.BESTAND).write_text("[1, 2")
    assert ts.kosten(_cfg(tmp_path), "ophalen", [{"uitkomst": "ophalen", "grootte": 0}])


def test_klok_schuift_op_naar_de_echte_snelheid():
    k = ts.Klok([1.0] * 100)
    assert k.rest(0, 0) == 100 and k.rest(100, 100) == 0
    assert 85 < k.rest(50, 100) < 100                                   # twee keer zo traag: 50 te gaan duurt eerder 100 dan 50
    assert [ts.tekst(s) for s in (10, 61, 13 * 60, 100 * 60)] == ["minder dan een minuut", "1 min", "13 min", "1 uur en 40 min"]


def test_in_de_app(tmp_path):
    """Echte Taakbeheer: duur bij de proef, 'nog ongeveer' onderweg, en niets meer als het klaar is."""
    door, gezien = threading.Event(), []

    class Ophalen(Actie):
        naam = titel = "ophalen"

        def proef(self, ctx, vg):
            return {"items": [{"bestand": str(i), "uitkomst": "ophalen", "grootte": 60_000_000} for i in range(100)], "samenvatting": {"nieuw": 100}}

        def uitvoeren(self, ctx, plan, vg, stop):
            vg(10, 100, "a.jpg"); gezien.append(True); door.wait(10); vg(100, 100, "z.jpg")
            return {"gedaan": []}

    class Ctx:
        cfg = {"werkmap": str(tmp_path)}
    b = Taakbeheer(Ctx(), {"ophalen": Ophalen()})

    def wacht(fase):
        for _ in range(200):
            if b.status()["fase"] == fase:
                return b.status()
            time.sleep(0.02)
        raise AssertionError(b.status())
    b.start_proef("ophalen")
    s = wacht("wacht")
    assert s["duur"] == "3 min" and s["samenvatting"] == {"nieuw": 100}
    b.start_uitvoeren(s["plan_id"])
    while not gezien:
        time.sleep(0.01)
    assert b.status()["voortgang"]["rest"].startswith("nog ongeveer ")
    door.set()
    assert "rest" not in wacht("klaar")["voortgang"]
