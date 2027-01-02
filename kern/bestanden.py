"""De enige plek die bestanden verplaatst of kopieert. Overschrijft nooit; er is geen wis-functie."""
import errno, contextlib, json, os, shutil, threading, time
from datetime import datetime

_log_lock = threading.Lock()


class Bezet(Exception):
    """Een ander heeft het slot, en we wilden daar niet langer op wachten."""


class Slot:
    """Eén tegelijk, ook tussen LTC-app en LTC Foto's (30 dec: twee programma's op dezelfde foto's). Gebruik: with SLOT(cfg): ...
    Binnen één draad mag het in elkaar. Stopt een app of valt hij om, dan geeft Windows het slot vanzelf vrij."""
    def __init__(self, naam):
        self.naam, self._draad, self._diep, self._f = naam, threading.RLock(), 0, None

    @contextlib.contextmanager
    def __call__(self, cfg, wachten=None):
        """wachten: hooguit zoveel seconden, daarna Bezet. None = tot het vrij is."""
        eind = None if wachten is None else time.monotonic() + wachten
        if not self._draad.acquire(timeout=-1 if wachten is None else wachten):
            raise Bezet(self.naam)
        try:
            if not self._diep:
                self._f = self._pak(os.path.join(cfg["werkmap"], self.naam), eind)
            self._diep += 1
            try:
                yield
            finally:
                self._diep -= 1
                if not self._diep:
                    if os.name == "nt":                      # zelf vrijgeven: na alleen sluiten kan Windows dat iets later doen
                        import msvcrt
                        with contextlib.suppress(OSError):
                            msvcrt.locking(self._f, msvcrt.LK_UNLCK, 1)
                    os.close(self._f)
                    self._f = None
        finally:
            self._draad.release()

    def _pak(self, pad, eind):
        os.makedirs(os.path.dirname(pad), exist_ok=True)
        f = os.open(pad, os.O_RDWR | os.O_CREAT)
        while True:
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(f, msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return f
            except OSError:
                if eind is not None and time.monotonic() >= eind:
                    os.close(f)
                    raise Bezet(self.naam) from None
                time.sleep(0.05)

    def vrij(self, cfg):
        """Is het nu vrij? Kort wachten, want een ander kan op hetzelfde moment ook even kijken."""
        try:
            with self(cfg, 0.3):
                return True
        except Bezet:
            return False


SLOT = Slot("bibliotheek.slot")          # wie bestanden in de bibliotheek verplaatst, vervangt of terugzet
ACTIE = Slot("actie.slot")               # er loopt een actie uit de LTC-app. Bewerkingen opslaan wacht hier niet op (bewerken._plaats)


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


def waar_naartoe(log, pad, sinds):
    """Waar staat dit bestand nu, volgens het logboek van verplaatsingen vanaf `sinds`? None als het niet verplaatst is."""
    nu, k = None, lambda p: os.path.normcase(os.path.realpath(p))
    try:
        with open(log, encoding="utf-8") as f:
            for r in f:
                d = r.rstrip("\n").split("\t")
                if len(d) == 4 and d[1] == "verplaatst" and d[0] >= f"{datetime.fromtimestamp(sinds):%Y-%m-%d %H:%M:%S}" and k(d[2]) == k(nu or pad):
                    nu = d[3]
    except (OSError, TypeError):
        pass
    return nu


def veilig_verplaatsen(src, doelmap, log=None, naam=None):
    """Verplaats src naar doelmap (naam blijft, of ' (2)' bij conflict). Geeft het nieuwe pad."""
    os.makedirs(doelmap, exist_ok=True)
    doelnaam = naam or os.path.basename(src)
    if os.path.normcase(os.path.realpath(os.path.join(doelmap, doelnaam))) == os.path.normcase(os.path.realpath(src)):
        return src                               # staat er al: niets doen
    grootte = os.path.getsize(src)
    dst = vrije_naam(os.path.join(doelmap, naam or os.path.basename(src)))
    for poging in range(6):
        try:
            os.rename(src, dst)                  # zelfde schijf: in één keer
            break
        except PermissionError:                  # Windows: virusscanner of een lezer houdt hem even vast. Niet kopiëren: dan staat hij op twee plekken
            if poging == 5:
                raise
            time.sleep(0.1 * (poging + 1))
        except OSError as e:
            if e.errno != errno.EXDEV:
                raise
            shutil.move(src, dst)                # andere schijf: kopie + bron weg na kopie
            break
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
