"""19 dec: plaats en land bij 'Gegevens aanpassen' foutbestendig en eenduidig.
Elke schrijfwijze wordt herkend (Nederlands, Engels, plaatselijk: Munich/Muenchen/München), opgeslagen wordt één
standaardnaam: de Nederlandse naam als die gangbaar is (kern/nl_steden.txt, landen.txt), anders de GeoNames-naam.
Bronnen: landen.txt + landcodes.txt (Nederlands), landnamen.txt (andere namen voor landen), steden.csv (GeoNames,
CC BY 4.0, steden >= 15.000 inwoners; opnieuw maken met tools/maak_steden.py), plus wat je eerder gebruikte
(<werkmap>/plaatsen.json) en plaatsen tussen haakjes in tripnamen."""
import difflib, math, os, re, unicodedata
from kern.bestanden import lees_json, schrijf_json_atomair

BESTAND = "plaatsen.json"
HIER = os.path.dirname(__file__)
MAX_KM = 50                                        # verder dan dit van een stad: geen plaats raden
_C = {}                                            # geladen lijsten (één keer per proces)


def _plat(t):
    """Vergelijkbaar maken: kleine letters, zonder accenten, ue/oe als u/o, spaties en streepjes gelijk."""
    t = unicodedata.normalize("NFKD", (t or "").strip().lower().replace("ß", "ss"))
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[\s\-_'.]+", " ", t).strip()
    return t.replace("ue", "u").replace("oe", "o") if len(t) > 3 else t


def _regels(naam):
    with open(os.path.join(HIER, naam), encoding="utf-8") as f:
        return [r.rstrip("\n") for r in f if r.strip() and not r.startswith("#")]


def _landen():
    if "landen" not in _C:
        codes = dict(x.split("=", 1) for r in _regels("landcodes.txt") for x in r.split(";") if x)
        alias = {}
        for cc, nl in codes.items():
            alias[_plat(nl)] = cc; alias[_plat(cc)] = cc
        for r in _regels("landnamen.txt"):
            cc, namen = r.split("=", 1)
            for n in namen.split("|"):
                alias.setdefault(_plat(n), cc)
        _C["codes"], _C["alias"] = codes, alias
        _C["landen"] = [r.strip() for r in _regels("landen.txt")]
    return _C["landen"]


def _codes():
    _landen()
    return _C["codes"]


def land_code(tekst):
    _landen()
    return _C["alias"].get(_plat(tekst)) if tekst else None


def land_naam(cc):
    return _codes().get(cc, cc)


def _steden():
    """[(naam, lat, lon, landcode, inwoners, andere schrijfwijzen)], grootste eerst; plus index op _plat(naam)."""
    if "steden" not in _C:
        uit, index = [], {}
        for r in _regels("steden.csv"):
            n, la, lo, cc, pop, alts = r.split(";", 5)
            s = (n, float(la), float(lo), cc, int(pop), tuple(a for a in alts.split("|") if a))
            for x in (n,) + s[5]:
                index.setdefault(_plat(x), []).append(len(uit))
            uit.append(s)
        _C["index"], _C["steden"] = index, uit
    return _C["steden"]


def _vind_stad(tekst, cc=None):
    """Stad bij deze schrijfwijze; met landcode eerst in dat land. Geeft (stad, in_ander_land) of (None, False)."""
    st = _steden()
    # 31 dec: Bordeaux heet ergens ook 'Porto' en is groter; wie echt zo heet gaat voor, tenzij de ander veel groter is (Vienna = Wenen)
    hits = sorted((st[i] for i in _C["index"].get(_plat(tekst), [])), key=lambda s: -s[4] * (4 if _plat(s[0]) == _plat(tekst) else 1))
    if not hits:
        return None, False
    if cc:
        binnen = [s for s in hits if s[3] == cc]
        return (binnen[0], False) if binnen else (hits[0], True)
    return hits[0], False                              # grootste stad met die naam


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


def _lijkt(v, lijst):
    vlak = {}
    for x in lijst:
        vlak.setdefault(_plat(x), x)
    m = difflib.get_close_matches(_plat(v), list(vlak), n=1, cutoff=0.75)
    return vlak[m[0]] if m else None


def herken(cfg, plaats="", land="", trips=()):
    """Wat de app van plaats en land maakt. Sleutels:
    land: standaardnaam of None; land_tip: tikfout-suggestie; land_onbekend: bool;
    plaats: standaardnaam of None; plaats_land: land van die plaats; ander_land: plaats ligt niet in het gekozen land;
    plaats_tip: tikfout-suggestie (in het gekozen land als dat bekend is)."""
    plaats, land = (plaats or "").strip(), (land or "").strip()
    uit = {"land": None, "land_tip": None, "land_onbekend": False,
           "plaats": None, "plaats_land": None, "ander_land": False, "plaats_tip": None}
    b = bekend(cfg, trips)
    cc = None
    if land:
        cc = land_code(land)
        eigen_land = next((x for x in b["landen"] if _plat(x) == _plat(land)), None)
        if cc:
            uit["land"] = land_naam(cc)
        elif eigen_land:
            uit["land"] = eigen_land
        else:
            uit["land_onbekend"], uit["land_tip"] = True, _lijkt(land, b["landen"])
    if plaats:
        eigen = next((x for x in b["plaatsen"] if _plat(x) == _plat(plaats)), None)
        stad, ander = _vind_stad(plaats, cc)
        dorp = punt(plaats, land) if (not stad or ander) and not uit["land_onbekend"] else None   # 31 dec: dorp of bekende plek
        if dorp:
            uit["plaats"], uit["plaats_land"] = dorp[2], dorp[3]
        elif stad and not (eigen and ander):
            uit["plaats"], uit["plaats_land"], uit["ander_land"] = stad[0], land_naam(stad[3]), ander
        elif eigen:
            uit["plaats"] = eigen
        else:
            namen = [s[0] for s in _steden() if not cc or s[3] == cc]
            uit["plaats_tip"] = _lijkt(plaats, b["plaatsen"] + namen)
    return uit


def netjes(cfg, waarde, soort, trips=(), land=""):
    """Standaardnaam als de app hem herkent (Munich -> München, malaysia -> Maleisië), anders netjes getypt."""
    v = re.sub(r"\s+", " ", (waarde or "").strip())
    if not v:
        return ""
    h = herken(cfg, "" if soort == "land" else v, v if soort == "land" else land, trips)
    if soort == "land" and h["land"]:
        return h["land"]
    if soort != "land" and h["plaats"]:
        return h["plaats"]
    return v.title() if v.islower() else v


def controleer(cfg, plaats="", land="", trips=()):
    """Waarschuwingen (tekst) voor de proef."""
    h, uit = herken(cfg, plaats, land, trips), []
    if h["land_onbekend"]:
        uit.append(f"Land '{land}' ken ik niet." + (f" Bedoel je '{h['land_tip']}'?" if h["land_tip"] else ""))
    if h["ander_land"]:
        uit.append(f"{h['plaats']} ligt in {h['plaats_land']}, niet in {h['land'] or land}.")
    if h["plaats_tip"]:
        uit.append(f"Plaats '{plaats}' is nieuw. Bedoel je '{h['plaats_tip']}'?")
    return uit


def zoek(cfg, tekst, n=15, trips=(), land=""):
    """Suggesties: eerst je eigen plaatsen, dan steden (in het gekozen land, grootste eerst) waarvan de naam zo
    begint; daarna steden waarvan een andere schrijfwijze zo begint (vanaf 3 letters)."""
    t = _plat(tekst)
    if not t:
        return []
    cc = land_code(land) if land else None
    uit, gezien = [], set()
    for x in bekend(cfg, trips)["plaatsen"]:
        if _plat(x).startswith(t) and _plat(x) not in gezien:
            uit.append({"naam": x, "land": None}); gezien.add(_plat(x))
    for alleen_naam in (True, False):
        if not alleen_naam and len(t) < 3:
            break
        for s in _steden():
            if len(uit) >= n:
                return uit
            if (cc and s[3] != cc) or (_plat(s[0]), s[3]) in gezien or _plat(s[0]) in gezien:
                continue
            if any(_plat(x).startswith(t) for x in ((s[0],) if alleen_naam else s[5])):
                uit.append({"naam": s[0], "land": land_naam(s[3])}); gezien.add((_plat(s[0]), s[3]))
    return uit[:n]


def punt(plaats, land=""):
    """31 dec: (lat, lon, naam, land) van het midden van een getypte plaats, of None. Bij twijfel (ander land, of meerdere dorpen
    met die naam) liever niets dan een verkeerd punt op de kaart."""
    if not (plaats or "").strip():
        return None
    cc = land_code(land)
    if (land or "").strip() and not cc:
        return None
    stad, ander = _vind_stad(plaats, cc)
    if stad and not ander:
        return stad[1], stad[2], stad[0], land_naam(stad[3])
    for r in _regels("plekken_eigen.txt"):
        namen, la, lo, _, c = r.split(";")
        if _plat(plaats) in map(_plat, namen.split("|")) and cc in (None, c.strip()):
            return float(la), float(lo), namen.split("|")[0], land_naam(c.strip())
    if "dorpen" not in _C:                         # dorpen vanaf 1.000 inwoners
        from kern import plekken
        d = {}
        for r in plekken._laad()["klein"]:
            d.setdefault(_plat(r[0]), []).append(r)
        _C["dorpen"] = d
    raak = [r for r in _C["dorpen"].get(_plat(plaats), []) if cc in (None, r[3])]
    if len(raak) != 1 or stad and not cc:
        return None
    return float(raak[0][1]), float(raak[0][2]), raak[0][0], land_naam(raak[0][3])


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
    return {"plaats": best[0], "land": land_naam(best[3])} if best else {"plaats": None, "land": None}
