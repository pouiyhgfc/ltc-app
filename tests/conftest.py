import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import json, os, sys, shutil
os.environ.setdefault("LTC_GEEN_OPWARMEN", "1")   # tests starten de app als server: geen achtergrond-opwarmen
import pytest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HIER))


def nep_telefoon(tmp, staat="device", **extra):
    """Maakt een nagebootste telefoon: map + state.json. Geeft (cfg-adb, dir) terug."""
    d = os.path.join(tmp, "neptel")
    os.makedirs(os.path.join(d, "telefoon"), exist_ok=True)
    zet_staat(d, staat, **extra)
    return [sys.executable, os.path.join(HIER, "nep_adb.py")], d


def zet_staat(d, staat, **extra):
    st = {"staat": staat, "model": "Redmi_Note_15_Pro_5G", "serial": "ABC123"}
    p = os.path.join(d, "state.json")
    if os.path.exists(p):
        oud = json.load(open(p))
        st = {**oud, "staat": staat}
    st.update(extra)
    json.dump(st, open(p, "w"))


@pytest.fixture
def neptel(tmp_path, monkeypatch):
    adb, d = nep_telefoon(str(tmp_path))
    monkeypatch.setenv("NEP_ADB_DIR", d)
    return adb, d


def telbestand(d, rel, inhoud=b"x" * 1000, mtime=None):
    p = os.path.join(d, "telefoon", rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "wb").write(inhoud)
    if mtime:
        os.utime(p, (mtime, mtime))
    return p


@pytest.fixture
def omgeving(tmp_path, neptel):
    """Lege bibliotheek + nep-telefoon + Ctx, voor tests van telefoon-acties."""
    from kern.config import laad_config
    from testdata import cfg_voor
    import app as appmod
    adb, d = neptel
    cfgpad = tmp_path / "config.json"
    cfgpad.write_text(json.dumps({**cfg_voor(str(tmp_path)), "adb": adb, "telefoon_mappen": ["DCIM/Camera"]}), encoding="utf-8")
    cfg = laad_config(str(cfgpad))
    for k in ("bibliotheek", "import", "twijfel", "quarantaine"):
        os.makedirs(cfg[k], exist_ok=True)
    return appmod.Ctx(cfg), d
