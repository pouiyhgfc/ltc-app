import json, os, time, pytest
from kern.taken import Taakbeheer, Actie, Bezig, Verouderd


class Ctx:
    def __init__(self, tmp):
        self.cfg = {"werkmap": str(tmp), "proef_geldig_min": 15}
        self.staat = "A"


class Dummy(Actie):
    naam, titel = "dummy", "Dummy"

    def __init__(self, n=5, vertraging=0.0, ok=True, crash=False):
        self.n, self.vertraging, self.ok, self.crash = n, vertraging, ok, crash

    def vereisten(self, ctx):
        return [{"ok": self.ok, "tekst": "alles klaar" if self.ok else "telefoon nodig"}]

    def vingerafdruk(self, ctx):
        return ctx.staat

    def proef(self, ctx, vg):
        return {"samenvatting": {"te doen": self.n}, "items": [{"bestand": f"f{i}", "uitkomst": "doen"} for i in range(self.n)]}

    def uitvoeren(self, ctx, plan, vg, stop):
        gedaan = 0
        for i, it in enumerate(plan["items"]):
            if stop.is_set():
                break
            if self.crash and i == 2:
                raise ValueError("kapot")
            time.sleep(self.vertraging)
            gedaan += 1
            vg(i + 1, len(plan["items"]), it["bestand"])
        return {"gedaan": gedaan}

    def nacontrole(self, ctx, plan, res):
        return [] if res["gedaan"] == self.n else ["niet alles gedaan"]


def wacht(tb, fases, t=5):
    eind = time.time() + t
    while time.time() < eind:
        if tb.status()["fase"] in fases:
            return tb.status()
        time.sleep(0.02)
    raise AssertionError(f"fase bleef {tb.status()['fase']}")


def test_proef_dan_uitvoeren_wordt_groen(tmp_path):
    ctx = Ctx(tmp_path); tb = Taakbeheer(ctx, {"dummy": Dummy()})
    tb.start_proef("dummy")
    s = wacht(tb, {"wacht"})
    assert s["samenvatting"] == {"te doen": 5} and s["plan_id"]
    tb.start_uitvoeren(s["plan_id"])
    s = wacht(tb, {"klaar", "fout"})
    assert s["fase"] == "klaar" and s["fouten"] == []


def test_vereisten_niet_ok_geweigerd(tmp_path):
    tb = Taakbeheer(Ctx(tmp_path), {"dummy": Dummy(ok=False)})
    tb.start_proef("dummy")
    s = tb.status()
    assert s["fase"] == "geweigerd" and "telefoon nodig" in s["melding"]


def test_tweede_start_tijdens_actie_geweigerd(tmp_path):
    tb = Taakbeheer(Ctx(tmp_path), {"dummy": Dummy(n=30, vertraging=0.05)})
    tb.start_proef("dummy"); s = wacht(tb, {"wacht"})
    tb.start_uitvoeren(s["plan_id"])
    with pytest.raises(Bezig):
        tb.start_proef("dummy")
    tb.stop(); wacht(tb, {"gestopt"})


def test_verouderd_plan_geweigerd(tmp_path):
    ctx = Ctx(tmp_path); tb = Taakbeheer(ctx, {"dummy": Dummy()})
    tb.start_proef("dummy"); s = wacht(tb, {"wacht"})
    ctx.staat = "B"   # import veranderd na de proef
    with pytest.raises(Verouderd):
        tb.start_uitvoeren(s["plan_id"])


def test_te_oude_proef_geweigerd(tmp_path, monkeypatch):
    ctx = Ctx(tmp_path); tb = Taakbeheer(ctx, {"dummy": Dummy()})
    tb.start_proef("dummy"); s = wacht(tb, {"wacht"})
    import kern.taken as kt
    echt = time.time
    monkeypatch.setattr(kt.time, "time", lambda: echt() + 16 * 60)
    with pytest.raises(Verouderd):
        tb.start_uitvoeren(s["plan_id"])


def test_stop_tussen_bestanden(tmp_path):
    tb = Taakbeheer(Ctx(tmp_path), {"dummy": Dummy(n=50, vertraging=0.02)})
    tb.start_proef("dummy"); s = wacht(tb, {"wacht"})
    tb.start_uitvoeren(s["plan_id"]); time.sleep(0.15); tb.stop()
    s = wacht(tb, {"gestopt"})
    assert 0 < s["voortgang"]["n"] < 50


def test_crash_in_actie_wordt_fout_met_melding(tmp_path):
    tb = Taakbeheer(Ctx(tmp_path), {"dummy": Dummy(crash=True)})
    tb.start_proef("dummy"); s = wacht(tb, {"wacht"})
    tb.start_uitvoeren(s["plan_id"]); s = wacht(tb, {"fout"})
    assert "niets gewist" in s["melding"]


def test_herstart_markeert_onderbroken(tmp_path):
    os.makedirs(tmp_path / "taken")
    (tmp_path / "taken" / "x1.json").write_text(json.dumps({"id": "x1", "actie": "dummy", "fase": "uitvoeren", "voortgang": {"n": 3, "totaal": 9}}))
    tb = Taakbeheer(Ctx(tmp_path), {"dummy": Dummy()})
    log = tb.logboek()
    assert log[0]["fase"] == "onderbroken" and "3 van 9" in log[0]["melding"]


def test_proef_standaard_een_uur_geldig(tmp_path, monkeypatch):
    """15 dec: 15 minuten was te kort (proef nakijken + even weg). Standaard 60; de vingerafdruk blijft de echte bewaker."""
    from kern.config import STANDAARD
    assert STANDAARD["proef_geldig_min"] == 60
    ctx = Ctx(tmp_path); ctx.cfg["proef_geldig_min"] = 60
    tb = Taakbeheer(ctx, {"dummy": Dummy()})
    tb.start_proef("dummy"); s = wacht(tb, {"wacht"})
    import kern.taken as kt
    echt = time.time
    monkeypatch.setattr(kt.time, "time", lambda: echt() + 61 * 60)
    with pytest.raises(Verouderd, match="ouder dan 60 minuten"):
        tb.start_uitvoeren(s["plan_id"])


def test_in_een_klik_alleen_als_er_niets_stuk_kan(tmp_path):
    """31 dec: 'door' werkt alleen bij acties die kopiëren, en stopt bij een waarschuwing of als er niets te doen is."""
    def start(meteen, **extra):
        d = Dummy(n=0 if extra.get('items') == [] else 5); d.meteen = meteen; echt = d.proef; d.proef = lambda *a: {**echt(*a), **extra}
        tb = Taakbeheer(Ctx(tmp_path), {"dummy": d}); tb.start_proef("dummy", True)
        return tb
    fasen, echt_zet = [], Taakbeheer._zet
    Taakbeheer._zet = lambda self, **k: (fasen.append(k["fase"]) if "fase" in k else None, echt_zet(self, **k))[1]
    try:
        assert wacht(start(True), {"klaar", "fout"})["fase"] == "klaar"
    finally:
        Taakbeheer._zet = echt_zet
    assert "wacht" not in fasen and fasen[-3:] == ["uitvoeren", "nacontrole", "klaar"], fasen      # geen tussenmoment waarin de knop flitst
    for tb in (start(False), start(True, waarschuwing={"tekst": "Let op", "bevestig": True}), start(True, waarschuwing={"tekst": "Let op"}), start(True, items=[])):
        wacht(tb, {"wacht"}); time.sleep(0.15); assert tb.status()["fase"] == "wacht"
    assert wacht(start(True, items=[], ook_leeg=True), {"klaar", "fout"})["fase"] == "klaar"         # back-up: ook als er niets nieuws is, is hij gemaakt


def test_welke_acties_in_een_klik():
    from acties.alle import alle_acties
    assert {n for n, a in alle_acties().items() if a.meteen} == {"ophalen", "backup", "sorteren", "trips"}
    assert {n for n, a in alle_acties().items() if a.terug} == {"sorteren", "trips"}
