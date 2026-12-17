from datetime import datetime
import os
import subprocess

import pytest

from kern import quarantaine as qmod


def _zet(pad, data, dt):
    os.makedirs(os.path.dirname(pad), exist_ok=True)
    with open(pad, "wb") as f:
        f.write(data)
    ts = dt.timestamp()
    os.utime(pad, (ts, ts))


def test_overzicht_ontbrekend_en_leeg(tmp_path):
    q = tmp_path / "QUARANTAINE"
    cfg = {"quarantaine": str(q)}

    uit_weg = qmod.overzicht(cfg)
    assert uit_weg["bestaat"] is False
    assert uit_weg["mappen"] == []
    assert uit_weg["totaal_bestanden"] == 0
    assert uit_weg["totaal_bytes"] == 0

    q.mkdir()
    uit_leeg = qmod.overzicht(cfg)
    assert uit_leeg["bestaat"] is True
    assert uit_leeg["mappen"] == []
    assert uit_leeg["totaal_bestanden"] == 0
    assert uit_leeg["totaal_bytes"] == 0


def test_overzicht_mappen_telt_grootte_en_datums(tmp_path):
    q = tmp_path / "QUARANTAINE"
    cfg = {"quarantaine": str(q)}

    _zet(str(q / "Weggegooid" / "2026" / "a.jpg"), b"x" * 100, datetime(2026, 1, 10, 12, 0))
    _zet(str(q / "Weggegooid" / "b.jpg"), b"x" * 250, datetime(2026, 3, 5, 15, 0))
    _zet(str(q / "Voor datumherstel" / "c.jpg"), b"x" * 40, datetime(2025, 12, 1, 9, 0))
    _zet(str(q / "_Dubbel 2026" / "d.jpg"), b"x" * 500, datetime(2026, 9, 20, 18, 0))
    _zet(str(q / "los.txt"), b"x" * 15, datetime(2026, 2, 2, 10, 0))

    uit = qmod.overzicht(cfg)
    assert uit["bestaat"] is True
    assert uit["totaal_bestanden"] == 5
    assert uit["totaal_bytes"] == 905

    per_naam = {m["naam"]: m for m in uit["mappen"]}
    assert set(per_naam) == {"_Dubbel 2026", "Voor datumherstel", "Weggegooid", "(los in quarantaine)"}
    assert per_naam["Weggegooid"] == {
        "naam": "Weggegooid",
        "rel": "Weggegooid",
        "aantal": 2,
        "bytes": 350,
        "oudste": "2026-01-10",
        "nieuwste": "2026-03-05",
    }
    assert per_naam["Voor datumherstel"]["oudste"] == "2025-12-01"
    assert per_naam["(los in quarantaine)"]["rel"] == ""
    assert per_naam["(los in quarantaine)"]["aantal"] == 1


def test_open_in_verkenner_veilig_en_geweigerd(tmp_path, monkeypatch):
    q = tmp_path / "QUARANTAINE"
    cfg = {"quarantaine": str(q)}
    with pytest.raises(ValueError):
        qmod.open_in_verkenner(cfg, "")

    os.makedirs(q / "Weggegooid", exist_ok=True)
    (q / "bestand.jpg").write_bytes(b"x")

    geopend = []
    monkeypatch.setattr(subprocess, "Popen", lambda args, **kw: geopend.append(args))
    monkeypatch.setattr(os, "startfile", lambda pad: geopend.append([pad]), raising=False)

    for fout in ("../buiten", "/etc", "C:/Windows", "bestaat_niet", "bestand.jpg"):
        with pytest.raises(ValueError):
            qmod.open_in_verkenner(cfg, fout)
    assert geopend == []

    r1 = qmod.open_in_verkenner(cfg, "")
    r2 = qmod.open_in_verkenner(cfg, "Weggegooid")
    assert r1["ok"] is True and r1["pad"] == os.path.realpath(str(q))
    assert r2["ok"] is True and r2["pad"] == os.path.realpath(str(q / "Weggegooid"))
    assert len(geopend) == 2


def test_geen_wisfunctie_in_quarantaine():
    src = open(qmod.__file__, encoding="utf-8").read()
    for verboden in ("os.remove", "os.unlink", "os.rmdir", "shutil.rmtree", "shutil.move", "os.rename", "veilig_verplaatsen", "send2trash"):
        assert verboden not in src
