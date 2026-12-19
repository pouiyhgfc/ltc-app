"""19 dec: plaats en land foutbestendig: bekende namen, nette schrijfwijze, waarschuwing bij een tikfout."""
import json, os
from kern import plaatsen as pl


def _cfg(tmp_path):
    return {"werkmap": str(tmp_path)}


def test_landen_lijst_bevat_gewone_namen(tmp_path):
    b = pl.bekend(_cfg(tmp_path))
    for land in ("Filipijnen", "Taiwan", "Japan", "Nederland", "Marokko", "Indonesië"):
        assert land in b["landen"]


def test_netjes_spelling_uit_lijst_en_hoofdletters(tmp_path):
    cfg = _cfg(tmp_path)
    assert pl.netjes(cfg, "  filipijnen ", "land") == "Filipijnen"
    assert pl.netjes(cfg, "new  york", "plaats") == "New York"
    assert pl.netjes(cfg, "Kaohsiung", "plaats") == "Kaohsiung"
    assert pl.netjes(cfg, "", "plaats") == ""


def test_onthouden_en_trips(tmp_path):
    cfg = _cfg(tmp_path)
    pl.onthoud(cfg, "Davao", "Filipijnen")
    pl.onthoud(cfg, "Davao", "Filipijnen")
    b = pl.bekend(cfg, [{"naam": "Japan (Kyoto)"}, {"naam": "Taiwan exchange"}])
    assert b["plaatsen"].count("Davao") == 1 and "Kyoto" in b["plaatsen"]
    assert json.load(open(os.path.join(cfg["werkmap"], pl.BESTAND)))["plaatsen"] == ["Davao"]


def test_waarschuwing_bij_tikfout(tmp_path):
    cfg = _cfg(tmp_path)
    pl.onthoud(cfg, "Davao", "Filipijnen")
    w = pl.controleer(cfg, "Davoa", "Filipinen")
    assert any("Davao" in x for x in w) and any("Filipijnen" in x for x in w)
    assert pl.controleer(cfg, "Davao", "Filipijnen") == []
    assert pl.controleer(cfg, "Heel Nieuwe Plek", "") == []       # nieuwe plaats zonder lijkende naam: geen gezeur
    assert any("ken ik niet" in x for x in pl.controleer(cfg, "", "Qwertyland"))
