"""Triplijst (trips.json). Een trip: van, tot (JJJJ-MM-DD), map (relatief aan de bibliotheek),
locatie (lat, lon, plaats, land) of null bij trips met meerdere plekken, tz (bijv. Asia/Manila)."""
import re
from kern.bestanden import lees_json, schrijf_json_atomair

THUIS_TZ = "Europe/Amsterdam"
_ONGELDIG = re.compile(r'[<>:"|?*\x00-\x1f]')


VOORSTEL = "trips_voorstel_2026-12-11.json"    # 16 dec: Claude's voorstel van 11 dec; nu alleen nog tijdzonebron


def laad(pad):
    return lees_json(pad, []) or []


def map_voor(naam, van):
    """16 dec: de map volgt uit naam + begindatum: JJJJ/JJJJ-MM Naam."""
    return f"{van[:4]}/{van[:7]} {naam.strip()}"


def naam_van(t):
    """Naam van een trip: veld 'naam', anders uit de map (deel na 'JJJJ-MM ')."""
    if (t.get("naam") or "").strip():
        return t["naam"].strip()
    laatste = t.get("map", "").replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
    return re.sub(r"^\d{4}-\d{2} ", "", laatste)


def migreer(trips_pad):
    """Eenmalig (16 dec): het oude voorstel apart zetten als tijdzonebron, Idries' eigen lijst begint leeg.
    Doet niets als het voorstel-bestand al bestaat. Geeft True als er gemigreerd is."""
    import os, shutil
    doel = os.path.join(os.path.dirname(trips_pad), VOORSTEL)
    if os.path.exists(doel) or not os.path.exists(trips_pad):
        return False
    shutil.copy2(trips_pad, doel)
    schrijf_json_atomair(trips_pad, [])
    return True


def vul_tijdzone(trips):
    """Lege tijdzone invullen: uit de coördinaten als die er zijn, anders thuis (Nederland)."""
    for t in trips:
        if not (t.get("tz") or "").strip():
            loc = t.get("locatie")
            tz = None
            if loc and "lat" in loc and "lon" in loc:
                from kern.media import tf
                tz = tf().timezone_at(lat=loc["lat"], lng=loc["lon"])
            t["tz"] = tz or THUIS_TZ
    return trips


def bewaar(pad, trips):
    fouten = valideer(vul_tijdzone(trips))
    if fouten:
        raise ValueError("; ".join(fouten))
    schrijf_json_atomair(pad, sorted(trips, key=lambda t: t["van"]))


def trip_voor(trips, datum):
    """Kortste trip waar de datum (JJJJ-MM-DD) in valt: een trip binnen een verblijf wint."""
    kandidaten = [t for t in trips if t["van"] <= datum <= t["tot"]]
    if not kandidaten:
        return None
    return min(kandidaten, key=_dagen)


def _dagen(t):
    from datetime import date
    return (date.fromisoformat(t["tot"]) - date.fromisoformat(t["van"])).days


def trip_van_map(trips, relpad):
    """Bij welke trip hoort een bestand op basis van zijn map? Langste overeenkomende map wint."""
    rel = relpad.replace("\\", "/")
    best = None
    for t in trips:
        m = t["map"].replace("\\", "/").rstrip("/") + "/"
        if rel.startswith(m) and (best is None or len(m) > len(best["map"])):
            best = t
    return best


def valideer(trips):
    from datetime import date
    fouten = []
    for i, t in enumerate(trips, 1):
        naam = t.get("map", f"trip {i}")
        try:
            a, b = date.fromisoformat(t["van"]), date.fromisoformat(t["tot"])
            if a > b:
                fouten.append(f"{naam}: 'van' ligt na 'tot'")
        except (KeyError, ValueError):
            fouten.append(f"{naam}: datum moet JJJJ-MM-DD zijn")
            continue
        if not re.match(r"^\d{4}/", t.get("map", "")) or _ONGELDIG.search(t["map"]) or t["map"].endswith((" ", ".")):
            fouten.append(f"{naam}: map moet beginnen met het jaar (bijv. 2026/2026-09 Davao) en geen tekens als : ? * bevatten")
        try:
            from zoneinfo import ZoneInfo
            ZoneInfo(t.get("tz") or THUIS_TZ)
        except Exception:
            fouten.append(f"{naam}: tijdzone '{t.get('tz')}' bestaat niet (kies uit de lijst, bijv. Asia/Taipei)")
        loc = t.get("locatie")
        if loc and not (-90 <= loc.get("lat", 999) <= 90 and -180 <= loc.get("lon", 999) <= 180):
            fouten.append(f"{naam}: locatie klopt niet")
    for i, t in enumerate(trips):
        for u in trips[i + 1:]:
            if "van" not in t or "van" not in u:
                continue
            overlap = t["van"] < u["tot"] and u["van"] < t["tot"]      # een gedeelde reisdag is geen overlap
            genest = (t["van"] <= u["van"] and u["tot"] <= t["tot"]) or (u["van"] <= t["van"] and t["tot"] <= u["tot"])
            if overlap and not genest:
                fouten.append(f"{t['map']} en {u['map']} overlappen gedeeltelijk")
    return fouten
