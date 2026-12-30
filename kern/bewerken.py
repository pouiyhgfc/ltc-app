"""Bewerkmodus van LTC Foto's (22 dec): recepten onthouden, veilig opslaan, terugzetten en de wachtrij.
Nooit overschrijven: de huidige versie staat eerst als gecontroleerde kopie in de quarantaine.
Een foto wordt herkend aan zijn inhoud (grootte + sha), dus verplaatsen en Ctrl+Z houden het recept kloppend."""
import contextlib, os, shutil, tempfile, threading, time, uuid
from collections import OrderedDict, deque
from datetime import timedelta
from . import bibliotheek as bb, kijken, media, render
from .bestanden import lees_json, schrijf_json_atomair, veilig_kopieren, veilig_verplaatsen, vrije_naam, waar_naartoe
from .render import is_neutraal, schoon

MAP = "bewerkingen"
ORIGINEEL, TUSSEN, ONGEDAAN = "Bewerkt-origineel", "Bewerkt-tussenversie", "Ongedaan bewerkt"
_LOCK = threading.RLock()
_INDEX = {}                                                  # werkmap -> (map-mtime, {grootte: [(id, versie)]}, {id: data})
_CFGS = {}                                                   # werkmap -> cfg, voor de haak bij Gegevens aanpassen


def registreer(cfg):
    _CFGS[cfg["werkmap"]] = cfg


def _map(cfg):
    d = os.path.join(cfg["werkmap"], MAP)
    os.makedirs(d, exist_ok=True)
    return d


def _index(cfg):
    d = _map(cfg)
    mt = os.stat(d).st_mtime_ns
    oud = _INDEX.get(d)
    if oud and oud[0] == mt:
        return oud
    grootte, data = {}, {}
    for f in os.listdir(d):
        j = lees_json(os.path.join(d, f)) if f.endswith(".json") else None
        if not j or "versies" not in j:
            continue
        data[j["id"]] = j
        for i, v in enumerate(j["versies"]):
            grootte.setdefault(v["grootte"], []).append((j["id"], i))
    _INDEX[d] = (mt, grootte, data)
    return _INDEX[d]


def _schrijf(cfg, j):
    """Schrijft en werkt de index bij. Niet alles opnieuw inlezen: bij Auto op 1000 foto's zou dat een miljoen keer lezen zijn."""
    d = _map(cfg)
    _, grootte, data = _index(cfg)
    schrijf_json_atomair(os.path.join(d, j["id"] + ".json"), j)
    data[j["id"]] = j
    for i, v in enumerate(j["versies"]):
        plek = grootte.setdefault(v["grootte"], [])
        if (j["id"], i) not in plek:
            plek.append((j["id"], i))
    _INDEX[d] = (os.stat(d).st_mtime_ns, grootte, data)


def _orig_pad(cfg, j):
    p = os.path.join(cfg["quarantaine"], *j["origineel"].split("/"))
    return p if os.path.isfile(p) and os.path.getsize(p) == j["versies"][0]["grootte"] else None


def zoek(cfg, pad):
    """Bekende versie van een bewerkte foto? {"id","recept","origineel","meta","groottes"} of None."""
    with _LOCK:
        _, grootte, data = _index(cfg)
        kand = grootte.get(os.path.getsize(pad))
        if not kand:
            return None
        sha = media.sha(pad)
        goed = [(data[i], data[i]["versies"][n], n) for i, n in kand if data[i]["versies"][n]["sha"] == sha]
        if not goed:
            return None
        j, v, _ = max(goed, key=lambda g: (_orig_pad(cfg, g[0]) is not None, g[0].get("tijd", 0), g[2]))
        return {"id": j["id"], "recept": v["recept"], "origineel": _orig_pad(cfg, j), "meta": v["meta"],
                "groottes": [x["grootte"] for x in j["versies"]]}


def nieuw(cfg, origineel_kopie):
    j = {"id": uuid.uuid4().hex[:16], "origineel": media.rel(origineel_kopie, cfg["quarantaine"]), "tijd": os.stat(_map(cfg)).st_mtime_ns,
         "versies": [{"grootte": os.path.getsize(origineel_kopie), "sha": media.sha(origineel_kopie), "recept": None, "meta": False}]}
    with _LOCK:
        _schrijf(cfg, j)
    return j["id"]


def voeg_versie_toe(cfg, id_, pad, recept, meta=False):
    with _LOCK:
        j = _index(cfg)[2][id_]
        j["versies"].append({"grootte": os.path.getsize(pad), "sha": media.sha(pad), "recept": None if is_neutraal(recept) else recept,
                             "meta": bool(meta)})
        _schrijf(cfg, j)


def _haak(pad):
    """Gegevens aanpassen verandert de inhoud: de nieuwe inhoud hoort bij hetzelfde recept."""
    for cfg in list(_CFGS.values()):
        if not os.path.isdir(os.path.join(cfg["werkmap"], MAP)):
            continue
        z = zoek(cfg, pad)
        if z:
            return lambda: voeg_versie_toe(cfg, z["id"], pad, z["recept"], True)
    return None


media.VOOR_SCHRIJVEN.append(_haak)


# ---- opslaan en terug ----

def bewerkbaar(pad):
    e = os.path.splitext(pad)[1].lower()
    return "foto" if e in render.FOTO else "video" if e in render.VIDEO else None


def _eis(pad):
    s = bewerkbaar(pad)
    if not s:
        raise ValueError("Dit type kun je niet bewerken")
    return s


def _rel_map(cfg, pad):
    return os.path.relpath(os.path.dirname(pad), os.path.realpath(cfg["bibliotheek"]))


def _opzij(cfg, pad, sha, map_, log):
    """Gecontroleerde kopie van de huidige versie in de quarantaine (staat hij er al, dan die)."""
    dst = os.path.normpath(os.path.join(cfg["quarantaine"], map_, _rel_map(cfg, pad), os.path.basename(pad)))
    if os.path.isfile(dst) and os.path.getsize(dst) == os.path.getsize(pad) and media.sha(dst) == sha:
        return dst
    dst = veilig_kopieren(pad, vrije_naam(dst), log)
    if media.sha(dst) != sha:
        raise IOError("Kopie in de quarantaine klopt niet; er is niets veranderd")
    return dst


class Verhuisd(RuntimeError):
    """De foto staat niet meer op deze plek: de LTC-app heeft hem net verplaatst."""


def _zet_neer(bron, doel):
    """bron -> doel.ltcbewerk.part -> doel, in één stap. De aanroeper heeft al een kopie van wat er stond."""
    part = doel + ".ltcbewerk.part"
    shutil.copy2(bron, part)
    weg = not os.path.isfile(doel)                           # vlak ervoor kijken: nooit een tweede versie op de oude plek zetten
    if weg or os.path.getsize(part) != os.path.getsize(bron) or not media.vervang(part, doel):
        with contextlib.suppress(OSError):
            os.remove(part)                                  # eigen tijdelijke kopie
        if weg:
            raise Verhuisd(f"{os.path.basename(doel)} is ondertussen verplaatst; de bewerking is niet opgeslagen")
        raise RuntimeError(f"{os.path.basename(doel)} is in gebruik door een ander programma; er is niets veranderd")


def _vergeet(*paden):
    for p in paden:
        for h in media.NA_SCHRIJVEN:
            with contextlib.suppress(Exception):
                h(p)


@contextlib.contextmanager
def _tmp(cfg):
    basis = os.path.join(_map(cfg), "tmp")
    os.makedirs(basis, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=basis, ignore_cleanup_errors=True) as d:
        yield d


def opslaan(cfg, pad, recept, log, groep=None):
    pad = kijken.in_bib(cfg, pad)
    video = _eis(pad) == "video"
    r = schoon(recept, video)
    with _tmp(cfg) as d:
        sha = media.sha(pad)
        z = zoek(cfg, pad)
        if z and not z["origineel"]:
            z = None                                         # quarantaine geleegd: de huidige versie wordt het nieuwe origineel
        if groep and z and z["recept"]:
            return {"pad": pad}                              # intussen zelf bewerkt: Auto blijft eraf
        if is_neutraal(r) and not (z and z["recept"]) or (z and z["recept"] and schoon(z["recept"], video) == r):
            return {"pad": pad}
        bron = z["origineel"] if z else pad
        ext = os.path.splitext(pad)[1]
        if is_neutraal(r):
            ext = os.path.splitext(bron)[1]
        elif ext.lower() in kijken.HEIF:
            ext = ".jpg"
        nieuw_best = os.path.join(d, "nieuw" + ext.lower())
        meta = bool(z and z["meta"])
        groottes = set(z["groottes"] if z else ()) | {os.path.getsize(pad)}
        render.maak(cfg, bron, pad, nieuw_best, r, groottes, meta)
        return {"pad": _plaats(cfg, pad, sha, nieuw_best, z, r, meta, log, groep)}


def _plaats(cfg, pad, sha, nieuw_best, z, r, meta, log, groep=None):
    ext = os.path.splitext(nieuw_best)[1]
    with bb.SLOT(cfg):                                       # niet tegelijk met weggooien, verplaatsen of Ctrl+Z
        if not os.path.isfile(pad):
            raise Verhuisd("Deze foto is ondertussen verplaatst; de bewerking is niet opgeslagen")
        if media.sha(pad) != sha:
            raise RuntimeError("Deze foto is ondertussen veranderd of verplaatst; de bewerking is niet opgeslagen")
        is_orig = not z or media.sha(z["origineel"]) == sha
        kopie = z["origineel"] if z and is_orig else _opzij(cfg, pad, sha, ORIGINEEL if is_orig else TUSSEN, log)
        id_ = z["id"] if z else nieuw(cfg, kopie)
        voeg_versie_toe(cfg, id_, nieuw_best, r, meta)       # eerst onthouden: na stroomuitval klopt het altijd
        if ext == os.path.splitext(pad)[1].lower():
            doel = pad
            _zet_neer(nieuw_best, pad)
        else:                                                # HEIC <-> JPG: andere naam, de oude pas daarna weg
            stam = os.path.splitext(os.path.basename(z["origineel"] if is_neutraal(r) and z else pad))[0]
            doel = veilig_kopieren(nieuw_best, vrije_naam(os.path.join(os.path.dirname(pad), stam + ext)), log)
            opzij = os.path.join(cfg["quarantaine"], TUSSEN, _rel_map(cfg, pad))
            try:
                veilig_verplaatsen(pad, opzij, log)
            except FileNotFoundError:                        # net verplaatst: de nieuwe versie niet op de oude plek laten staan
                veilig_verplaatsen(doel, opzij, log)
                raise Verhuisd("Deze foto is ondertussen verplaatst; de bewerking is niet opgeslagen") from None
        st = {"soort": "bewerk", "pad": doel, "kopie": kopie, "terug": pad}
        if groep:                                            # sha: terugzetten slaat over wat je daarna zelf nog hebt veranderd
            st.update(groep=groep, sha=media.sha(nieuw_best), tijd=int(time.time()))
        bb._bewaar_batch(cfg, [st], groep)
    _vergeet(pad, doel)
    return doel


def herstel(cfg, pad, log):
    """Terug naar het origineel (met de datum en plek die je later nog hebt aangepast)."""
    pad = kijken.in_bib(cfg, pad)
    z = zoek(cfg, pad)
    if not z or not z["recept"]:
        return {"pad": pad}                                  # niet bewerkt: is al het origineel
    if not z["origineel"]:
        raise ValueError("Het origineel staat niet meer in de quarantaine")
    return opslaan(cfg, pad, {}, log)


def zet_terug(cfg, st, log):
    """Ctrl+Z van één bewerking: de versie van daarvoor terug, de bewerkte versie naar de quarantaine."""
    pad, kopie, terug = st["pad"], st["kopie"], st["terug"]
    if not os.path.isfile(pad) or not os.path.isfile(kopie) or (terug != pad and os.path.exists(terug)):
        return False
    if st.get("sha") and media.sha(pad) != st["sha"]:
        return False
    opzij = os.path.normpath(os.path.join(cfg["quarantaine"], ONGEDAAN, _rel_map(cfg, pad)))
    if terug == pad:
        veilig_kopieren(pad, vrije_naam(os.path.join(opzij, os.path.basename(pad))), log)
        _zet_neer(kopie, pad)
    else:
        veilig_kopieren(kopie, terug, log)
        veilig_verplaatsen(pad, opzij, log)
    _vergeet(pad, terug)
    return True


def frame(cfg, pad, sec, log, trips=()):
    """Stilstaand beeld uit een video als nieuwe foto ernaast; Ctrl+Z haalt hem weer weg (naar quarantaine)."""
    pad = kijken.in_bib(cfg, pad)
    if _eis(pad) != "video":
        raise ValueError("Dit kan alleen bij een video")
    sec = max(0.0, render._getal(sec))
    meta = media.meta_van(media.exif(cfg["exiftool"], [pad]), pad)
    d0 = media.datum(pad, meta, trips)[0]
    la, lo = media.gps(meta)
    with _tmp(cfg) as d:
        f = os.path.join(d, "beeld.jpg")
        render.beeld(pad, f, sec)
        if d0 or la is not None:
            media.schrijf_metadata(cfg["exiftool"], f, d0 + timedelta(seconds=sec) if d0 else None,
                                   {"lat": la, "lon": lo} if la is not None else None)
        st = os.stat(pad)
        os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns))
        naam = f"{os.path.splitext(os.path.basename(pad))[0]} (beeld {int(sec) // 60}m{int(sec) % 60:02d}s).jpg"
        with bb.SLOT(cfg):
            uit = veilig_kopieren(f, vrije_naam(os.path.join(os.path.dirname(pad), naam)), log)
            weg = vrije_naam(os.path.normpath(os.path.join(cfg["quarantaine"], ONGEDAAN, _rel_map(cfg, pad), os.path.basename(uit))))
            bb._bewaar_batch(cfg, [{"van": weg, "naar": uit}])
    return {"pad": uit}


# ---- wachtrij: → wacht nooit ----

_COND = threading.Condition()
_RIJ = OrderedDict()                                         # sleutel -> (cfg, pad, recept, log, naam, groep)
_SINDS = {}                                                  # sleutel -> wanneer hij in de rij kwam
_BEZIG = {}                                                  # hooguit één: sleutel -> recept
_KLAAR, _FOUTEN = deque(maxlen=50), deque(maxlen=50)
_HERNOEMD = {}                                               # a.heic -> a.jpg, voor vragen met de oude naam
_TELLER = [0]
_CONCEPT = {"nr": 0, "werk": None}
_DRAAD = [None]
_GROEP = {"id": None, "totaal": 0, "klaar": 0, "fout": 0, "gestopt": False, "nu": None}      # Auto op veel foto's


def _k(pad):
    return os.path.normcase(os.path.realpath(pad))


def volg(pad):
    n = 0
    while pad and not os.path.exists(pad) and _k(pad) in _HERNOEMD and n < 20:
        pad, n = _HERNOEMD[_k(pad)], n + 1
    return pad


def _nieuwer(nr):
    """Berichten van het scherm kunnen elkaar inhalen: een oude tussenstand telt niet meer."""
    if nr is not None:
        if nr <= _CONCEPT["nr"]:
            return False
        _CONCEPT["nr"] = nr
    return True


def concept(cfg, pad, recept, log, nr=None):
    """Tussenstand van de foto waar je mee bezig bent. Wordt pas opgeslagen als het venster dichtgaat (sluit_af)."""
    r = None if recept is None else schoon(recept, _eis(pad) == "video")
    with _COND:
        if _nieuwer(nr):
            _CONCEPT["werk"] = None if r is None else (cfg, pad, r, log)


def sluit_af(sec):
    with _COND:
        _groep_eruit()                                        # wat al klaar is blijft; de rest is onveranderd
        w, _CONCEPT["werk"] = _CONCEPT["werk"], None
    if w:
        with contextlib.suppress(ValueError):                 # foto intussen weg
            zet_in_rij(w[0], volg(w[1]), w[2], w[3])
    return wacht_klaar(sec)


def zet_in_rij(cfg, pad, recept, log, naam=None, nr=None):
    """`naam`: het pad zoals het scherm het schrijft; zo komt het ook terug in stand()."""
    pad = kijken.in_bib(cfg, pad)
    r = schoon(recept, _eis(pad) == "video")
    with _COND:
        _nieuwer(nr)
        _CONCEPT["werk"] = None
        _RIJ.pop(_k(pad), None)                               # nieuwste telt
        _RIJ[_k(pad)] = (cfg, pad, r, log, naam or pad, None)
        _SINDS[_k(pad)] = time.time()
        _start_draad()


def _start_draad():
    if not (_DRAAD[0] and _DRAAD[0].is_alive()):
        _DRAAD[0] = threading.Thread(target=_werk, daemon=True, name="bewerken")
        _DRAAD[0].start()
    _COND.notify_all()


def _werk():
    while True:
        with _COND:
            while not _RIJ:
                _COND.wait()
            exiftool = next(iter(_RIJ.values()))[0]["exiftool"]
        with media.sessie(exiftool):                          # één ExifTool zolang je bezig bent
            while _werk_een():
                pass


def _werk_een():
    with _COND:
        if not _RIJ:
            _COND.wait(20)
        if not _RIJ:
            return False
        k = next((k for k, w in _RIJ.items() if not w[5]), None) or next(iter(_RIJ))       # wat je zelf net deed gaat voor
        cfg, pad, r, log, naam, groep = _RIJ.pop(k)
        sinds = _SINDS.pop(k, time.time())
        _BEZIG[k] = r
        _GROEP["nu"] = groep
    uit = fout = None
    try:
        for nog in (2, 1, 0):                                 # 30 dec: verplaatst een actie in de LTC-app hem net, dan daar opslaan
            pad = volg(pad)
            if not os.path.isfile(pad):
                pad = waar_naartoe(log, pad, sinds) or pad
            try:
                uit = opslaan(cfg, pad, r, log, groep)["pad"]
                break
            except Exception:
                if not nog or os.path.isfile(pad):
                    raise
    except Exception as e:
        fout = str(e) if isinstance(e, (ValueError, RuntimeError)) else f"{type(e).__name__}: {e}"
        print(f"Bewerken mislukt: {pad}: {fout}")
    with _COND:
        _TELLER[0] += 1
        if fout is None:
            if _k(uit) != _k(pad):
                _HERNOEMD[_k(pad)] = uit
        if groep:
            if groep == _GROEP["id"]:
                _GROEP["fout" if fout else "klaar"] += 1
        elif fout is None:
            zelfde = _k(os.path.dirname(uit)) == _k(os.path.dirname(naam))        # schrijfwijze van het scherm houden, tenzij verhuisd
            _KLAAR.append({"nr": _TELLER[0], "oud": naam, "pad": os.path.join(os.path.dirname(naam), os.path.basename(uit)) if zelfde else uit})
        else:
            _FOUTEN.append({"nr": _TELLER[0], "pad": naam, "fout": fout})
        _BEZIG.clear()
        _GROEP["nu"] = None
        _COND.notify_all()
    return True


def stand():
    with _COND:
        return {"wacht": len(_RIJ) + len(_BEZIG), "klaar": list(_KLAAR), "fouten": list(_FOUTEN)}


def wacht_klaar(sec):
    with _COND:
        return _COND.wait_for(lambda: not _RIJ and not _BEZIG, sec)


def vrij(pad, sec=300):
    """Wat voor deze foto wacht vervalt, wat loopt wordt afgewacht. Geeft het pad van nu."""
    with _COND:
        _RIJ.pop(_k(pad), None)
        if _CONCEPT["werk"] and _k(_CONCEPT["werk"][1]) == _k(pad):
            _CONCEPT["werk"] = None
        _COND.wait_for(lambda: _k(pad) not in _BEZIG, sec)
    return volg(pad)


def vrij_map(cfg, rel):
    m = _k(os.path.join(cfg["bibliotheek"], rel or "")) + os.sep
    with _COND:
        for k in [k for k in _RIJ if k.startswith(m)]:
            _RIJ.pop(k)
        _COND.wait_for(lambda: not any(k.startswith(m) for k in _BEZIG), 300)


# ---- Auto op veel foto's (27 dec): één groep tegelijk, in dezelfde wachtrij ----

def _groep_eruit():
    """Alles van de groep dat nog wacht vervalt (aanroepen met _COND)."""
    weg = [k for k, w in _RIJ.items() if w[5]]
    for k in weg:
        _RIJ.pop(k)
    if weg:
        _GROEP["gestopt"] = True
    return len(weg)


def groep_vooraf(cfg, paden):
    """Welke foto's komen in aanmerking? Video's en wat je al zelf hebt bewerkt niet."""
    uit = {"foto": [], "bewerkt": 0, "video": 0, "anders": 0}
    for p in paden if isinstance(paden, list) else []:
        try:
            q = kijken.in_bib(cfg, volg(p))
            soort = _eis(q)
        except (ValueError, TypeError):
            uit["anders"] += 1
            continue
        if soort == "video":
            uit["video"] += 1
        elif huidig(cfg, q)["kan_terug"]:
            uit["bewerkt"] += 1
        else:
            uit["foto"].append({"pad": p, "bytes": os.path.getsize(q)})
    return uit


def groep_start(cfg, werk, log):
    """werk: [{"pad", "recept"}]. Eerst alles controleren, dan pas in de rij."""
    rij, nodig = {}, 0
    for w in werk if isinstance(werk, list) else []:
        try:
            p = kijken.in_bib(cfg, volg(w["pad"]))
            r = schoon(w.get("recept"), False)
        except (ValueError, TypeError, KeyError, AttributeError):
            continue
        if bewerkbaar(p) == "foto" and not is_neutraal(r):
            rij[_k(p)] = (cfg, p, r, log, w["pad"])
            nodig += os.path.getsize(p)
    if not rij:
        raise ValueError("Geen foto's om te bewerken")
    os.makedirs(cfg["quarantaine"], exist_ok=True)
    if shutil.disk_usage(cfg["quarantaine"]).free < nodig * 1.2 + 2e9:
        raise ValueError("Te weinig vrije ruimte om de originelen te bewaren")
    with _COND:
        if _groep_bezig():
            raise ValueError("Er loopt nog een groep; wacht tot die klaar is")
        id_ = uuid.uuid4().hex[:16]
        _GROEP.update(id=id_, totaal=0, klaar=0, fout=0, gestopt=False)
        for k, w in rij.items():
            if k not in _RIJ and k not in _BEZIG:             # daar ben je zelf net mee bezig
                _RIJ[k] = (*w, id_)
                _SINDS[k] = time.time()
                _GROEP["totaal"] += 1
        _start_draad()
    return id_


def _groep_bezig():
    return any(w[5] for w in _RIJ.values()) or _GROEP["nu"] is not None


def groep_stop():
    """Stoppen: de foto die nu bezig is wordt afgemaakt. Geeft het kenmerk van de groep als er iets te stoppen viel."""
    with _COND:
        liep = _groep_bezig()
        _groep_eruit()
        _COND.wait_for(lambda: not _groep_bezig(), 300)
        return _GROEP["id"] if liep else None


def groep_stand(cfg):
    """Voortgang, en de laatste groep die nog in één keer terug kan (ook na opnieuw opstarten)."""
    with _COND:
        s = {**{k: _GROEP[k] for k in ("id", "totaal", "klaar", "fout", "gestopt")}, "bezig": _groep_bezig()}
    alle = lees_json(os.path.join(cfg["werkmap"], bb.BATCHES), []) or []
    b = next((b for b in reversed(alle) if b and b[0].get("groep")), None)
    s["laatste"] = {"id": b[0]["groep"], "aantal": len(b), "tijd": b[0].get("tijd")} if b else None
    return s


def groep_vooraan():
    """Is het nieuwste dat wacht een groep? Dan gaat Ctrl+Z daarover."""
    with _COND:
        return bool(_RIJ) and bool(next(reversed(_RIJ.values()))[5])


def voor_ongedaan():
    """Ctrl+Z terwijl er nog iets wacht: het nieuwste vervalt. Loopt er één, dan eerst afwachten."""
    with _COND:
        if _RIJ:
            return _RIJ.popitem(last=True)[1][1]
        _COND.wait_for(lambda: not _BEZIG, 300)
    return None


def huidig(cfg, pad):
    """Voor het paneel: het recept van nu (ook als het nog in de rij staat)."""
    soort = _eis(pad)
    with _COND:
        wacht = _RIJ[_k(pad)][2] if _k(pad) in _RIJ else _BEZIG.get(_k(pad))
    z = zoek(cfg, pad)
    heeft = bool(z and z["origineel"])
    r = wacht or (z["recept"] if heeft else None) or {}
    r = schoon(r, soort == "video")
    return {"soort": soort, "recept": r, "kan_terug": not is_neutraal(r), "origineel_weg": bool(z and z["recept"] and not heeft)}


def bron_pad(cfg, pad):
    z = zoek(cfg, pad)
    return (z and z["origineel"]) or pad


def bron_jpeg(cfg, pad):
    b = bron_pad(cfg, pad)
    uit = os.path.join(kijken._map(cfg), kijken.sleutel(b) + ".bewerk.jpg")
    if not os.path.exists(uit):
        part = f"{uit}.{threading.get_ident()}.part"
        render.voorbeeld(b, part)
        media.vervang(part, uit)
    return uit
