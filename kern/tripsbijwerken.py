"""Trips bijwerken (16 dec 2026; 2 jan 2027: wat in een map staat, blijft daar).
Losse foto's in een jaarmap gaan naar de map van de kortste trip waar hun dag in valt. Wat al in een map staat,
heb jij daar gezet of laten staan: dat blijft, ook als de datum niet bij die trip past. Eén uitzondering: krijgt een
trip in het scherm Trips een andere mapnaam, dan verhuist zijn hele map mee. Nooit wissen, nooit overschrijven."""
import os, re
from kern import media
from kern.bestanden import veilig_verplaatsen
from kern.trips import map_voor, naam_van, trip_voor

JAAR = re.compile(r"^\d{4}$")
SYSTEEM = {"desktop.ini", "thumbs.db"}
MEDIA = media.FOTO | media.VIDEO


def _media_in(map_):
    return [os.path.join(map_, f) for f in sorted(os.listdir(map_))
            if os.path.isfile(os.path.join(map_, f)) and f.lower() not in SYSTEEM and os.path.splitext(f)[1].lower() in MEDIA]


def _jaarmappen(bib):
    return [os.path.join(bib, j) for j in sorted(os.listdir(bib)) if JAAR.match(j) and os.path.isdir(os.path.join(bib, j))] if os.path.isdir(bib) else []


def _lijst(trips):
    return [{**t, "map": map_voor(naam_van(t), t["van"])} for t in trips]


def _pad(bib, rel):
    return os.path.join(bib, *rel.split("/"))


def _hernoemd(bib, lijst):
    """[(oude map, nieuwe map)] van trips die in het scherm Trips een andere mapnaam kregen (veld 'was')."""
    nu, uit = {t["map"] for t in lijst}, []
    for t in lijst:
        for oud in t.get("was") or []:
            van, naar = _pad(bib, oud), _pad(bib, t["map"])
            if oud in nu or not os.path.isdir(van) or (os.path.isdir(naar) and os.path.samefile(van, naar)):
                continue                                  # samefile: Windows ziet andere hoofdletters als dezelfde map
            uit.append((van, naar))
    return uit


def _alles_in(map_):
    return [p for d, _, _ in sorted(os.walk(map_)) for p in _media_in(d)]


def kandidaten(bib, trips=()):
    """Alle bestanden die meedoen: los in een jaarmap, of in de map van een hernoemde trip. Ook voor de vingerafdruk."""
    return [p for j in _jaarmappen(bib) for p in _media_in(j)] + [p for van, _ in _hernoemd(bib, _lijst(trips)) for p in _alles_in(van)]


def maak_plan(cfg, trips, tz_trips):
    bib = cfg["bibliotheek"]
    lijst = _lijst(trips)
    items, geen_datum = [], 0
    hernoemd = _hernoemd(bib, lijst)
    rel = lambda p: os.path.relpath(p, bib).replace(os.sep, "/")

    def zet(p, doel, uitkomst, waarom):
        van, naar = rel(os.path.dirname(p)), rel(doel)
        items.append({"bestand": p, "naam": os.path.basename(p), "van_map": van, "naar_map": naar,
                      "doel": doel, "uitkomst": uitkomst, "reden": f"{waarom}: {van} -> {naar}"})

    for van, naar in hernoemd:                            # de hele map, ook submappen en foto's met een andere datum
        for p in _alles_in(van):
            zet(p, os.path.normpath(os.path.join(naar, os.path.relpath(os.path.dirname(p), van))), "mapnaam veranderd", "nieuwe mapnaam")
    los = kandidaten(bib)
    metas = media.exif(cfg["exiftool"], los) if los else {}
    for p in los:
        d, _ = media.datum(p, media.meta_van(metas, p), tz_trips)
        if d is None:
            geen_datum += 1
            continue
        dag = d.strftime("%Y-%m-%d")
        t = trip_voor(lijst, dag)
        if t:
            zet(p, _pad(bib, t["map"]), "in trip", dag)
    tel = {k: sum(1 for i in items if i["uitkomst"] == k) for k in ("in trip", "mapnaam veranderd")}
    melding = (f"{len(items)} foto's verhuizen." if items else "Alles staat al op de goede plek; er verandert niets.") + \
              (f" {geen_datum} losse foto's zonder datum blijven staan." if geen_datum else "") + \
              " Wat al in een map staat, blijft daar."
    return {"items": items, "hernoemd": [van for van, _ in hernoemd], "blijft": {"geen datum": geen_datum},
            "samenvatting": {"verplaatsen": len(items), **tel, "geen datum": geen_datum}, "melding": melding}


def voer_uit(plan, vg, stop, log, stap=lambda **st: None):
    gedaan = []
    for i, it in enumerate(plan["items"]):
        if stop.is_set():
            break
        if os.path.exists(it["bestand"]):
            gedaan.append({"van": it["bestand"], "naar": veilig_verplaatsen(it["bestand"], it["doel"], log)})
            stap(**gedaan[-1])
        vg(i + 1, len(plan["items"]), it["naam"])
    # de oude map van een hernoemde trip opruimen (alleen wat leeg is; 12 dec)
    for m in plan.get("hernoemd", []):
        for d, _, _ in sorted(os.walk(m), key=lambda w: len(w[0]), reverse=True):
            try:
                os.rmdir(d)
            except OSError:
                pass
    over = [m for m in plan.get("hernoemd", []) if os.path.isdir(m)]
    melding = f"{len(gedaan)} foto's verplaatst." + (f" {len(over)} oude tripmappen bleven staan (niet leeg)." if over else "")
    return {"gedaan": gedaan, "melding": melding, "mappen_over": over}
