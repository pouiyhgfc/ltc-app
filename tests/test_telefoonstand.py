"""Taak 1: momentopname van de bibliotheek-kopie op de telefoon en de vergelijking."""
from conftest import telbestand
from kern.telefoonstand import vergelijk, telefoon_nu, lees_stand, bewaar_stand, is_leeg


def test_vergelijk_soorten():
    oud = {"2026/a.jpg": {"g": 10, "t": 1}, "2026/b.jpg": {"g": 20, "t": 1}, "2026/c.jpg": {"g": 30, "t": 1}}
    nu = {"2026/a.jpg": {"g": 10, "t": 1}, "2026/Trip/b.jpg": {"g": 20, "t": 1}, "2026/d.jpg": {"g": 40, "t": 2}}
    v = vergelijk(oud, nu)
    assert v["nieuw"] == ["2026/d.jpg"] and v["verplaatst"] == [("2026/b.jpg", "2026/Trip/b.jpg")]
    assert v["weg"] == ["2026/c.jpg"] and v["twijfel"] == []
    assert not is_leeg(v) and is_leeg(vergelijk(oud, oud))


def test_vergelijk_dubbelzinnig_naar_twijfel():
    oud = {"x/a.jpg": {"g": 5, "t": 1}, "y/a.jpg": {"g": 5, "t": 1}}
    nu = {"z/a.jpg": {"g": 5, "t": 1}, "w/a.jpg": {"g": 5, "t": 1}}
    v = vergelijk(oud, nu)
    assert v["verplaatst"] == [] and v["nieuw"] == [] and v["weg"] == []
    assert sorted(t["rel"] for t in v["twijfel"]) == ["w/a.jpg", "x/a.jpg", "y/a.jpg", "z/a.jpg"]


def test_zelfde_pad_andere_grootte_is_nieuw():
    assert vergelijk({"a.jpg": {"g": 1, "t": 1}}, {"a.jpg": {"g": 2, "t": 2}})["nieuw"] == ["a.jpg"]


def test_telefoon_nu_laat_prullenbak_weg(omgeving):
    ctx, d = omgeving
    for r in ["Pictures/Fotobibliotheek/2026/a.jpg", "Pictures/Fotobibliotheek/2026/.trashed-1-b.jpg",
              "Pictures/Fotobibliotheek/.thumbnails/c.jpg", "Pictures/Fotobibliotheek/2026/notitie.txt", "DCIM/Camera/x.jpg"]:
        telbestand(d, r, mtime=1700000000)
    assert telefoon_nu(ctx) == {"2026/a.jpg": {"g": 1000, "t": 1700000000}}


def test_stand_bewaren_per_telefoon(tmp_path):
    bewaar_stand(str(tmp_path), "S1", {"a.jpg": {"g": 1, "t": 1}})
    assert lees_stand(str(tmp_path), "S1") == {"a.jpg": {"g": 1, "t": 1}} and lees_stand(str(tmp_path), "S2") is None
