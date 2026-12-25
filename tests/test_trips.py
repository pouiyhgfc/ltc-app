"""Trips-model (16 dec): naam + van + tot, map volgt; oude lijst wordt tijdzonebron."""
import json, os
from kern import trips


def test_map_voor_en_naam():
    assert trips.map_voor("Noorwegen", "2026-11-14") == "2026/2026-11 Noorwegen"
    assert trips.naam_van({"map": "2025/2025-02 Athene, Rome & Napels"}) == "Athene, Rome & Napels"
    assert trips.naam_van({"naam": "X", "map": "2025/2025-02 Y"}) == "X"


def test_migreer_eenmalig(tmp_path):
    p = tmp_path / "trips.json"
    p.write_text('[{"van":"2024-01-27","tot":"2024-02-03","map":"2024/2024-01 Dubai","tz":"Asia/Dubai"}]')
    assert trips.migreer(str(p)) is True
    assert trips.laad(str(p)) == [] and json.loads((tmp_path / trips.VOORSTEL).read_text())[0]["tz"] == "Asia/Dubai"
    p.write_text('[{"van":"2026-11-14","tot":"2026-11-22","map":"2026/2026-11 Noorwegen"}]')
    assert trips.migreer(str(p)) is False and len(trips.laad(str(p))) == 1          # tweede keer niets aanraken


def test_ctx_tijdzonebron_en_sorteertrips(tmp_path):
    import app, testdata
    from kern.config import STANDAARD
    cfg = {**STANDAARD, **testdata.cfg_voor(str(tmp_path)), "_pad": str(tmp_path / "config.json"), "indeling": "jaar"}
    cfg.pop("trips", None)
    (tmp_path / "trips.json").write_text('[{"van":"2026-11-14","tot":"2026-11-22","map":"2026/2026-11 Noorwegen"}]')
    ctx = app.Ctx(cfg)
    assert ctx.sorteer_trips() == ctx.trips() and len(ctx.trips()) == 1               # ook bij indeling 'jaar'
    assert ctx.tijdzone_trips()[0]["map"] == "2026/2026-11 Noorwegen"                      # geen voorstel: terugval
    (tmp_path / trips.VOORSTEL).write_text('[{"van":"2026-08-05","tot":"2027-02-20","map":"2026/2026-08 Singapore verblijf","tz":"Asia/Singapore"}]')
    assert [t["tz"] for t in ctx.tijdzone_trips()] == ["Asia/Singapore"]                  # voorstel = enige tijdzonebron


def test_bewaar_lijst_controleert(tmp_path):
    import pytest
    p = str(tmp_path / "trips.json")
    with pytest.raises(ValueError, match="naam"):
        trips.bewaar_lijst(p, [{"naam": "a/b", "van": "2026-11-14", "tot": "2026-11-22"}])
    with pytest.raises(ValueError, match="Twee trips"):
        trips.bewaar_lijst(p, [{"naam": "Noorwegen", "van": "2026-11-14", "tot": "2026-11-22"},
                               {"naam": "Noorwegen", "van": "2026-11-01", "tot": "2026-11-02"}])
    with pytest.raises(ValueError, match="na"):
        trips.bewaar_lijst(p, [{"naam": "Noorwegen", "van": "2026-11-22", "tot": "2026-11-14"}])
    trips.bewaar_lijst(p, [{"naam": " Noorwegen ", "van": "2026-11-14", "tot": "2026-11-22"}, {"naam": "", "van": "", "tot": ""}])
    assert [(t["naam"], t["map"]) for t in trips.laad(p)] == [("Noorwegen", "2026/2026-11 Noorwegen")]   # lege rij genegeerd


def test_overzicht_telt_fotos(tmp_path):
    p = str(tmp_path / "trips.json"); bib = tmp_path / "bib"
    trips.bewaar_lijst(p, [{"naam": "Noorwegen", "van": "2026-11-14", "tot": "2026-11-22"}])
    (bib / "2026" / "2026-11 Noorwegen").mkdir(parents=True)
    for n in ("a.jpg", "b.mp4", "desktop.ini"):
        (bib / "2026" / "2026-11 Noorwegen" / n).write_bytes(b"x")
    o = trips.overzicht(p, str(bib))
    assert o == [{"naam": "Noorwegen", "van": "2026-11-14", "tot": "2026-11-22", "map": "2026/2026-11 Noorwegen", "foto_s": 2}]
