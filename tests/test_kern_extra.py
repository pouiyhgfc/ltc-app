import json
import os
import time

import pytest

from kern import datumcheck, media
from kern.bestanden import binnen_bibliotheek, vrije_naam
from kern.trips import trip_van_map, trip_voor


def test_binnen_bibliotheek_normaal_en_buiten(tmp_path):
    bib = tmp_path / "bib"
    bib.mkdir()
    cfg = {"bibliotheek": str(bib)}

    assert os.path.normpath(binnen_bibliotheek(cfg, "2026/Dag 1")) == os.path.normpath(str(bib / "2026" / "Dag 1"))
    assert os.path.normpath(binnen_bibliotheek(cfg, "2026\\Dag 1")) == os.path.normpath(str(bib / "2026" / "Dag 1"))

    for fout in ("", None, "..", "../buiten", "2026/../../buiten", "/etc/passwd", "C:/Windows"):
        with pytest.raises(ValueError, match="bibliotheek"):
            binnen_bibliotheek(cfg, fout)


def test_vrije_naam_unieke_varianten(tmp_path):
    pad = tmp_path / "foto.jpg"
    assert vrije_naam(str(pad)) == str(pad)

    pad.write_bytes(b"1")
    variant1 = vrije_naam(str(pad))
    assert variant1 != str(pad)
    assert os.path.dirname(variant1) == str(tmp_path)
    assert variant1.endswith(".jpg")
    assert not os.path.exists(variant1)

    with open(variant1, "wb") as f:
        f.write(b"2")
    variant2 = vrije_naam(str(pad))
    assert variant2 not in (str(pad), variant1)
    assert variant2.endswith(".jpg")
    assert not os.path.exists(variant2)

    zonder_ext = tmp_path / "readme"
    zonder_ext.write_bytes(b"x")
    v3 = vrije_naam(str(zonder_ext))
    assert v3 != str(zonder_ext) and not os.path.exists(v3)


def test_trip_voor_en_trip_van_map():
    trips = [
        {"naam": "Taiwan", "van": "2026-08-05", "tot": "2027-02-20", "map": "2026/2026-08 Singapore verblijf"},
        {"naam": "Kuching", "van": "2026-09-24", "tot": "2026-10-01", "map": "2026/2026-09 Maleisië (Kuching)"},
        {"naam": "Kuching uitstap", "van": "2026-09-26", "tot": "2026-09-27", "map": "2026/2026-09 Maleisië (Kuching)/Bako"},
        {"naam": "Spanje", "van": "2025-07-01", "tot": "2025-07-10", "map": "2025/2025-07 Spanje"},
    ]
    # Kortste trip binnen overlappend verblijf wint
    assert trip_voor(trips, "2026-09-24")["naam"] == "Kuching"
    assert trip_voor(trips, "2026-10-01")["naam"] == "Kuching"
    assert trip_voor(trips, "2026-09-27")["naam"] == "Kuching uitstap"
    assert trip_voor(trips, "2026-09-23")["naam"] == "Taiwan"
    assert trip_voor(trips, "2025-07-05")["naam"] == "Spanje"
    assert trip_voor(trips, "2024-01-01") is None
    assert trip_voor(trips, "") is None

    # Langste overeenkomende map wint; vergelijkbare prefix zonder '/' matcht niet
    assert trip_van_map(trips, "2026/2026-09 Maleisië (Kuching)/IMG_1.jpg")["naam"] == "Kuching"
    assert trip_van_map(trips, "2026/2026-09 Maleisië (Kuching)/Bako/IMG_2.jpg")["naam"] == "Kuching uitstap"
    assert trip_van_map(trips, "2026\\2026-09 Maleisië (Kuching)\\IMG_3.jpg")["naam"] == "Kuching"
    assert trip_van_map(trips, "2026/2026-09 Maleisië (Kuching) 2/IMG_4.jpg") is None
    assert trip_van_map(trips, "2025/IMG_5.jpg") is None
    assert trip_van_map(trips, "") is None


def test_media_vervang_retry_en_falen(tmp_path, monkeypatch):
    bron = tmp_path / "bron.jpg"
    doel = tmp_path / "doel.jpg"
    bron.write_bytes(b"nieuw")
    doel.write_bytes(b"oud")

    echte_replace = os.replace
    poging = {"n": 0}
    wachten = []
    monkeypatch.setattr(time, "sleep", lambda s: wachten.append(s))

    def haper_twee_keer(src, dst):
        poging["n"] += 1
        if poging["n"] <= 2:
            raise PermissionError("bezet")
        return echte_replace(src, dst)

    monkeypatch.setattr(os, "replace", haper_twee_keer)
    assert media.vervang(str(bron), str(doel), pogingen=5) is True
    assert poging["n"] == 3
    assert wachten == [0.25, 0.5]
    assert doel.read_bytes() == b"nieuw"
    assert not bron.exists()

    bron2 = tmp_path / "bron2.jpg"
    doel2 = tmp_path / "doel2.jpg"
    bron2.write_bytes(b"nieuw2")
    doel2.write_bytes(b"oud2")
    poging["n"] = 0
    wachten.clear()

    def blijf_falen(src, dst):
        poging["n"] += 1
        raise PermissionError("blijvend bezet")

    monkeypatch.setattr(os, "replace", blijf_falen)
    assert media.vervang(str(bron2), str(doel2), pogingen=3) is False
    assert poging["n"] == 3
    assert doel2.read_bytes() == b"oud2"
    assert bron2.exists()


def test_datumcheck_werk_lijst_bij(tmp_path):
    werkmap = tmp_path / "werk"
    werkmap.mkdir()
    # Zonder bestaand datumcheck.json mag werk_lijst_bij niet crashen
    datumcheck.werk_lijst_bij(str(werkmap), ["/a/1.jpg"])

    lijstpad = werkmap / "datumcheck.json"
    lijstpad.write_text(
        json.dumps({
            "items": [
                {"bestand": "/bib/a.jpg", "categorie": "auto"},
                {"bestand": "/bib/b.jpg", "categorie": "voorstel"},
                {"bestand": "/bib/c.jpg", "categorie": "handmatig"},
            ],
            "samenvatting": {"klopt": 4, "automatisch": 1, "voorstel": 1, "handmatig": 1},
        }),
        encoding="utf-8",
    )
    datumcheck.werk_lijst_bij(str(werkmap), ["/bib/a.jpg", "/bib/niet-in-lijst.jpg"])
    over = json.loads(lijstpad.read_text(encoding="utf-8"))
    assert [i["bestand"] for i in over["items"]] == ["/bib/b.jpg", "/bib/c.jpg"]
    assert over["samenvatting"] == {"klopt": 5, "automatisch": 0, "voorstel": 1, "handmatig": 1}
