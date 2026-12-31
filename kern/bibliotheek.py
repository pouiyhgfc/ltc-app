"""Bibliotheek-scherm: mappen bekijken (per dag gegroepeerd), foto's verplaatsen, weggooien naar quarantaine en ongedaan maken."""
import functools, os, re, time, uuid
from kern import media, metacache
from kern.bestanden import SLOT, binnen_bibliotheek, lees_json, schrijf_json_atomair, veilig_verplaatsen

BATCHES = "bibliotheek_batches.json"
MAX_BATCHES = 50
BESCHERMD = ("albums", "screenshots & app-afbeeldingen")
_ONGELDIG_NAAM = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _met_slot(f):
    """Verplaatsen, Ctrl+Z en de bewerkwachtrij nooit door elkaar, ook niet tussen de twee apps."""
    @functools.wraps(f)
    def g(cfg, *a, **k):
        with SLOT(cfg):
            return f(cfg, *a, **k)
    return g


def stand(cfg):
    """Kort kenmerk dat verandert zodra een van de apps iets verplaatst, bewerkt of terugzet."""
    uit = []
    for f in ("verplaatsingen.tsv", BATCHES):
        try:
            uit.append(os.stat(os.path.join(cfg["werkmap"], f)).st_mtime_ns)
        except OSError:
            uit.append(0)
    return "-".join(map(str, uit))


def boom(bib):
    """Alle mappen [{"rel", "n"}], gesorteerd; n = foto's en video's er direct in.
    19 dec: ook lege mappen en mappen met alleen submappen (n = 0), zodat je ze kunt zien en weggooien."""
    uit = []
    for d, dirs, fs in os.walk(bib):
        dirs[:] = sorted(x for x in dirs if not x.startswith("."))
        n = sum(1 for f in fs if media.is_media(f))
        if d == bib:                                     # 25 dec: foto's los in de hoofdmap (gewone Afbeeldingen-map)
            if n:
                uit.append({"rel": ".", "n": n})
        else:
            uit.append({"rel": os.path.relpath(d, bib).replace("\\", "/"), "n": n})
    return sorted(uit, key=lambda x: x["rel"])


_MAPCACHE = {}                                      # 19 dec: map -> (handtekening, uitkomst); max 20 mappen
_MAPCACHE_MAX = 20


def _vergeet_map(pad):
    """Na een schrijfactie (ExifTool) kan grootte en tijd gelijk blijven: die map dan opnieuw opbouwen."""
    _MAPCACHE.pop(os.path.normcase(os.path.realpath(os.path.dirname(pad))), None)


media.NA_SCHRIJVEN.append(_vergeet_map)


def inhoud(cfg, rel, trips):
    """Foto's in één map, per dag (metadata uit de cache; alleen nieuwe of veranderde bestanden via ExifTool).
    19 dec: één os.scandir (op Windows geeft die grootte en tijd zonder losse stat per bestand, dat scheelt
    seconden bij duizenden bestanden) en de uitkomst blijft in het geheugen tot er in de map iets verandert."""
    import json as _json, time as _time
    t0 = _time.perf_counter()
    d = binnen_bibliotheek(cfg, rel)
    if not os.path.isdir(d):
        return {"rel": rel, "dagen": []}
    with os.scandir(d) as it:
        ents = [e for e in it if media.is_media(e.name) and e.is_file()]
    ents.sort(key=lambda e: e.path)
    stats = {e.path: e.stat() for e in ents}
    handtekening = (tuple((e.name, stats[e.path].st_size, stats[e.path].st_mtime_ns) for e in ents),
                    _json.dumps(trips, sort_keys=True, default=str))
    sleutel = os.path.normcase(os.path.realpath(d))
    oud = _MAPCACHE.get(sleutel)
    if oud and oud[0] == handtekening:
        return oud[1]
    t1 = _time.perf_counter()
    paden = [e.path for e in ents]
    metas = metacache.lees(cfg, paden, stats={p: (st.st_size, st.st_mtime) for p, st in stats.items()}) if paden else {}
    t2 = _time.perf_counter()
    from .datumherstel import heeft_datum
    per_dag = {}
    for p in paden:
        m = media.meta_van(metas, p)
        dt, bron = media.datum(p, m, trips, mtime=stats[p].st_mtime)
        dag = dt.strftime("%Y-%m-%d") if dt else None
        la, lo = media.gps(m)
        # 23 dec: binnen een dag op tijd (stond op bestandsnaam: IMG_ vóór Snapchat- vóór VID_). Alleen een dag bekend: achteraan.
        klok = (bron in media.ZONDER_TIJD or dt is None, dt or 0, os.path.basename(p).lower())
        per_dag.setdefault(dag, []).append({"_klok": klok, "naam": os.path.basename(p), "pad": p,
                                            "video": os.path.splitext(p)[1].lower() in media.VIDEO,
                                            "tijd": dt.strftime("%H:%M") if dt else None,
                                            "datum": heeft_datum(p, m),              # 31 dec: voor de icoontjes; scheelt een extra ronde langs alle bestanden
                                            "gps": [la, lo] if la is not None else None})
    for rij in per_dag.values():
        rij.sort(key=lambda x: x.pop("_klok"))
    volgorde = sorted(k for k in per_dag if k) + ([None] if None in per_dag else [])
    uit = {"rel": rel, "dagen": [{"dag": k, "items": per_dag[k]} for k in volgorde]}
    t3 = _time.perf_counter()
    if t3 - t0 > 1:                                  # traag: in het log zien waar het zit
        print(f"Traag: map {rel} ({len(paden)} bestanden) {t3 - t0:.1f} s "
              f"(lijst {t1 - t0:.1f}, metadata {t2 - t1:.1f}, datums {t3 - t2:.1f})", flush=True)
    if len(_MAPCACHE) >= _MAPCACHE_MAX:
        _MAPCACHE.pop(next(iter(_MAPCACHE)))
    _MAPCACHE[sleutel] = (handtekening, uit)
    return uit


def _in_bib(cfg, pad):
    bib = os.path.realpath(cfg["bibliotheek"])
    p = os.path.realpath(pad)
    if not (p.startswith(bib + os.sep) and os.path.isfile(p)):
        raise ValueError("Alleen foto's uit je bibliotheek")
    return p


@_met_slot
def _bewaar_batch(cfg, batch, groep=None):
    """`groep` (27 dec, Auto op veel foto's): alles met hetzelfde kenmerk is samen één stap voor Ctrl+Z."""
    if not batch:
        return
    pad = os.path.join(cfg["werkmap"], BATCHES)
    alle = lees_json(pad, []) or []
    zelfde = next((b for b in reversed(alle) if groep and b and b[0].get("groep") == groep), None)
    if zelfde is not None:
        zelfde.extend(batch)
    else:
        batch[0].update(app=cfg.get("_app"), tijd=batch[0].get("tijd") or int(time.time()))
        alle.append(batch)
    schrijf_json_atomair(pad, alle[-MAX_BATCHES:])


@_met_slot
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


class Stappen:
    """Onthoudt wat een actie (Sorteren, Trips bijwerken) verplaatst, als één stap voor Terugdraaien en Ctrl+Z (31 dec).
    Schrijft tussendoor: ook na een stop of een uitgevallen laptop is terug te draaien wat al gedaan was."""
    def __init__(self, cfg, actie):
        self.cfg, self.kop, self.rij = cfg, {"groep": f"actie-{uuid.uuid4().hex[:12]}", "actie": actie.naam, "titel": actie.titel}, []

    def __call__(self, **st):
        if "kopie" in st:
            st["grootte"] = os.path.getsize(st["naar"])      # later veranderd? dan niet meer aankomen
        self.rij.append({"soort": "actie", **self.kop, **st})
        if len(self.rij) >= 50:
            self.bewaar()

    def bewaar(self):
        rij, self.rij = self.rij, []
        with SLOT(self.cfg):
            _bewaar_batch(self.cfg, rij, self.kop["groep"])


def _kan_terug(st):
    return os.path.exists(st["naar"]) and not os.path.exists(st["van"]) and (
        "kopie" not in st or (os.path.exists(st["kopie"]) and os.path.getsize(st["naar"]) == st["grootte"]))


def laatste_actie(cfg, naam):
    """Voor de knop Terugdraaien: {groep, n, tijd} van de laatste keer dat deze actie iets verplaatste, of None als er niets (meer) terug kan."""
    for b in reversed(lees_json(os.path.join(cfg["werkmap"], BATCHES), []) or []):
        if b and b[0].get("actie") == naam:
            n = sum(1 for st in b if _kan_terug(st))
            return {"groep": b[0]["groep"], "n": n, "tijd": b[0]["tijd"]} if n else None
    return None


def _actie_terug(cfg, st, log):
    """Eén bestand van een actie terug naar waar het stond; had de actie er een datum in gezet, dan het origineel. Geeft lege-map-kandidaten."""
    leeg, naam = [os.path.dirname(st["naar"])], os.path.basename(st["van"])
    if "kopie" not in st:
        veilig_verplaatsen(st["naar"], os.path.dirname(st["van"]), log, naam=naam)
    else:
        from kern.metadata import ONGEDAAN
        rel = os.path.relpath(os.path.dirname(st["naar"]), os.path.realpath(cfg["bibliotheek"]))
        weg = veilig_verplaatsen(st["naar"], os.path.join(cfg["quarantaine"], ONGEDAAN, "" if rel.startswith("..") else rel), log)
        try:
            veilig_verplaatsen(st["kopie"], os.path.dirname(st["van"]), log, naam=naam)
        except OSError:                                      # nooit half: de foto met datum weer op zijn plek, later nog eens proberen
            veilig_verplaatsen(weg, os.path.dirname(st["naar"]), log, naam=os.path.basename(st["naar"]))
            raise
        leeg.append(os.path.dirname(st["kopie"]))
    if st.get("bij") and os.path.exists(st["bij"]):
        os.remove(st["bij"])                                 # briefje van de app bij een twijfelgeval, geen foto
    return leeg


WEGGEGOOID = "Weggegooid"


@_met_slot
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
    if pad == os.path.realpath(cfg["bibliotheek"]):
        raise ValueError("De hoofdmap zelf kan niet weg of anders heten.")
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


def nieuwe_map(cfg, ouder, naam):
    """30 dec: naam van een nieuwe map in een jaarmap (LTC Foto's). Maakt niets aan: dat doet het verplaatsen zelf."""
    naam = naam.strip() if isinstance(naam, str) else naam
    if not re.fullmatch(r"\d{4}", str(ouder or "")):
        raise ValueError("Een nieuwe map komt in een jaarmap.")
    _valideer_mapnaam(naam, ouder)
    ouder_pad = binnen_bibliotheek(cfg, ouder)
    bestaat = next((x for x in os.listdir(ouder_pad) if x.lower() == naam.lower()), None) if os.path.isdir(ouder_pad) else None
    return f"{ouder}/{bestaat or naam}"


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


@_met_slot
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


@_met_slot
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


@_met_slot
def map_weggooien(cfg, rel, log, trips=None):
    """19 dec: een map (met submappen) weggooien: elk bestand naar <quarantaine>/Weggegooid/<map>, daarna de lege
    mappen weg. Nooit wissen; één batch, dus Ctrl+Z zet alles terug. Een lege map verdwijnt gewoon."""
    bron_pad, bron_norm = _mag_map(cfg, rel)
    if not os.path.isdir(bron_pad):
        raise ValueError("Kies een bestaande map.")
    doel = os.path.join(cfg["quarantaine"], WEGGEGOOID, *bron_norm.split("/"))
    gedaan = _verplaats_map_bestanden(cfg, bron_pad, doel, log)
    try:
        os.rmdir(bron_pad)                               # alleen als hij nu leeg is
    except OSError:
        pass
    if gedaan == 0:
        _ruim_leeg_op(doel, cfg["quarantaine"])          # geen lege mappen achterlaten in de quarantaine
        try:
            os.rmdir(doel)
        except OSError:
            pass
    return {"map": bron_norm, "gedaan": gedaan, "tripmap": _is_tripmap(trips, bron_norm)}


@_met_slot
def ongedaan(cfg, log, groep=None, stap=None):
    """Laatste verplaatsing terugzetten (alleen wat nog op de doelplek staat en waarvan de oude plek vrij is).
    Met `groep`: juist die groep foto's, ook als er daarna nog iets anders gedaan is.
    Was de laatste stap in de andere app of een hele actie, dan eerst een vraag; met dezelfde `stap` erbij gaat hij door (30 dec)."""
    pad = os.path.join(cfg["werkmap"], BATCHES)
    alle = lees_json(pad, []) or []
    nr = next((i for i in range(len(alle) - 1, -1, -1) if not groep or (alle[i] and alle[i][0].get("groep") == groep)), None)
    if nr is None:
        return {"teruggezet": 0, "overgeslagen": 0}
    eerste = alle[nr][0]
    ander = eerste.get("app") and cfg.get("_app") not in (None, eerste["app"])
    if not groep and (ander or eerste.get("actie")) and stap != eerste["tijd"]:
        n = len(alle[nr])
        waar = " ".join(x for x in (eerste.get("titel"), f"in {eerste['app']}" if ander else "") if x)
        return {"teruggezet": 0, "overgeslagen": 0, "stap": eerste["tijd"],
                "vraag": f"De laatste stap was {waar} ({n} bestand{'en' if n > 1 else ''}, {time.strftime('%d-%m %H:%M', time.localtime(eerste['tijd']))}). "
                         "Druk nog een keer op Ctrl+Z om die terug te draaien."}
    terug, over = 0, 0
    later = []                                           # in gebruik door een ander programma: blijft staan voor een volgende keer
    opruimen = set()
    for st in reversed(alle[nr]):
        if st.get("soort") == "actie":                # 31 dec: Sorteren of Trips bijwerken
            if not _kan_terug(st):
                over += 1
                continue
            try:
                opruimen.update(_actie_terug(cfg, st, log))
                terug += 1
            except OSError:
                later.insert(0, st)
            continue
        if st.get("soort") == "bewerk":               # 22 dec: vorige versie terug, bewerkte versie naar quarantaine
            from kern.bewerken import zet_terug
            try:
                gelukt = zet_terug(cfg, st, log)
            except (OSError, RuntimeError):
                if not st.get("groep"):
                    raise
                later.insert(0, st)                       # één foto die niet lukt houdt de rest van de groep niet tegen
                continue
            if gelukt:
                terug += 1
            else:
                over += 1
            continue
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
    if later:                                            # wie, wat en wanneer staan in de eerste stap
        later[0] = {**{k: eerste[k] for k in ("app", "tijd", "groep", "actie", "titel") if k in eerste}, **later[0]}
    schrijf_json_atomair(pad, alle[:nr] + ([later] if later else []) + alle[nr + 1:])
    return {"teruggezet": terug, "overgeslagen": over, **({"in_gebruik": len(later)} if later else {})}
