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


def test_zoek_steden_wereldlijst_en_eigen(tmp_path):
    cfg = _cfg(tmp_path)
    r = pl.zoek(cfg, "davao")
    assert r[0] == {"naam": "Davao", "land": "Filipijnen"}
    assert any(x["naam"] == "Taipei" for x in pl.zoek(cfg, "taip"))
    pl.onthoud(cfg, "Jiufen", "Taiwan")
    assert pl.zoek(cfg, "jiu")[0]["naam"] == "Jiufen"
    assert len(pl.zoek(cfg, "a")) <= 15


def test_bij_gps(tmp_path):
    assert pl.bij_gps(7.07, 125.61) == {"plaats": "Davao", "land": "Filipijnen"}
    assert pl.bij_gps(25.03, 121.56) == {"plaats": "Taipei", "land": "Taiwan"}
    assert pl.bij_gps(52.08, 4.30)["plaats"] == "Den Haag"
    assert pl.bij_gps(0.0, -140.0) == {"plaats": None, "land": None}


def test_controleer_plaats_tegen_wereldlijst(tmp_path):
    cfg = _cfg(tmp_path)
    assert any("Kaohsiung" in x for x in pl.controleer(cfg, "Kaohsuing", "Taiwan"))
    assert pl.controleer(cfg, "Kaohsiung", "Taiwan") == []
    assert pl.netjes(cfg, "kaohsiung", "plaats") == "Kaohsiung"


def test_elke_schrijfwijze_wordt_standaard(tmp_path):
    """19 dec: Munich/Muenchen/München -> München; Engelse landnamen -> Nederlands."""
    cfg = _cfg(tmp_path)
    for x in ("Munich", "muenchen", "München", "Munchen"):
        assert pl.netjes(cfg, x, "plaats") == "München"
    assert pl.netjes(cfg, "Antwerp", "plaats") == "Antwerpen"
    assert pl.netjes(cfg, "Philippines", "land") == "Filipijnen"
    assert pl.netjes(cfg, "usa", "land") == "Verenigde Staten"
    assert pl.netjes(cfg, "Holland", "land") == "Nederland"
    h = pl.herken(cfg, "Munich", "")
    assert h["plaats"] == "München" and h["plaats_land"] == "Duitsland"


def test_land_eerst_geeft_betere_herkenning(tmp_path):
    cfg = _cfg(tmp_path)
    assert all(x["land"] == "Taiwan" for x in pl.zoek(cfg, "ta", land="Taiwan"))
    assert pl.zoek(cfg, "kao", land="Taiwan")[0]["naam"] == "Kaohsiung"
    assert pl.herken(cfg, "Rotterdam", "Verenigde Staten")["plaats_land"] == "Verenigde Staten"
    assert pl.herken(cfg, "Rotterdam", "")["plaats_land"] == "Nederland"
    h = pl.herken(cfg, "Davao", "Taiwan")
    assert h["ander_land"] and h["plaats_land"] == "Filipijnen"
    assert any("ligt in Filipijnen" in x for x in pl.controleer(cfg, "Davao", "Taiwan"))
