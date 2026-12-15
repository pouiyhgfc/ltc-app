"""Bibliotheek-scherm: mappen bekijken (per dag gegroepeerd, alleen in beeld), foto's verplaatsen,
de laatste verplaatsing ongedaan maken en een nieuwe trip maken van een selectie (ontwerp §5 en §6.5)."""
import os
from kern import media
from kern import trips as tripsmod
from kern.bestanden import binnen_bibliotheek, lees_json, schrijf_json_atomair, veilig_verplaatsen

BATCHES = "bibliotheek_batches.json"
MAX_BATCHES = 50


def boom(bib):
    """Alle mappen met minstens één foto of video er direct in: [{"rel", "n"}], gesorteerd."""
    uit = []
    for d, dirs, fs in os.walk(bib):
        dirs[:] = sorted(x for x in dirs if not x.startswith("."))
        n = sum(1 for f in fs if media.is_media(f) and not f.endswith(".part"))
        if n and d != bib:
            uit.append({"rel": os.path.relpath(d, bib).replace("\\", "/"), "n": n})
    return sorted(uit, key=lambda x: x["rel"])


def inhoud(cfg, rel, trips):
    """Foto's in één map, per dag (één ExifTool-aanroep voor de hele map)."""
    d = binnen_bibliotheek(cfg, rel)
    paden = sorted(os.path.join(d, f) for f in os.listdir(d)
                   if media.is_media(f) and not f.endswith(".part") and os.path.isfile(os.path.join(d, f)))
    metas = media.exif(cfg["exiftool"], paden) if paden else {}
    per_dag = {}
    for p in paden:
        dt, _ = media.datum(p, media.meta_van(metas, p), trips)
        dag = dt.strftime("%Y-%m-%d") if dt else None
        per_dag.setdefault(dag, []).append({"naam": os.path.basename(p), "pad": p,
                                            "video": os.path.splitext(p)[1].lower() in media.VIDEO})
    volgorde = sorted(k for k in per_dag if k) + ([None] if None in per_dag else [])
    return {"rel": rel, "dagen": [{"dag": k, "items": per_dag[k]} for k in volgorde]}


def _in_bib(cfg, pad):
    bib = os.path.realpath(cfg["bibliotheek"])
    p = os.path.realpath(pad)
    if not (p.startswith(bib + os.sep) and os.path.isfile(p)):
        raise ValueError("Alleen foto's uit je bibliotheek")
    return p


def verplaats(cfg, paden, doel_rel, log):
    """Verplaats een selectie naar een map in de bibliotheek; onthoudt de batch voor ongedaan maken."""
    doel = binnen_bibliotheek(cfg, doel_rel)
    bronnen = [_in_bib(cfg, p) for p in paden]          # eerst alles controleren, dan pas verplaatsen
    batch, over = [], 0
    try:
        for p in bronnen:
            if os.path.normcase(os.path.dirname(p)) == os.path.normcase(doel):
                over += 1
                continue
            batch.append({"van": p, "naar": veilig_verplaatsen(p, doel, log)})
    finally:                                         # ook een half gelukte verplaatsing is ongedaan te maken
        if batch:
            pad = os.path.join(cfg["werkmap"], BATCHES)
            alle = (lees_json(pad, []) or []) + [batch]
            schrijf_json_atomair(pad, alle[-MAX_BATCHES:])
    return {"gedaan": len(batch), "overgeslagen": over}


def ongedaan(cfg, log):
    """Laatste verplaatsing terugzetten (alleen wat nog op de doelplek staat en waarvan de oude plek vrij is)."""
    pad = os.path.join(cfg["werkmap"], BATCHES)
    alle = lees_json(pad, []) or []
    if not alle:
        return {"teruggezet": 0, "overgeslagen": 0}
    terug, over = 0, 0
    for st in reversed(alle[-1]):
        if os.path.exists(st["naar"]) and not os.path.exists(st["van"]):
            veilig_verplaatsen(st["naar"], os.path.dirname(st["van"]), log, naam=os.path.basename(st["van"]))
            terug += 1
        else:
            over += 1
    schrijf_json_atomair(pad, alle[:-1])
    return {"teruggezet": terug, "overgeslagen": over}


def nieuwe_trip(cfg, trips_pad, naam, paden, log):
    """Nieuwe trip van een selectie: map 'JJJJ/JJJJ-MM naam' vanaf de vroegste datum, trip van eerste tot laatste dag."""
    naam = (naam or "").strip()
    if not naam or any(c in naam for c in '\\/:*?"<>|'):
        raise ValueError("Geef de trip een naam zonder / \\ : * ? \" < > |")
    trips = tripsmod.laad(trips_pad)
    bronnen = [_in_bib(cfg, p) for p in paden]
    metas = media.exif(cfg["exiftool"], bronnen)
    dagen = sorted(d.strftime("%Y-%m-%d") for d, _ in (media.datum(p, media.meta_van(metas, p), trips) for p in bronnen) if d)
    if not dagen:
        raise ValueError("Van deze foto's is geen datum bekend; kies een bestaande map")
    rel = f"{dagen[0][:4]}/{dagen[0][:7]} {naam}"
    tripsmod.bewaar(trips_pad, trips + [{"van": dagen[0], "tot": dagen[-1], "map": rel, "tz": "", "locatie": None}])
    r = verplaats(cfg, bronnen, rel, log)
    return {"map": rel, "gedaan": r["gedaan"]}
