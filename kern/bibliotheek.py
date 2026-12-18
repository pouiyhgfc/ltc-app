"""Bibliotheek-scherm: mappen bekijken (per dag gegroepeerd), foto's verplaatsen, weggooien naar quarantaine en ongedaan maken."""
import os, re
from kern import media, metacache
from kern.bestanden import binnen_bibliotheek, lees_json, schrijf_json_atomair, veilig_verplaatsen

BATCHES = "bibliotheek_batches.json"
MAX_BATCHES = 50
BESCHERMD = ("albums", "screenshots & app-afbeeldingen")
_ONGELDIG_NAAM = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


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
    """Foto's in één map, per dag (metadata uit de cache; alleen nieuwe of veranderde bestanden via ExifTool)."""
    d = binnen_bibliotheek(cfg, rel)
    if not os.path.isdir(d):
        return {"rel": rel, "dagen": []}
    paden = sorted(os.path.join(d, f) for f in os.listdir(d)
                   if media.is_media(f) and not f.endswith(".part") and os.path.isfile(os.path.join(d, f)))
    metas = metacache.lees(cfg, paden) if paden else {}
    per_dag = {}
    for p in paden:
        dt, _ = media.datum(p, media.meta_van(metas, p), trips)
        dag = dt.strftime("%Y-%m-%d") if dt else None
        la, lo = media.gps(media.meta_van(metas, p))
        per_dag.setdefault(dag, []).append({"naam": os.path.basename(p), "pad": p,
                                            "video": os.path.splitext(p)[1].lower() in media.VIDEO,
                                            "tijd": dt.strftime("%H:%M") if dt else None,
                                            "gps": [la, lo] if la is not None else None})
    volgorde = sorted(k for k in per_dag if k) + ([None] if None in per_dag else [])
    return {"rel": rel, "dagen": [{"dag": k, "items": per_dag[k]} for k in volgorde]}


def _in_bib(cfg, pad):
    bib = os.path.realpath(cfg["bibliotheek"])
    p = os.path.realpath(pad)
    if not (p.startswith(bib + os.sep) and os.path.isfile(p)):
        raise ValueError("Alleen foto's uit je bibliotheek")
    return p


def _bewaar_batch(cfg, batch):
    if not batch:
        return
    pad = os.path.join(cfg["werkmap"], BATCHES)
    alle = (lees_json(pad, []) or []) + [batch]
    schrijf_json_atomair(pad, alle[-MAX_BATCHES:])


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
        _bewaar_batch(cfg, batch)
    return {"gedaan": len(batch), "overgeslagen": over}


WEGGEGOOID = "Weggegooid"


def weggooien(cfg, paden, log):
    """17 dec: Delete in Bibliotheek. Naar <quarantaine>/Weggegooid/<zelfde mappen>; nooit wissen.
    Zelfde batch als verplaats(), dus ongedaan() (Ctrl+Z) zet het terug."""
    bib = os.path.realpath(cfg["bibliotheek"])
    bronnen = [_in_bib(cfg, p) for p in paden]          # eerst alles controleren
    batch = []
    try:
        for p in bronnen:
            rel = os.path.relpath(os.path.dirname(p), bib)
            doel = os.path.join(cfg["quarantaine"], WEGGEGOOID, "" if rel == "." else rel)
            batch.append({"van": p, "naar": veilig_verplaatsen(p, doel, log)})
    finally:
        _bewaar_batch(cfg, batch)
    return {"gedaan": len(batch)}


def _mag_map(cfg, rel):
    pad = os.path.realpath(binnen_bibliotheek(cfg, rel))
    bib = os.path.realpath(cfg["bibliotheek"])
    rel_norm = os.path.relpath(pad, bib).replace("\\", "/")
    if rel_norm == "." or rel_norm.startswith(".."):
        raise ValueError("Kies een map in de bibliotheek")
    if rel_norm.split("/")[0].lower() in BESCHERMD:
        raise ValueError("Albums en Screenshots & app-afbeeldingen kun je hier niet hernoemen of samenvoegen.")
    return pad, rel_norm


def _valideer_mapnaam(naam, ouder_rel):
    if not isinstance(naam, str) or not naam.strip() or naam in (".", "..") or _ONGELDIG_NAAM.search(naam) or naam.endswith((" ", ".")):
        raise ValueError("Kies een geldige mapnaam zonder / \\ : ? * of punt aan het eind.")
    if not ouder_rel and naam.lower() in BESCHERMD:
        raise ValueError("Albums en Screenshots & app-afbeeldingen kun je hier niet gebruiken.")


def _is_tripmap(trips, rel_norm):
    doel = rel_norm.strip("/").lower()
    return any((t.get("map") or "").replace("\\", "/").strip("/").lower() == doel for t in (trips or []))


def _ruim_leeg_op(pad, stop_bij):
    stop = os.path.normcase(os.path.realpath(stop_bij))
    for d, _, _ in sorted(os.walk(pad), key=lambda w: len(w[0]), reverse=True):
        if os.path.normcase(os.path.realpath(d)) == stop:
            continue
        try:
            os.rmdir(d)                                      # alleen als leeg; nooit wissen
        except OSError:
            pass


def _ruim_leeg_omhoog(map_pad, grenzen, bib):
    grens_norm = [os.path.normcase(os.path.realpath(g)) for g in grenzen if g]
    bib_real = os.path.realpath(bib)
    d = os.path.realpath(map_pad)
    while any(os.path.normcase(d).startswith(g + os.sep) for g in grens_norm):
        if os.path.relpath(d, bib_real).replace("\\", "/").lower() in BESCHERMD:
            break
        try:
            os.rmdir(d)
        except OSError:
            break
        d = os.path.dirname(d)


def _verplaats_map_bestanden(cfg, bron_pad, doel_pad, log):
    os.makedirs(doel_pad, exist_ok=True)
    batch = []
    try:
        for d, dirs, fs in sorted(os.walk(bron_pad)):
            dirs.sort()
            sub = os.path.relpath(d, bron_pad)
            dst_dir = doel_pad if sub == "." else os.path.join(doel_pad, sub)
            for f in sorted(fs):
                src = os.path.join(d, f)
                if os.path.isfile(src):
                    batch.append({"van": src, "naar": veilig_verplaatsen(src, dst_dir, log)})
    finally:
        _bewaar_batch(cfg, batch)
    _ruim_leeg_op(bron_pad, cfg["bibliotheek"])
    return len(batch)


def hernoem_map(cfg, bron_rel, nieuwe_naam, log, trips=None):
    """Hernoem een map binnen de bibliotheek via veilig_verplaatsen en één batch (Ctrl+Z zet terug)."""
    bron_pad, bron_norm = _mag_map(cfg, bron_rel)
    if not os.path.isdir(bron_pad):
        raise ValueError("Kies een bestaande map.")
    ouder_rel = bron_norm.rsplit("/", 1)[0] if "/" in bron_norm else ""
    _valideer_mapnaam(nieuwe_naam, ouder_rel)
    doel_rel = f"{ouder_rel}/{nieuwe_naam}" if ouder_rel else nieuwe_naam
    doel_pad, doel_norm = _mag_map(cfg, doel_rel)
    if os.path.normcase(bron_pad) == os.path.normcase(doel_pad):
        raise ValueError("De nieuwe naam is gelijk aan de oude.")
    if os.path.exists(doel_pad):
        raise ValueError("Er bestaat al een map met die naam.")
    gedaan = _verplaats_map_bestanden(cfg, bron_pad, doel_pad, log)
    return {"van": bron_norm, "naar": doel_norm, "gedaan": gedaan, "tripmap": _is_tripmap(trips, bron_norm)}


def voeg_samen(cfg, bron_rel, doel_rel, log, trips=None):
    """Voeg bronmap samen met doelmap via veilig_verplaatsen (zonder overschrijven) en één batch."""
    bron_pad, bron_norm = _mag_map(cfg, bron_rel)
    doel_pad, doel_norm = _mag_map(cfg, doel_rel)
    if not (os.path.isdir(bron_pad) and os.path.isdir(doel_pad)):
        raise ValueError("Kies twee bestaande mappen.")
    bn, dn = os.path.normcase(bron_pad), os.path.normcase(doel_pad)
    if bn == dn:
        raise ValueError("Kies twee verschillende mappen.")
    if dn.startswith(bn + os.sep):
        raise ValueError("Je kunt een map niet samenvoegen met een submap van zichzelf.")
    gedaan = _verplaats_map_bestanden(cfg, bron_pad, doel_pad, log)
    return {"van": bron_norm, "naar": doel_norm, "gedaan": gedaan, "tripmap": _is_tripmap(trips, bron_norm)}


def ongedaan(cfg, log):
    """Laatste verplaatsing terugzetten (alleen wat nog op de doelplek staat en waarvan de oude plek vrij is)."""
    pad = os.path.join(cfg["werkmap"], BATCHES)
    alle = lees_json(pad, []) or []
    if not alle:
        return {"teruggezet": 0, "overgeslagen": 0}
    terug, over = 0, 0
    opruimen = set()
    for st in reversed(alle[-1]):
        if st.get("soort") == "meta":                 # 17 dec: aangepaste versie naar quarantaine, origineel terug
            if os.path.exists(st["pad"]) and os.path.exists(st["kopie"]):
                rel = os.path.relpath(os.path.dirname(st["pad"]), os.path.realpath(cfg["bibliotheek"]))
                from kern.metadata import ONGEDAAN
                veilig_verplaatsen(st["pad"], os.path.join(cfg["quarantaine"], ONGEDAAN, "" if rel == "." else rel), log)
                veilig_verplaatsen(st["kopie"], os.path.dirname(st["pad"]), log, naam=os.path.basename(st["pad"]))
                opruimen.add(os.path.dirname(st["kopie"]))
                terug += 1
            else:
                over += 1
            continue
        if os.path.exists(st["naar"]) and not os.path.exists(st["van"]):
            opruimen.add(os.path.dirname(st["naar"]))
            veilig_verplaatsen(st["naar"], os.path.dirname(st["van"]), log, naam=os.path.basename(st["van"]))
            terug += 1
        else:
            over += 1
    for d in sorted(opruimen, key=len, reverse=True):
        _ruim_leeg_omhoog(d, (cfg["bibliotheek"], cfg.get("quarantaine")), cfg["bibliotheek"])
    schrijf_json_atomair(pad, alle[:-1])
    return {"teruggezet": terug, "overgeslagen": over}
