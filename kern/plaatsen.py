"""19 dec: plaats en land bij 'Gegevens aanpassen' foutbestendig maken.
Bekende namen = vaste landenlijst (landen.txt, Nederlands) + wereldlijst steden >= 15.000 inwoners (steden.csv,
GeoNames CC BY 4.0) + wat je eerder gebruikte (<werkmap>/plaatsen.json) + plaatsen tussen haakjes in tripnamen.
Waarschuwt bij een naam die op een bekende lijkt; vindt de dichtstbijzijnde stad bij een GPS-punt."""
import difflib, json, math, os, re, unicodedata
from kern.bestanden import lees_json, schrijf_json_atomair

BESTAND = "plaatsen.json"
_LANDEN = None


def _landen():
    global _LANDEN
    if _LANDEN is None:
        with open(os.path.join(os.path.dirname(__file__), "landen.txt"), encoding="utf-8") as f:
            _LANDEN = [r.strip() for r in f if r.strip()]
    return _LANDEN


HIER = os.path.dirname(__file__)
NL_NAMEN = {"The Hague": "Den Haag"}               # GeoNames gebruikt soms de Engelse naam
MAX_KM = 50                                        # verder dan dit van een stad: geen plaats raden
_STEDEN = None                                     # [(naam, lat, lon, landcode, inwoners)], grootste eerst
_CODES = None                                      # landcode -> Nederlandse naam


def _plat(t):
    return "".join(c for c in unicodedata.normalize("NFKD", t.lower()) if not unicodedata.combining(c))


def _codes():
    global _CODES
    if _CODES is None:
        with open(os.path.join(HIER, "landcodes.txt"), encoding="utf-8") as f:
            _CODES = dict(x.split("=", 1) for r in f for x in r.strip().split(";") if x)
    return _CODES


def _steden():
    global _STEDEN
    if _STEDEN is None:
        uit = []
        with open(os.path.join(HIER, "steden.csv"), encoding="utf-8") as f:
            for r in f:
                if r.startswith("#"):
                    continue
                n, la, lo, cc, pop = r.rstrip("\n").split(";")
                uit.append((NL_NAMEN.get(n, n), float(la), float(lo), cc, int(pop)))
        _STEDEN = uit
    return _STEDEN


def _land(cc):
    return _codes().get(cc, cc)


def _steden_in(land):
    if not land:
        return [s[0] for s in _steden()]
    codes = {c for c, n in _codes().items() if n.lower() == land.lower()}
    return [s[0] for s in _steden() if s[3] in codes]


def zoek(cfg, tekst, n=15, trips=()):
    """Suggesties voor het plaatsveld: eerst je eigen plaatsen, dan steden (grootste eerst) die zo beginnen."""
    t = _plat((tekst or "").strip())
    if not t:
        return []
    uit, gezien = [], set()
    for x in bekend(cfg, trips)["plaatsen"]:
        if _plat(x).startswith(t) and x.lower() not in gezien:
            uit.append({"naam": x, "land": None}); gezien.add(x.lower())
    for naam, _, _, cc, _ in _steden():
        if len(uit) >= n:
            break
        if _plat(naam).startswith(t) and (naam.lower(), cc) not in gezien:
            uit.append({"naam": naam, "land": _land(cc)}); gezien.add((naam.lower(), cc))
    return uit[:n]


def bij_gps(lat, lon):
    """Dichtstbijzijnde stad (>= 15.000 inwoners) binnen MAX_KM, met het land in het Nederlands."""
    best, afst = None, MAX_KM
    k = math.cos(math.radians(lat))
    for s in _steden():
        if abs(s[1] - lat) > 1 or abs((s[2] - lon + 180) % 360 - 180) > 1.5:
            continue
        d = 111.2 * math.hypot(s[1] - lat, ((s[2] - lon + 180) % 360 - 180) * k)
        if d < afst:
            best, afst = s, d
    return {"plaats": best[0], "land": _land(best[3])} if best else {"plaats": None, "land": None}


def _eigen(cfg):
    d = lees_json(os.path.join(cfg["werkmap"], BESTAND), {}) or {}
    return {"plaatsen": list(d.get("plaatsen") or []), "landen": list(d.get("landen") or [])}


def bekend(cfg, trips=()):
    e = _eigen(cfg)
    uit_trips = [m.strip() for t in trips for m in re.findall(r"\(([^)]+)\)", t.get("naam") or "")]
    plaatsen = sorted(set(e["plaatsen"] + uit_trips), key=str.lower)
    landen = sorted(set(_landen() + e["landen"]), key=str.lower)
    return {"plaatsen": plaatsen, "landen": landen}


def onthoud(cfg, plaats="", land=""):
    e = _eigen(cfg)
    veranderd = False
    for k, v in (("plaatsen", (plaats or "").strip()), ("landen", (land or "").strip())):
        if v and v.lower() not in {x.lower() for x in e[k]} and not (k == "landen" and v in _landen()):
            e[k].append(v); veranderd = True
    if veranderd:
        os.makedirs(cfg["werkmap"], exist_ok=True)
        schrijf_json_atomair(os.path.join(cfg["werkmap"], BESTAND), e)


def netjes(cfg, waarde, soort, trips=()):
    """Spaties weg, bekende schrijfwijze overnemen (filipijnen -> Filipijnen), alles-klein -> Hoofdletters."""
    v = re.sub(r"\s+", " ", (waarde or "").strip())
    if not v:
        return ""
    lijst = bekend(cfg, trips)["landen" if soort == "land" else "plaatsen"]
    if soort != "land":
        lijst = lijst + [x for x in _steden_in("") if _plat(x) == _plat(v)]
    for x in lijst:
        if x.lower() == v.lower() or _plat(x) == _plat(v):
            return x
    return v.title() if v.islower() else v


def _lijkt(v, lijst):
    m = difflib.get_close_matches(v.lower(), [x.lower() for x in lijst], n=1, cutoff=0.75)
    return next((x for x in lijst if m and x.lower() == m[0]), None)


def voorstel(cfg, plaats="", land="", trips=()):
    """Suggestie per veld als de naam niet bekend is maar wel op een bekende lijkt."""
    b, uit = bekend(cfg, trips), {"plaats": None, "land": None, "land_onbekend": False}
    if land and land.lower() not in {x.lower() for x in b["landen"]}:
        uit["land"], uit["land_onbekend"] = _lijkt(land, b["landen"]), True
    wereld = _steden_in(land if land and not uit["land_onbekend"] else "")
    if plaats and _plat(plaats) not in {_plat(x) for x in b["plaatsen"] + wereld}:
        uit["plaats"] = _lijkt(plaats, b["plaatsen"] + wereld)
    return uit


def controleer(cfg, plaats="", land="", trips=()):
    """Waarschuwingen (tekst) voor een land dat niet bestaat of een plaats die op een bekende lijkt."""
    v, uit = voorstel(cfg, plaats, land, trips), []
    if v["land_onbekend"]:
        uit.append(f"Land '{land}' ken ik niet." + (f" Bedoel je '{v['land']}'?" if v["land"] else ""))
    if v["plaats"]:
        uit.append(f"Plaats '{plaats}' is nieuw. Bedoel je '{v['plaats']}'?")
    return uit
