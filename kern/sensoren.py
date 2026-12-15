"""Alle lampjes: een kleine functie per lampje. Uitkomst 2 seconden bewaard (per app)."""
import importlib.util, os, shutil, time, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo
from kern import media
from kern.bestanden import lees_json


def lamp(id_, naam, kleur, tekst, **extra):
    return {"id": id_, "naam": naam, "kleur": kleur, "tekst": tekst, **extra}


def programma_gevonden(prog):
    """adb/ExifTool: naam op het PATH, of een volledig pad. Een lijst (nep-adb) telt het eerste deel."""
    p = prog[0] if isinstance(prog, list) else prog
    return bool(shutil.which(p) or os.path.exists(p))


def _telefoon(ctx):
    t = ctx.telefoon.toestel()
    kleur, tekst = {"verbonden": ("groen", t.get("model") or "Telefoon"), "toestaan": ("oranje", "Druk op Toestaan"),
                    "geen": ("grijs", "Niet ingeplugd"), "meerdere": ("rood", "Twee toestellen"),
                    "offline": ("rood", "Reageert niet")}.get(t["staat"], ("rood", t.get("melding", "Fout")))
    return lamp("telefoon", "Telefoon", kleur, tekst)


def _laptop(ctx):
    c, dr = ctx.cfg, ctx.cfg["drempels"]
    try:
        vrij = shutil.disk_usage(c["bibliotheek"] if os.path.isdir(c["bibliotheek"]) else c["werkmap"]).free / 1e9
    except OSError:
        return lamp("laptop", "Laptop", "rood", "schijf niet gevonden")
    kleur = "groen" if vrij >= dr["laptop_groen_gb"] else "oranje" if vrij >= dr["laptop_rood_gb"] else "rood"
    return lamp("laptop", "Laptop", kleur, f"{vrij:.0f} GB vrij")


def _teller(id_, naam, pad, tekst):
    n = sum(1 for _ in media.alle_media(pad)) if os.path.isdir(pad) else 0
    return lamp(id_, naam, "oranje" if n else "groen", tekst.format(n) if n else "leeg", aantal=n)


def _datums(ctx):
    dc = lees_json(os.path.join(ctx.cfg["werkmap"], "datumcheck.json"))
    if not dc:
        return lamp("datums", "Datums", "grijs", "nog niet gecontroleerd", aantal=None)
    n = dc["samenvatting"].get("voorstel", 0) + dc["samenvatting"].get("handmatig", 0)
    return lamp("datums", "Datums", "oranje" if n else "groen", f"{n} open" if n else "kloppen", aantal=n)


def _backup(ctx):
    dr = ctx.cfg["drempels"]
    b = lees_json(os.path.join(ctx.cfg["werkmap"], "backup.json"))
    if not b:
        return lamp("backup", "Back-up", "rood" if ctx.cfg.get("backup_doel") else "grijs", "nog nooit", dagen=None)
    dagen = (datetime.now() - datetime.fromisoformat(b["laatst"])).days
    kleur = "groen" if dagen <= dr["backup_groen_dagen"] else "oranje" if dagen <= dr["backup_rood_dagen"] else "rood"
    return lamp("backup", "Back-up", kleur, "vandaag" if dagen == 0 else f"{dagen} dagen geleden", dagen=dagen)


def _tools(ctx):
    mis = [n for n, p in (("adb", ctx.cfg["adb"]), ("ExifTool", ctx.cfg["exiftool"])) if not programma_gevonden(p)]
    mis += [] if all(importlib.util.find_spec(m) for m in ("PIL", "timezonefinder")) else ["Python-pakketten"]
    try:
        ZoneInfo("Asia/Taipei")           # Windows heeft geen eigen tijdzone-database: pakket tzdata nodig
    except Exception:
        mis.append("tijdzones (tzdata)")
    return lamp("tools", "Hulpprogramma's", "rood" if mis else "groen", "ontbreekt: " + ", ".join(mis) if mis else "alles gevonden")


def _immich(ctx):
    try:
        urllib.request.urlopen("http://127.0.0.1:2283/api/server/ping", timeout=0.3)
        return lamp("immich", "Immich", "groen", "draait")
    except Exception:
        return lamp("immich", "Immich", "grijs", "uit")


def lampjes(ctx):
    cache = ctx.__dict__.setdefault("_lamp_cache", {"t": 0, "v": None})
    if time.time() - cache["t"] >= 2 or not cache["v"]:
        cache.update(t=time.time(), v=[
            _telefoon(ctx), _laptop(ctx),
            _teller("import", "Import", ctx.cfg["import"], "{} wachten"),
            _teller("twijfel", "Twijfel", ctx.cfg["twijfel"], "{} voor jou"),
            _datums(ctx), _backup(ctx), _tools(ctx), _immich(ctx)])
    return cache["v"]


def net_opgehaald(ctx, minuten=30):
    d = lees_json(os.path.join(ctx.cfg["werkmap"], "ophalen.json"))
    return bool(d) and time.time() - d.get("t", 0) < minuten * 60


def volgende_stap(lamps, net_opgehaald=False):
    l = {x["id"]: x for x in lamps}
    if l["telefoon"]["kleur"] == "groen" and not l["import"].get("aantal") and not net_opgehaald:
        return {"actie": "ophalen", "tekst": "Telefoon is ingeplugd: haal nieuwe foto's op."}
    if l["import"].get("aantal"):
        return {"actie": "sorteren", "tekst": f"{l['import']['aantal']} bestanden in de import: sorteer ze."}
    if l["twijfel"].get("aantal"):
        return {"actie": "twijfel", "tekst": f"{l['twijfel']['aantal']} twijfelgevallen wachten op jouw keuze."}
    if l["datums"].get("aantal"):
        return {"actie": "datums", "tekst": f"{l['datums']['aantal']} bestanden met een datum- of tripvraag."}
    if l["datums"]["kleur"] == "grijs":
        return {"actie": "datums", "tekst": "Controleer een keer alle datums en trips in je bibliotheek."}
    if l["backup"]["kleur"] in ("rood", "oranje"):
        return {"actie": "backup", "tekst": "Tijd voor een back-up."}
    return {"actie": None, "tekst": "Alles is bij. Niets te doen."}
