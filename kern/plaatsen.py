"""19 dec: plaats en land bij 'Gegevens aanpassen' foutbestendig maken.
Bekende namen = vaste landenlijst (landen.txt, Nederlands) + wat je eerder gebruikte (<werkmap>/plaatsen.json)
+ plaatsen tussen haakjes in tripnamen ("Filipijnen (Davao)"). Waarschuwt bij een naam die op een bekende lijkt."""
import difflib, json, os, re
from kern.bestanden import lees_json, schrijf_json_atomair

BESTAND = "plaatsen.json"
_LANDEN = None


def _landen():
    global _LANDEN
    if _LANDEN is None:
        with open(os.path.join(os.path.dirname(__file__), "landen.txt"), encoding="utf-8") as f:
            _LANDEN = [r.strip() for r in f if r.strip()]
    return _LANDEN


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
    for x in lijst:
        if x.lower() == v.lower():
            return x
    return v.title() if v.islower() else v


def _lijkt(v, lijst):
    m = difflib.get_close_matches(v.lower(), [x.lower() for x in lijst], n=1, cutoff=0.75)
    return next((x for x in lijst if m and x.lower() == m[0]), None)


def controleer(cfg, plaats="", land="", trips=()):
    """Waarschuwingen (tekst) voor een land dat niet bestaat of een plaats die op een bekende lijkt."""
    b, uit = bekend(cfg, trips), []
    if land and land.lower() not in {x.lower() for x in b["landen"]}:
        s = _lijkt(land, b["landen"])
        uit.append(f"Land '{land}' ken ik niet." + (f" Bedoel je '{s}'?" if s else ""))
    if plaats and plaats.lower() not in {x.lower() for x in b["plaatsen"]}:
        s = _lijkt(plaats, b["plaatsen"])
        if s:
            uit.append(f"Plaats '{plaats}' is nieuw. Bedoel je '{s}'?")
    return uit
