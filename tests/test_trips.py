"""Trips-model (16 dec): naam + van + tot, map volgt; oude lijst wordt tijdzonebron."""
import json, os
from kern import trips


def test_map_voor_en_naam():
    assert trips.map_voor("Japan", "2026-11-14") == "2026/2026-11 Japan"
    assert trips.naam_van({"map": "2025/2025-02 Athene, Medina & Mekka"}) == "Athene, Medina & Mekka"
    assert trips.naam_van({"naam": "X", "map": "2025/2025-02 Y"}) == "X"


def test_migreer_eenmalig(tmp_path):
    p = tmp_path / "trips.json"
    p.write_text('[{"van":"2024-01-27","tot":"2024-02-03","map":"2024/2024-01 Umrah","tz":"Asia/Riyadh"}]')
    assert trips.migreer(str(p)) is True
    assert trips.laad(str(p)) == [] and json.loads((tmp_path / trips.VOORSTEL).read_text())[0]["tz"] == "Asia/Riyadh"
    p.write_text('[{"van":"2026-11-14","tot":"2026-11-22","map":"2026/2026-11 Japan"}]')
    assert trips.migreer(str(p)) is False and len(trips.laad(str(p))) == 1          # tweede keer niets aanraken


def test_ctx_tijdzonebron_en_sorteertrips(tmp_path):
    import app, testdata
    from kern.config import STANDAARD
    cfg = {**STANDAARD, **testdata.cfg_voor(str(tmp_path)), "_pad": str(tmp_path / "config.json"), "indeling": "jaar"}
    cfg.pop("trips", None)
    (tmp_path / "trips.json").write_text('[{"van":"2026-11-14","tot":"2026-11-22","map":"2026/2026-11 Japan"}]')
    ctx = app.Ctx(cfg)
    assert ctx.sorteer_trips() == ctx.trips() and len(ctx.trips()) == 1               # ook bij indeling 'jaar'
    assert ctx.tijdzone_trips()[0]["map"] == "2026/2026-11 Japan"                      # geen voorstel: terugval
    (tmp_path / trips.VOORSTEL).write_text('[{"van":"2026-08-20","tot":"2027-01-31","map":"2026/2026-08 Taiwan exchange","tz":"Asia/Taipei"}]')
    assert [t["tz"] for t in ctx.tijdzone_trips()] == ["Asia/Taipei"]                  # voorstel = enige tijdzonebron
