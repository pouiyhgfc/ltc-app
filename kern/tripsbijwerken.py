"""Trips bijwerken (16 dec 2026, ontwerp docs/superpowers/specs/2026-12-16-trips-scherm-design.md).
Idries' trips (naam, van, tot) bepalen waar elke foto hoort: in de map van de kortste trip waar zijn dag in valt,
anders los in de jaarmap. Alleen bestanden direct in een jaarmap of direct in een tripmap doen mee;
Albums, Screenshots, _-mappen en submappen van tripmappen blijven staan. Nooit wissen, nooit overschrijven."""
import os, re
from kern import media
from kern.bestanden import veilig_verplaatsen
from kern.trips import map_voor, naam_van, trip_voor

JAAR = re.compile(r"^\d{4}$")
TRIPMAP = re.compile(r"^\d{4}-\d{2} .+")
SYSTEEM = {"desktop.ini", "thumbs.db"}
MEDIA = media.FOTO | media.VIDEO


def _media_in(map_):
    return [os.path.join(map_, f) for f in sorted(os.listdir(map_))
            if os.path.isfile(os.path.join(map_, f)) and f.lower() not in SYSTEEM and os.path.splitext(f)[1].lower() in MEDIA]


def _mappen(bib):
    """(jaarmappen, tripmappen) als relatieve paden met '/'."""
    jaren, trips = [], []
    for j in sorted(os.listdir(bib)) if os.path.isdir(bib) else []:
        if JAAR.match(j) and os.path.isdir(os.path.join(bib, j)):
            jaren.append(j)
            trips += [f"{j}/{s}" for s in sorted(os.listdir(os.path.join(bib, j)))
                      if TRIPMAP.match(s) and os.path.isdir(os.path.join(bib, j, s))]
    return jaren, trips


def kandidaten(bib):
    """Alle bestanden die meedoen (direct in een jaarmap of direct in een tripmap). Ook voor de vingerafdruk."""
    jaren, trips = _mappen(bib)
    return [p for rel in jaren + trips for p in _media_in(os.path.join(bib, *rel.split("/")))]


def _in_submappen(bib, tripmappen):
    n = 0
    for rel in tripmappen:
        top = os.path.join(bib, *rel.split("/"))
        for d, _, fs in os.walk(top):
            if d != top:
                n += sum(1 for f in fs if f.lower() not in SYSTEEM and os.path.splitext(f)[1].lower() in MEDIA)
    return n


def maak_plan(cfg, trips, tz_trips):
    bib = cfg["bibliotheek"]
    lijst = [{**t, "map": map_voor(naam_van(t), t["van"])} for t in trips]
    tripmappen_lijst = {t["map"] for t in lijst}
    jaren, tripmappen = _mappen(bib)
    paden = kandidaten(bib)
    metas = media.exif(cfg["exiftool"], paden) if paden else {}
    items, geen_datum = [], 0
    per_trip = {m: {"nu": 0, "erin": 0, "eruit": 0} for m in sorted(tripmappen_lijst)}
    for p in paden:
        van = os.path.relpath(os.path.dirname(p), bib).replace(os.sep, "/")
        if van in per_trip:
            per_trip[van]["nu"] += 1
        d, _ = media.datum(p, media.meta_van(metas, p), tz_trips)
        if d is None:
            geen_datum += 1
            continue
        dag = d.strftime("%Y-%m-%d")
        t = trip_voor(lijst, dag)
        if not t and JAAR.match(van):
            continue                                  # los in een jaarmap en bij geen trip: jaarmappen niet omgooien
        naar = t["map"] if t else dag[:4]
        if naar == van:
            continue
        uitkomst = "naar jaarmap" if not t else ("in trip" if JAAR.match(van) else "naar andere trip")
        items.append({"bestand": p, "naam": os.path.basename(p), "van_map": van, "naar_map": naar,
                      "doel": os.path.join(bib, *naar.split("/")), "uitkomst": uitkomst,
                      "reden": f"{dag}: {van} -> {naar}"})
        if naar in per_trip:
            per_trip[naar]["erin"] += 1
        if van in per_trip:
            per_trip[van]["eruit"] += 1
    blijft = {"geen datum": geen_datum, "in submap": _in_submappen(bib, tripmappen)}
    tel = {k: sum(1 for i in items if i["uitkomst"] == k) for k in ("in trip", "naar andere trip", "naar jaarmap")}
    oud = sorted(set(tripmappen) - tripmappen_lijst)
    melding = (f"{len(items)} foto's verhuizen." if items else "Alles staat al op de goede plek; er verandert niets.") + \
              (f" {blijft['geen datum']} zonder datum blijven staan." if blijft["geen datum"] else "") + \
              (f" {blijft['in submap']} in submappen van tripmappen blijven staan." if blijft["in submap"] else "") + \
              (f" Oude tripmappen (niet meer in je lijst): {', '.join(oud)}." if oud else "")
    return {"items": items, "per_trip": per_trip, "blijft": blijft, "oude_tripmappen": oud,
            "samenvatting": {"verplaatsen": len(items), **tel, **blijft}, "melding": melding}


def voer_uit(plan, vg, stop, log):
    gedaan = []
    for i, it in enumerate(plan["items"]):
        if stop.is_set():
            break
        if os.path.exists(it["bestand"]):
            gedaan.append({"van": it["bestand"], "naar": veilig_verplaatsen(it["bestand"], it["doel"], log)})
        vg(i + 1, len(plan["items"]), it["naam"])
    # lege tripmappen opruimen (alleen leeg; mag van Idries, 12 dec)
    bronmappen = sorted({os.path.dirname(it["bestand"]) for it in plan["items"] if TRIPMAP.match(os.path.basename(os.path.dirname(it["bestand"])))},
                        key=len, reverse=True)
    for m in bronmappen:
        for d, _, _ in sorted(os.walk(m), key=lambda w: len(w[0]), reverse=True):
            try:
                os.rmdir(d)
            except OSError:
                pass
    over = [m for m in bronmappen if os.path.isdir(m) and not any(it["doel"] == m for it in plan["items"])
            and os.path.basename(m) in {o.rsplit("/", 1)[-1] for o in plan.get("oude_tripmappen", [])}]
    melding = f"{len(gedaan)} foto's verplaatst." + (f" {len(over)} oude tripmappen bleven staan (niet leeg)." if over else "")
    return {"gedaan": gedaan, "melding": melding, "mappen_over": over}
