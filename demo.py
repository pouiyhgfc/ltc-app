"""Oefenomgeving: nepbibliotheek, import met lastige gevallen, neptelefoon. Raakt je echte bestanden niet."""
import json, os, shutil, sys, time

HIER = os.path.dirname(os.path.abspath(__file__))


def maak_demo(root, opnieuw=False):
    sys.path.insert(0, os.path.join(HIER, "tests"))
    import testdata
    cfgpad = os.path.join(root, "config.json")
    if os.path.exists(cfgpad) and not opnieuw:
        os.environ["NEP_ADB_DIR"] = os.path.join(root, "neptel")
        return cfgpad
    # Bouwen in een aparte map en pas aan het eind hernoemen: een mislukte poging laat dan geen
    # half data_demo achter (dat gaf eerder een nieuwe data_demo_oud-map bij elke start).
    print("Oefenomgeving wordt gebouwd (eenmalig, ongeveer een halve minuut)...", flush=True)
    bouw = root + "_bouw"
    if os.path.exists(bouw):
        shutil.move(bouw, f"{bouw}_mislukt_{int(time.time())}")
    os.makedirs(bouw)
    _vul(bouw, root, testdata)
    if os.path.exists(root):
        shutil.move(root, root + f"_oud_{int(time.time())}")
    os.rename(bouw, root)
    print("Oefenomgeving klaar.", flush=True)
    os.environ["NEP_ADB_DIR"] = os.path.join(root, "neptel")
    return cfgpad


def _vul(root, eind, testdata):
    """Maakt de oefenomgeving in `root`; paden in config.json wijzen al naar de eindmap `eind`."""
    testdata.maak(root)
    # een paar bestaande dagmappen en fout geplaatste bestanden om datums/dagmappen te kunnen proberen
    bib = os.path.join(root, "Fotobibliotheek")
    dm = os.path.join(bib, "2026", "2026-09 Filipijnen (Davao)", "2026-09-27 Mount Apo")
    os.makedirs(dm, exist_ok=True)
    for i in range(3):
        testdata.plaatje(300 + i).save(os.path.join(dm, f"IMG_20260927_0{i}1500.jpg"), quality=80)
    os.makedirs(os.path.join(bib, "2026"), exist_ok=True)
    testdata.plaatje(310).save(os.path.join(bib, "2026", "IMG-20261004-WA0011.jpg"), quality=70)
    testdata.plaatje(311).save(os.path.join(bib, "2026", "IMG_20260929_181500.jpg"), quality=80)
    testdata.plaatje(312).save(os.path.join(bib, "2025", "screenshot zonder datum.jpg"), quality=80)
    # neptelefoon met een paar nieuwe foto's
    tel = os.path.join(root, "neptel", "telefoon", "DCIM", "Camera")
    os.makedirs(tel)
    for i in range(6):
        testdata.plaatje(400 + i).save(os.path.join(tel, f"IMG_20261203_10{i}000.jpg"), quality=85)
    os.makedirs(os.path.join(root, "neptel", "telefoon", "Pictures", "Fotobibliotheek"))
    json.dump({"staat": "device", "model": "Redmi_Note_15_Pro_5G", "serial": "DEMO01"},
              open(os.path.join(root, "neptel", "state.json"), "w"))
    os.makedirs(os.path.join(root, "Backupschijf"))
    cfg = {**testdata.cfg_voor(eind), "adb": [sys.executable, os.path.join(HIER, "tests", "nep_adb.py")],
           "backup_doel": os.path.join(eind, "Backupschijf"), "trips": os.path.join(eind, "trips.json"),
           "telefoon_mappen": ["DCIM/Camera"]}
    json.dump(testdata.TRIPS, open(os.path.join(root, "trips.json"), "w"), indent=1)
    json.dump(cfg, open(os.path.join(root, "config.json"), "w"), indent=1)   # als laatste: map is compleet


if __name__ == "__main__":
    print(maak_demo(os.path.join(HIER, "data_demo"), opnieuw=True))
