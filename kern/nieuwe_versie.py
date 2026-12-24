"""Bijwerken vanuit de app (25 dec): kijkt hooguit één keer per dag op GitHub of er een nieuwere uitgave is.
Er gaat niets over je foto's mee; het is een gewone opvraging van een openbare pagina. Alleen bij een geïnstalleerde app."""
import hashlib, json, os, re, subprocess, tempfile, threading, time, urllib.request
from kern import plek

REPO = "pouiyhgfc/ltc-app"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
BESTAND = "LTC-Setup.exe"
DAG = 24 * 3600
_LOCK = threading.Lock()
_STAND = {"bezig": False, "deel": 0, "fout": None}


def nummers(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3])


def _haal():
    r = urllib.request.Request(API, headers={"User-Agent": "LTC-app", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(r, timeout=10) as f:
        d = json.load(f)
    a = next((x for x in d.get("assets", []) if x["name"] == BESTAND), None)
    if not a or not a["browser_download_url"].startswith(f"https://github.com/{REPO}/releases/download/"):
        return None
    return {"versie": d["tag_name"].lstrip("v"), "tekst": (d.get("body") or "")[:1500], "url": a["browser_download_url"],
            "som": (a.get("digest") or "").removeprefix("sha256:"), "mb": round(a["size"] / 1e6)}


def kijk(hier, werkmap, nu=None):
    """{"versie": huidige, "nieuw": {...} of None}. Geen internet of iets anders mis: gewoon niets melden."""
    eigen = plek.versie(hier)
    uit = {"versie": eigen, "nieuw": None, **_STAND}
    if not eigen:
        return uit
    pad, nu = os.path.join(werkmap, "nieuwe_versie.json"), nu or time.time()
    with _LOCK:
        try:
            d = json.load(open(pad, encoding="utf-8"))
        except (OSError, ValueError):
            d = {}
        if nu - d.get("t", 0) > DAG or nu < d.get("t", 0):
            try:
                d = {"t": nu, "uitgave": _haal()}
            except Exception:
                d = {"t": nu - DAG + 3600, "uitgave": d.get("uitgave")}      # over een uur nog eens
            try:
                with open(pad, "w", encoding="utf-8") as f:
                    json.dump(d, f)
            except OSError:
                pass
    u = d.get("uitgave")
    if u and nummers(u["versie"]) > nummers(eigen):
        uit["nieuw"] = {k: u[k] for k in ("versie", "tekst", "mb")}
    return uit


def installeer(hier, werkmap, start, sluit):
    """Downloaden, controlesom vergelijken, installer stil starten en de app sluiten. De installer opent hem daarna weer."""
    d = json.load(open(os.path.join(werkmap, "nieuwe_versie.json"), encoding="utf-8")).get("uitgave")
    if not d or nummers(d["versie"]) <= nummers(plek.versie(hier)):
        raise ValueError("Er is geen nieuwere versie.")
    if len(d["som"]) != 64:
        raise ValueError("De nieuwe versie heeft geen controlesom. Download hem zelf van GitHub.")
    with _LOCK:
        if _STAND["bezig"]:
            return
        _STAND.update(bezig=True, deel=0, fout=None)

    def doe():
        try:
            doel = os.path.join(tempfile.mkdtemp(prefix="ltc-"), BESTAND)
            h, al = hashlib.sha256(), 0
            with urllib.request.urlopen(urllib.request.Request(d["url"], headers={"User-Agent": "LTC-app"}), timeout=60) as r, open(doel, "wb") as f:
                totaal = int(r.headers.get("Content-Length") or 0)
                while b := r.read(1 << 20):
                    f.write(b); h.update(b); al += len(b)
                    _STAND["deel"] = round(100 * al / totaal) if totaal else 0
            if h.hexdigest() != d["som"]:
                raise ValueError("de download is beschadigd")
            subprocess.Popen([doel, "/SILENT", "/NORESTART", "/SUPPRESSMSGBOXES", f"/START={start}"], close_fds=True)
            time.sleep(1)
            sluit()
        except Exception as e:
            _STAND.update(fout=f"Bijwerken lukte niet: {e}. Er is niets veranderd.")
        finally:
            _STAND["bezig"] = False
    threading.Thread(target=doe, daemon=True).start()
