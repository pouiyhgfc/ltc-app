"""De enige plek die bestanden verplaatst of kopieert. Overschrijft nooit; er is geen wis-functie."""
import json, os, shutil, threading, time
from datetime import datetime

_log_lock = threading.Lock()


def vrije_naam(pad):
    if not os.path.exists(pad):
        return pad
    b, e = os.path.splitext(pad)
    i = 2
    while os.path.exists(f"{b} ({i}){e}"):
        i += 1
    return f"{b} ({i}){e}"


def log_regel(log, src, dst, wat="verplaatst"):
    if not log:
        return
    with _log_lock, open(log, "a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}\t{wat}\t{src}\t{dst}\n")


def veilig_verplaatsen(src, doelmap, log=None, naam=None):
    """Verplaats src naar doelmap (naam blijft, of ' (2)' bij conflict). Geeft het nieuwe pad."""
    os.makedirs(doelmap, exist_ok=True)
    doelnaam = naam or os.path.basename(src)
    if os.path.normcase(os.path.realpath(os.path.join(doelmap, doelnaam))) == os.path.normcase(os.path.realpath(src)):
        return src                               # staat er al: niets doen
    grootte = os.path.getsize(src)
    dst = vrije_naam(os.path.join(doelmap, naam or os.path.basename(src)))
    try:
        os.rename(src, dst)                      # zelfde schijf: in één keer
    except OSError:
        shutil.move(src, dst)                    # andere schijf: kopie + bron weg na kopie
    if os.path.getsize(dst) != grootte:
        raise IOError(f"Grootte klopt niet na verplaatsen: {dst}")
    log_regel(log, src, dst)
    return dst


def veilig_kopieren(src, dst, log=None):
    """Kopieer via dst.part, controleer grootte, hernoem. Weigert als dst al bestaat."""
    if os.path.exists(dst):
        raise FileExistsError(dst)
    os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
    part = dst + ".part"
    shutil.copy2(src, part)
    if os.path.getsize(part) != os.path.getsize(src):
        raise IOError(f"Kopie onvolledig: {dst}")
    if os.path.exists(dst):
        raise FileExistsError(dst)
    os.replace(part, dst)
    log_regel(log, src, dst, "gekopieerd")
    return dst


def schrijf_json_atomair(pad, data):
    tmp = f"{pad}.{os.getpid()}-{threading.get_ident()}.tmp"   # eigen naam per schrijver
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    # Windows weigert vervangen zolang een lezer (logboek/status, virusscanner) het doel open heeft
    # (WinError 5/32). Dat duurt milliseconden: even opnieuw proberen, maximaal ~2 s.
    for poging in range(40):
        try:
            os.replace(tmp, pad)
            return
        except PermissionError:
            if poging == 39:
                raise
            time.sleep(0.05)


def lees_json(pad, standaard=None):
    try:
        with open(pad, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return standaard


def binnen_bibliotheek(cfg, map_rel):
    """Alleen relatieve mappen binnen de bibliotheek; geen schijfletter, geen absoluut pad, geen .."""
    import re
    m = (map_rel or "").replace("\\", "/")
    if not m or os.path.isabs(m) or m.startswith("/") or re.match(r"^[A-Za-z]:", m) or ".." in m.split("/"):
        raise ValueError("Kies een map in de bibliotheek")
    bib = os.path.realpath(cfg["bibliotheek"])
    doel = os.path.realpath(os.path.join(bib, *m.split("/")))
    if not (doel == bib or doel.startswith(bib + os.sep)):
        raise ValueError("Kies een map in de bibliotheek")
    return doel
