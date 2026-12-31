"""19 dec: plaats en land foutbestendig: bekende namen, nette schrijfwijze, waarschuwing bij een tikfout."""
import json, os
import pytest
from kern import plaatsen as pl


def _cfg(tmp_path):
    return {"werkmap": str(tmp_path)}


def test_landen_lijst_bevat_gewone_namen(tmp_path):
    b = pl.bekend(_cfg(tmp_path))
    for land in ("Maleisië", "Taiwan", "Japan", "Nederland", "Marokko", "Indonesië"):
        assert land in b["landen"]


def test_netjes_spelling_uit_lijst_en_hoofdletters(tmp_path):
    cfg = _cfg(tmp_path)
    assert pl.netjes(cfg, "  maleisië ", "land") == "Maleisië"
    assert pl.netjes(cfg, "new  york", "plaats") == "New York"
    assert pl.netjes(cfg, "Kaohsiung", "plaats") == "Kaohsiung"
    assert pl.netjes(cfg, "", "plaats") == ""


def test_onthouden_en_trips(tmp_path):
    cfg = _cfg(tmp_path)
    pl.onthoud(cfg, "Kuching", "Maleisië")
    pl.onthoud(cfg, "Kuching", "Maleisië")
    b = pl.bekend(cfg, [{"naam": "Japan (Kyoto)"}, {"naam": "Singapore verblijf"}])
    assert b["plaatsen"].count("Kuching") == 1 and "Kyoto" in b["plaatsen"]
    assert json.load(open(os.path.join(cfg["werkmap"], pl.BESTAND)))["plaatsen"] == ["Kuching"]


def test_waarschuwing_bij_tikfout(tmp_path):
    cfg = _cfg(tmp_path)
    pl.onthoud(cfg, "Kuching", "Maleisië")
    w = pl.controleer(cfg, "Kuchign", "Maleisi")
    assert any("Kuching" in x for x in w) and any("Maleisië" in x for x in w)
    assert pl.controleer(cfg, "Kuching", "Maleisië") == []
    assert pl.controleer(cfg, "Heel Nieuwe Plek", "") == []       # nieuwe plaats zonder lijkende naam: geen gezeur
    assert any("ken ik niet" in x for x in pl.controleer(cfg, "", "Qwertyland"))


def test_zoek_steden_wereldlijst_en_eigen(tmp_path):
    cfg = _cfg(tmp_path)
    r = pl.zoek(cfg, "kuching")
    assert r[0] == {"naam": "Kuching", "land": "Maleisië"}
    assert any(x["naam"] == "Taipei" for x in pl.zoek(cfg, "taip"))
    pl.onthoud(cfg, "Kenting", "Taiwan")
    assert pl.zoek(cfg, "kent")[0]["naam"] == "Kenting"
    assert len(pl.zoek(cfg, "a")) <= 15


def test_bij_gps(tmp_path):
    assert pl.bij_gps(1.55, 110.33) == {"plaats": "Kuching", "land": "Maleisië"}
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
    assert pl.netjes(cfg, "Malaysia", "land") == "Maleisië"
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
    h = pl.herken(cfg, "Kuching", "Taiwan")
    assert h["ander_land"] and h["plaats_land"] == "Maleisië"
    assert any("ligt in Maleisië" in x for x in pl.controleer(cfg, "Kuching", "Taiwan"))


def test_punt_van_een_plaats(tmp_path):
    from kern import plaatsen as pl
    assert pl.punt("Munich")[2:] == ("München", "Duitsland") and pl.punt("Munich")[0] == pytest.approx(48.14, abs=.03)
    assert pl.punt("Shibuya", "Japan")[3] == "Japan" and pl.punt("Kenting", "Taiwan")[:2] == (21.948, 120.78)                                 # bekende plek uit plekken_eigen.txt
    assert pl.punt("Anyós", "Andorra")[:2] == (42.535, 1.525)                                          # dorp uit de grote lijst
    assert pl.punt("Porto")[2:] == ("Porto", "Portugal") and pl.punt("Zaragoza")[3] == "Spanje"          # was Bordeaux en Tijuana (andere schrijfwijze)
    assert pl.punt("Vienna")[2] == "Wenen" and pl.punt("Athens")[2] == "Athene"                          # niet het stadje in Amerika
    h = pl.herken(_cfg(tmp_path), "Kenting", "Taiwan"); assert h["plaats"] == "Kenting" and not h["plaats_tip"] and not h["ander_land"]
    assert pl.punt("Lissabon", "Japan") is None and pl.punt("Qwertydorp") is None and pl.punt("") is None
