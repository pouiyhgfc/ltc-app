"""Datums herstellen (12 dec 2026): bestanden zonder datum erin krijgen de beste datum, in het bestand zelf.

Waarom: de Galerij kijkt naar de datum IN het bestand; ontbreekt die (WhatsApp haalt hem weg), dan valt hij terug
op de bestandsdatum, en die verandert bij elke kopie (16-02-2024 bij een oude back-up). De mappen staan goed omdat
de app de naam leest, de Galerij niet.

Bronnen, in volgorde:
  1. de datum in het bestand zelf (EXIF / video-opnamedatum): blijft altijd staan, het bestand wordt niet aangeraakt;
  2. de bestandsdatum op de (oude) telefoon, voor precies hetzelfde bestand (naam + grootte), alleen bij WhatsApp
     (naam heeft alleen een dag) en alleen als die op de dag van de naam valt (of de dag erna): een back-up-datum
     valt zo vanzelf af;
  3. de datum in de naam: met tijd als die erin staat (IMG_20240101_120000), bij WhatsApp 12:00 + volgnummer
     in seconden (WA0005 -> 12:00:05), zodat de volgorde binnen een dag blijft.
  4. (15 dec) andere namen met een datum: 20260928_181155_161 (datum+tijd), LINE-tijdstempel in milliseconden
     (1787631000423.jpg, UTC), naam-20251125-0001 (alleen dag: 12:00 + volgnummer);
  5. (15 dec) Snapchat-bestanden: de bestandstijd (bij 68 van 68 vergeleken snaps op de seconde gelijk aan de
     opnametijd uit de Snapchat-export). Tijdzone: van de GPS-plek als die er is, anders de trip.
Een kopie van elk origineel gaat eerst naar de quarantaine; daarna wordt de datum geschreven en de bestandsdatum gelijk gezet.
"""
import os, re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from kern import media
from kern.trips import trip_voor, THUIS_TZ
from kern.bestanden import veilig_kopieren, vrije_naam

SCHRIJFBAAR = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".mp4", ".mov", ".3gp"}   # png: EXIF in eXIf-blok
BACKUP = "Voor datumherstel"


def heeft_datum(pad, m):
    """Staat er een bruikbare datum in het bestand zelf?"""
    if os.path.splitext(pad)[1].lower() in media.FOTO:
        return bool(media._exifdatum(m.get("DateTimeOriginal")) or media._exifdatum(m.get("CreateDate")))
    v = str(m.get("CreateDate") or "")
    return bool(re.match(r"\d{4}:\d{2}:\d{2} \d{2}:\d{2}:\d{2}", v)) and not v.startswith(("0000", "1904", "1970"))


def tz_voor(trips, dag):
    return (trip_voor(trips, dag) or {}).get("tz") or THUIS_TZ


def _volgnummer(naam):
    m = re.search(r"-WA(\d+)", naam)
    return min(int(m.group(1)), 3599) if m else 0


def telefoon_tijden(lijst):
    """{(naam klein, grootte): mtime} uit een telefoonlijst (pad, grootte, mtime)."""
    return {(os.path.basename(f["pad"]).lower(), f["grootte"]): f["mtime"] for f in lijst if f.get("mtime")}


def _utc_naar_lokaal(utc, trips, tz=None):
    tz = tz or tz_voor(trips, utc.strftime("%Y-%m-%d"))
    return utc.astimezone(ZoneInfo(tz)).replace(tzinfo=None)


def naam_extra(naam, trips, tz=None):
    """Datums in namen die de sorteerregels (media.naamdatum) niet kennen. (datetime lokaal, bron, reden) of None."""
    r = re.match(r"(\d{8})_(\d{6})(?:\D|$)", naam)
    if r:
        try:
            return datetime.strptime(r.group(1) + r.group(2), "%Y%m%d%H%M%S"), "naam", "datum en tijd uit de bestandsnaam"
        except ValueError:
            pass
    r = re.match(r"(1[3-9]\d{11})(?:\D|$)", naam)                       # tijdstempel in ms (LINE), 2011-2033
    if r:
        utc = datetime.fromtimestamp(int(r.group(1)) / 1000, timezone.utc)
        return _utc_naar_lokaal(utc, trips, tz), "naam (tijdstempel)", "tijdstempel in de bestandsnaam (LINE)"
    r = re.search(r"-(20\d{6})-(\d{1,4})\.", naam)
    if r:
        try:
            d = datetime.strptime(r.group(1), "%Y%m%d").replace(hour=12) + timedelta(seconds=int(r.group(2)))
            return d, "naam (12:00)", "dag uit de bestandsnaam, 12:00 + volgnummer"
        except ValueError:
            pass
    return None


def kies(naam, grootte, trips, tijden, mtime=None, tz=None):
    """(datetime lokaal, bron, reden) of (None, 'geen bron', reden). mtime: bestandstijd (alleen voor Snapchat);
    tz: tijdzone van de GPS-plek in het bestand (voor tijden die in UTC binnenkomen)."""
    nd = media.naamdatum(naam)
    if not nd:
        ex = naam_extra(naam, trips, tz)
        if ex:
            return ex
        if naam.startswith("Snapchat-") and mtime:
            d = _utc_naar_lokaal(datetime.fromtimestamp(mtime, timezone.utc), trips, tz)
            return d, "bestandstijd (Snapchat)", f"bestandstijd van de snap ({d:%d-%m-%Y %H:%M})"
        return None, "geen bron", "geen datum in het bestand en niet in de naam"
    d, soort = nd
    if soort != "whatsapp-ontvangstdatum":
        return d, "naam", "datum en tijd uit de bestandsnaam"
    t = tijden.get((naam.lower(), grootte))
    if t:
        lok = datetime.fromtimestamp(t, timezone.utc).astimezone(ZoneInfo(tz_voor(trips, d.strftime("%Y-%m-%d")))).replace(tzinfo=None)
        if d.date() <= lok.date() <= d.date() + timedelta(days=1):
            return lok, "telefoon", f"ontvangsttijd van de telefoon ({lok:%d-%m-%Y %H:%M})"
    d = d.replace(hour=12) + timedelta(seconds=_volgnummer(naam))
    return d, "naam (12:00)", "dag uit de WhatsApp-naam, 12:00 + volgnummer"


def voorstel(p, m, trips, tijden):
    """Voorstel voor één bestand, of None als er al een datum in staat. Ook gebruikt door Sorteren (15 dec)."""
    if heeft_datum(p, m):
        return None
    naam, grootte = os.path.basename(p), os.path.getsize(p)
    lat, lon = media.gps(m)
    tz = media.tf().timezone_at(lat=lat, lng=lon) if lat is not None else None
    d, bron, reden = kies(naam, grootte, trips, tijden, os.path.getmtime(p), tz)
    if d is None:
        uitkomst = "geen bron"
    elif os.path.splitext(p)[1].lower() not in SCHRIJFBAAR:
        uitkomst, reden = "overgeslagen", f"{os.path.splitext(p)[1]}: datum schrijven in dit formaat doet de app (nog) niet"
    else:
        uitkomst = "datum zetten"
    return {"grootte": grootte, "uitkomst": uitkomst, "bron": bron, "reden": reden,
            "zet_datum": d.isoformat(sep=" ", timespec="seconds") if d else None,
            "tz": tz or (tz_voor(trips, d.strftime("%Y-%m-%d")) if d else None)}


def bewaar_origineel(cfg, p, log=None):
    """Kopie naar de quarantaine; geeft het pad. Zelfde naam, andere foto (WhatsApp-namen herhalen zich): eigen kopie met ' (2)' (31 dec)."""
    kopie = os.path.join(cfg["quarantaine"], BACKUP, os.path.relpath(p, cfg["bibliotheek"]))
    if os.path.exists(kopie) and os.path.getsize(kopie) == os.path.getsize(p) and media.sha(kopie) == media.sha(p):
        return kopie
    return veilig_kopieren(p, vrije_naam(kopie), log)


def zet_een(cfg, p, zet_datum, tz, log=None, bewaard=False):
    """Kopie van het origineel naar de quarantaine (tenzij al `bewaard`), datum erin, bestandsdatum gelijk. Geeft (ok, melding)."""
    if not bewaard:
        bewaar_origineel(cfg, p, log)                 # eerst het origineel veilig
    d = datetime.fromisoformat(zet_datum)
    ok, melding = media.schrijf_tags(cfg["exiftool"], p, tags_voor(p, d, tz))
    if ok:
        t = d.replace(tzinfo=ZoneInfo(tz)).timestamp()
        os.utime(p, (t, t))                           # bestandsdatum = dezelfde datum (vangnet voor andere programma's)
    return ok, melding


def maak_plan(cfg, trips, tijden, vg=None):
    bib = cfg["bibliotheek"]
    paden = list(media.alle_media(bib))
    metas = {}
    for i in range(0, len(paden), 200):
        metas.update(media.exif(cfg["exiftool"], paden[i:i + 200]))
        if vg:
            vg(min(i + 200, len(paden)), len(paden), f"datums lezen: {min(i + 200, len(paden))} van {len(paden)}")
    items, goed = [], 0
    for p in paden:
        v = voorstel(p, media.meta_van(metas, p), trips, tijden)
        if v is None:
            goed += 1
            continue
        items.append({"bestand": p, "naam": os.path.basename(p), "doel": os.path.dirname(p), **v})
    teller = lambda f: sum(1 for i in items if f(i))
    samen = {"al goed": goed,
             "uit telefoon": teller(lambda i: i["uitkomst"] == "datum zetten" and i["bron"] == "telefoon"),
             "uit naam": teller(lambda i: i["uitkomst"] == "datum zetten" and i["bron"].startswith("naam")),
             "uit bestandstijd (Snapchat)": teller(lambda i: i["uitkomst"] == "datum zetten" and i["bron"] == "bestandstijd (Snapchat)"),
             "geen bron": teller(lambda i: i["uitkomst"] == "geen bron"),
             "overgeslagen": teller(lambda i: i["uitkomst"] == "overgeslagen")}
    mb = sum(i["grootte"] for i in items if i["uitkomst"] == "datum zetten") / 1e6
    return {"items": items, "samenvatting": samen, "MB_kopie": round(mb),
            "melding": f"{goed} bestanden hebben al een datum erin (die blijven). "
                       f"{samen['uit telefoon'] + samen['uit naam'] + samen['uit bestandstijd (Snapchat)']} krijgen er een; eerst gaat een kopie ({round(mb)} MB) naar de quarantaine."}


def tags_voor(pad, d, tz):
    """ExifTool-tags: foto = lokale kloktijd (+ tijdzone); video = opnamedatum in UTC (zo leest de app hem ook terug)."""
    lok = d.replace(tzinfo=ZoneInfo(tz))
    s = d.strftime("%Y:%m:%d %H:%M:%S")
    off = lok.strftime("%z")
    off = off[:3] + ":" + off[3:]
    if os.path.splitext(pad)[1].lower() in media.VIDEO:
        u = lok.astimezone(timezone.utc).strftime("%Y:%m:%d %H:%M:%S")
        return [f"-QuickTime:CreateDate={u}", f"-QuickTime:ModifyDate={u}", f"-Keys:CreationDate={s}{off}"]
    return [f"-DateTimeOriginal={s}", f"-CreateDate={s}", f"-OffsetTimeOriginal={off}"]


def _voer_uit(cfg, trips, plan, vg, stop, log=None):
    gedaan, fouten = [], []
    werk = [i for i in plan["items"] if i["uitkomst"] == "datum zetten"]
    for n, it in enumerate(werk):
        if stop.is_set():
            break
        p = it["bestand"]
        if not os.path.exists(p) or os.path.getsize(p) != it["grootte"]:
            fouten.append(f"{it['naam']}: veranderd sinds de proef, overgeslagen")
            continue
        tz = it.get("tz") or tz_voor(trips, it["zet_datum"][:10])               # GPS-plek gaat voor de trip
        ok, melding = zet_een(cfg, p, it["zet_datum"], tz, log)
        if not ok:
            fouten.append(f"{it['naam']}: {melding}")
            continue
        gedaan.append({"van": p, "naar": p, "datum": it["zet_datum"]})
        vg(n + 1, len(werk), it["naam"])
    return {"gedaan": gedaan, "fouten": fouten,
            "melding": f"{len(gedaan)} bestanden hebben nu een datum erin." + (f" {len(fouten)} lukten niet (zie lijst)." if fouten else "")}


def voer_uit(cfg, *a, **k):
    """Eén blijvend ExifTool-proces voor alle bestanden (op Windows veel sneller dan één per bestand)."""
    with media.sessie(cfg["exiftool"]):
        return _voer_uit(cfg, *a, **k)


def nacontrole(cfg, trips, res):
    """Lees terug: staat de datum er nu in, en is het de bedoelde?"""
    paden = [g["van"] for g in res["gedaan"]]
    metas = {}
    for i in range(0, len(paden), 200):
        metas.update(media.exif(cfg["exiftool"], paden[i:i + 200]))
    fout = []
    for g in res["gedaan"]:
        m = media.meta_van(metas, g["van"])
        terug, _ = media.datum(g["van"], m, trips)
        if not heeft_datum(g["van"], m) or terug is None or abs((terug - datetime.fromisoformat(g["datum"])).total_seconds()) > 1:
            fout.append(f"{os.path.basename(g['van'])}: datum niet goed teruggelezen ({terug})")
    return fout + res.get("fouten", [])
