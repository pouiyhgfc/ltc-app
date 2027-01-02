"""Triplijst (trips.json). Een trip: van, tot (JJJJ-MM-DD), map (relatief aan de bibliotheek),
locatie (lat, lon, plaats, land) of null bij trips met meerdere plekken, tz (bijv. Asia/Kuching)."""
import os, re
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


_NAAM_FOUT = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def _met_bestanden(pad):
    return any(fs for _, _, fs in os.walk(pad))


def _staat_nu_in(t, bib):
    """De map waar de foto's van deze trip nu echt staan: de oude zolang de verhuizing ('was') nog niet gedaan is."""
    return t["was"] if t.get("was") and bib and _met_bestanden(os.path.join(bib, *t["was"].split("/"))) else t["map"]


def bewaar_lijst(pad, rijen, bib=None):
    """Trips-scherm (16 dec): rijen {naam, van, tot}; lege rijen tellen niet. Map volgt uit naam + van.
    Fout -> ValueError met uitleg; dan wordt niets bewaard.
    2 jan: een rij uit het scherm zegt met 'was' welke map hij had. Wordt dat een andere map, dan onthoudt de trip in 'was'
    waar zijn foto's nog staan; Trips bijwerken verhuist die map en haalt 'was' weg (verhuisd)."""
    lijst, fouten = [], []
    vorige = {t.get("map"): t for t in laad(pad)}
    zelfde = lambda m: m.casefold()                           # Windows: andere hoofdletters = dezelfde map
    for r in rijen:
        naam = (r.get("naam") or "").strip() or (naam_van(r) if r.get("map") else "")
        if not (naam or r.get("van") or r.get("tot")):
            continue
        if not naam or _NAAM_FOUT.search(naam) or naam.endswith("."):
            fouten.append(f"'{naam}': geef een naam zonder / \\ : * ? \" < > |")
            continue
        t = {"naam": naam, "van": r.get("van") or "", "tot": r.get("tot") or "", "map": map_voor(naam, r.get("van") or "0000-00")}
        oud = vorige.get(r.get("was"))
        nu = _staat_nu_in(oud, bib) if oud else t["map"]
        if oud and bib and zelfde(oud["map"]) != zelfde(t["map"]) and not os.path.isdir(bib):
            fouten.append("De Fotobibliotheek is nu niet bereikbaar, dus een trip een andere naam geven kan even niet")
        if zelfde(nu) != zelfde(t["map"]) and bib and _met_bestanden(os.path.join(bib, *nu.split("/"))):
            t["was"] = nu
        # halve verhuizing: in allebei de mappen staat iets. Eerst afmaken, ook als je toch de oude naam terug wilt
        if oud and nu != oud["map"] and zelfde(oud["map"]) != zelfde(t["map"]) and _met_bestanden(os.path.join(bib, *oud["map"].split("/"))):
            fouten.append(f"{naam_van(oud)} moet nog verhuizen uit de map '{nu}'. Klik eerst op Starten en geef daarna pas weer een andere naam")
        lijst.append(t)
    mappen = [zelfde(t["map"]) for t in lijst]
    dubbel = sorted({t["map"] for t in lijst if mappen.count(zelfde(t["map"])) > 1})
    if dubbel:
        fouten.append("Twee trips met dezelfde map: " + ", ".join(dubbel))
    for t in lijst:                                          # namen doorschuiven of wisselen: eerst de ene verhuizen, anders komen twee trips in één map
        for u in lijst:
            if u is not t and u.get("was") and zelfde(u["was"]) == zelfde(t["map"]):
                fouten.append(f"In de map '{t['map']}' staan nu nog de foto's van {u['naam']}. Geef eerst alleen {u['naam']} zijn nieuwe naam, "
                              f"klik op Opslaan en Starten, en geef daarna pas een andere trip de naam {t['naam']}")
    if fouten:
        raise ValueError("; ".join(fouten))
    bewaar(pad, lijst)
    return lijst


def verhuisd(pad, bib):
    """Een oude map die nu leeg of weg is, telt niet meer mee. Zo haalt een latere map met die naam nooit iets leeg.
    Loopt vóór en na Trips bijwerken, bij het openen van Trips en vóór elke actie op mappen in de bibliotheek."""
    if not os.path.isdir(bib):                               # schijf even weg: niets vergeten
        return
    lijst = laad(pad)
    klaar = [t for t in lijst if t.get("was") and _staat_nu_in(t, bib) == t["map"]]
    for t in klaar:
        del t["was"]
    if klaar:
        schrijf_json_atomair(pad, lijst)


def overzicht(pad, bib):
    """Voor het Trips-scherm: naam, van, tot, map en het aantal foto's dat nu direct in die map staat."""
    from kern.media import FOTO, VIDEO
    uit = []
    for t in laad(pad):
        m = os.path.join(bib, *t["map"].split("/"))
        n = sum(1 for f in os.listdir(m) if os.path.splitext(f)[1].lower() in FOTO | VIDEO) if os.path.isdir(m) else 0
        uit.append({"naam": naam_van(t), "van": t["van"], "tot": t["tot"], "map": t["map"], "foto_s": n})
    return uit


def migreer(trips_pad):
    """Eenmalig (16 dec): het oude voorstel apart zetten als tijdzonebron, je eigen lijst begint leeg.
    Doet niets als het voorstel-bestand al bestaat. Geeft True als er gemigreerd is."""
    import shutil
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
            fouten.append(f"{naam}: map moet beginnen met het jaar (bijv. 2026/2026-09 Kuching) en geen tekens als : ? * bevatten")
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
