"""Twijfelgevallen: lijst met reden, en per bestand een keuze."""
import json, os
from kern import media
from kern.bestanden import lees_json, veilig_verplaatsen, binnen_bibliotheek as _binnen_bibliotheek
from kern.trips import trip_voor
from kern.sorteren import WA_MAP


def _maten(exiftool, paden):
    """{pad: (breedte, hoogte)} in één ExifTool-aanroep (foto's en video's)."""
    uit = {}
    try:
        out = media._exiftool(exiftool, ["-j", "-n", "-ImageWidth", "-ImageHeight"], paden, 120).stdout
        for r in json.loads(out.decode("utf-8", "replace") or "[]"):
            if r.get("ImageWidth") and r.get("ImageHeight"):
                uit[os.path.normcase(os.path.normpath(r["SourceFile"]))] = (int(r["ImageWidth"]), int(r["ImageHeight"]))
    except Exception:
        pass
    return uit


def _bron(naam):
    n = naam.lower()
    if media.is_whatsapp(naam):
        return "WhatsApp"
    if n.startswith("snapchat"):
        return "Snapchat"
    if n.startswith(("img_", "vid_", "pxl_")):
        return "Camera"
    if n.startswith("screenshot"):
        return "Schermafbeelding"
    return "Telefoon"


def _dag(dt):
    return dt.strftime("%d-%m-%Y") if dt else "onbekend"


def waarom(reden, dt_nieuw, dt_oud):
    """De reden in gewone taal (15 dec: Idries vond de oude tekst onduidelijk)."""
    if "datum verschilt" in reden:
        return f"Lijken sterk op elkaar, maar de datum verschilt: {_dag(dt_nieuw)} en {_dag(dt_oud)}"
    if "donkere foto" in reden:
        return "Lijken op elkaar, maar het zijn donkere beelden: moeilijk te vergelijken"
    if reden.startswith("lijkt"):
        return "Lijken op elkaar, maar het is niet zeker dat het dezelfde foto is"
    return reden


def _info(p, metas, maten, trips, bib):
    dt, _ = media.datum(p, media.meta_van(metas, p), trips)
    b, h = maten.get(os.path.normcase(os.path.normpath(p)), (None, None))
    rel = os.path.relpath(os.path.dirname(p), bib).replace(os.sep, "/") if bib and os.path.abspath(p).startswith(os.path.abspath(bib)) else None
    return dt, {"naam": os.path.basename(p), "datum": dt.isoformat(sep=" ", timespec="minutes") if dt else None,
                "grootte": os.path.getsize(p), "breedte": b, "hoogte": h, "bron": _bron(os.path.basename(p)), "map": rel}


def lijst(cfg, trips):
    d = cfg["twijfel"]
    if not os.path.isdir(d):
        return []
    res = []
    paden = [os.path.join(d, f) for f in sorted(os.listdir(d)) if media.is_media(f)]
    infos = {p: lees_json(p + ".twijfel.json", {}) or {} for p in paden}
    oud = sorted({i["lijkt_op"] for i in infos.values() if i.get("lijkt_op") and os.path.isfile(i["lijkt_op"])})
    metas = media.exif(cfg["exiftool"], paden + oud)       # een ExifTool-aanroep voor alles
    maten = _maten(cfg["exiftool"], paden + oud)
    for p in paden:
        f = os.path.basename(p)
        info = infos[p]
        dt, nieuw = _info(p, metas, maten, trips, None)
        lp = info.get("lijkt_op")
        dt_oud, oud_info = _info(lp, metas, maten, trips, cfg["bibliotheek"]) if lp and os.path.isfile(lp) else (None, None)
        tr = trip_voor(trips, dt.strftime("%Y-%m-%d")) if dt else None
        voorstel = (tr["map"] + ("/" + WA_MAP if media.is_whatsapp(f) else "")) if tr else (dt.strftime("%Y") if dt else None)
        reden = info.get("reden", "onbekend")
        res.append({"naam": f, "bestand": p, "reden": reden, "waarom": waarom(reden, dt, dt_oud), "lijkt_op": lp,
                    "datum": nieuw["datum"], "voorstel": voorstel, "nieuw": nieuw, "oud": oud_info})
    return res


def besluit(cfg, naam, keuze, map_rel=None, log=None):
    """keuze: 'bibliotheek' (naar map_rel) | 'dubbel' (quarantaine) | 'later'."""
    p = os.path.join(cfg["twijfel"], naam)
    if keuze == "later":
        return p
    if not os.path.exists(p) or os.path.dirname(os.path.abspath(p)) != os.path.abspath(cfg["twijfel"]):
        raise FileNotFoundError(naam)
    if keuze == "bibliotheek":
        doel = _binnen_bibliotheek(cfg, map_rel)
        dst = veilig_verplaatsen(p, doel, log)
    elif keuze == "dubbel":
        dst = veilig_verplaatsen(p, os.path.join(cfg["quarantaine"], "_Dubbel (twijfel)"), log)
    else:
        raise ValueError(keuze)
    if os.path.exists(p + ".twijfel.json"):
        veilig_verplaatsen(p + ".twijfel.json", os.path.join(cfg["werkmap"], "twijfel_afgehandeld"), log)
    return dst
