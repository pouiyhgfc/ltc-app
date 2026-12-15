"""Windows: os.replace faalt (WinError 5/32) zolang een lezer (logboek/status) het doelbestand open heeft.
schrijf_json_atomair moet dat even opnieuw proberen in plaats van de actie op 'fout' te zetten."""
import json, os
import pytest
from kern import bestanden


def test_vervangen_probeert_opnieuw_bij_tijdelijke_blokkade(tmp_path, monkeypatch):
    echt = os.replace
    pogingen = {"n": 0}

    def bezet(src, dst):
        pogingen["n"] += 1
        if pogingen["n"] <= 3:
            raise PermissionError(13, "Het proces heeft geen toegang tot het bestand")
        return echt(src, dst)

    monkeypatch.setattr(bestanden.os, "replace", bezet)
    pad = str(tmp_path / "taak.json")
    bestanden.schrijf_json_atomair(pad, {"fase": "klaar"})
    assert json.load(open(pad, encoding="utf-8")) == {"fase": "klaar"}
    assert pogingen["n"] == 4
    assert not [f for f in os.listdir(tmp_path) if f.endswith(".tmp")]


def test_blijvende_blokkade_geeft_gewoon_de_fout(tmp_path, monkeypatch):
    def altijd_bezet(src, dst):
        raise PermissionError(13, "bezet")

    monkeypatch.setattr(bestanden.os, "replace", altijd_bezet)
    monkeypatch.setattr(bestanden.time, "sleep", lambda s: None)
    with pytest.raises(PermissionError):
        bestanden.schrijf_json_atomair(str(tmp_path / "taak.json"), {"a": 1})
