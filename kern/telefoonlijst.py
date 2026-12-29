"""Laptop en telefoon controleren elkaar (30 dec).

1. Android: staat na een export echt alles in de lijst van Android? Alleen die lijst ziet een galerij-app. Werkt met elke galerij.
2. LTC Galerij (als die op de telefoon staat): krijgt van de laptop een lijst met wat er hoort te staan, met datum en plek per foto.
   Zo hoeft hij niet te raden wat hij zelf niet kon lezen. Hij meldt terug wat hij ziet.

Dit controleert alleen en stuurt een lijst; aan foto's verandert niets. Lukt het niet, dan is de export zelf nog steeds goed."""
import json, os, re, shlex, time
from kern import media, metacache
from kern.telefoon import TelefoonFout

APP = "nl.ltc.galerij"
ADRES = f"content://{APP}.laptop"
TUSSEN = 3                                                 # seconden tussen twee keer vragen hoe het gaat
LOS_ZOEKEN = 60                                            # zoveel ontbrekende foto's één voor één laten opzoeken (elk ~1 s)


def _datum(pad, m):
    """Zoals de galerij-app hem verwacht: foto als EXIF-tekst, video in UTC of met tijdzone. '' als het bestand geen datum heeft."""
    video = os.path.splitext(pad)[1].lower() in media.VIDEO
    if not video:
        d = re.match(r"\d{4}:\d\d:\d\d \d\d:\d\d:\d\d", str(m.get("DateTimeOriginal") or ""))
        return d.group(0) if d and d.group(0)[:4] != "0000" else ""
    d = re.match(r"(\d{4}):(\d\d):(\d\d) (\d\d:\d\d:\d\d)([+-]\d\d:\d\d)$", str(m.get("CreationDate") or ""))
    if d:
        return f"{d[1]}-{d[2]}-{d[3]}T{d[4]}{d[5]}"
    d = re.match(r"(\d{4}):(\d\d):(\d\d) (\d\d:\d\d:\d\d)", str(m.get("CreateDate") or ""))
    return f"{d[1]}-{d[2]}-{d[3]}T{d[4]}Z" if d and d[1] not in ("0000", "1904") else ""


def maak(ctx, op_telefoon):
    """op_telefoon: {rel: grootte} van de kopie op de telefoon. Alleen wat op de laptop precies zo staat komt in de lijst."""
    bib, regels = ctx.cfg["bibliotheek"], []
    paden = {}
    for p in media.alle_media(bib):
        rel = os.path.relpath(p, bib).replace("\\", "/")
        if op_telefoon.get(rel) == os.path.getsize(p) and "\t" not in rel and "\n" not in rel:
            paden[rel] = p
    metas = metacache.lees(ctx.cfg, list(paden.values()))
    for rel, p in sorted(paden.items()):
        m = media.meta_van(metas, p) or {}
        la, lo = media.gps(m)[:2]
        plek = f"{la:.6f}\t{lo:.6f}" if la is not None and lo is not None else "\t"
        regels.append(f"{rel}\t{op_telefoon[rel]}\t{_datum(p, m)}\t{plek}")
    kop = f"LTC1\t{time.strftime('%Y-%m-%dT%H:%M:%S')}\t{len(regels)}\t{ctx.cfg['telefoon_bibliotheek'].strip('/')}"
    return "\n".join([kop, *regels, "EINDE", ""]), len(regels), sum(1 for r in regels if not r.endswith("\t\t"))


def heeft_galerij(tel):
    try:
        return f"package:{APP}\n" in tel.shell(f"pm list packages {APP}") + "\n"
    except TelefoonFout:
        return False


def stand(tel):
    """Wat LTC Galerij nu meldt, of None (niet geïnstalleerd, of een versie van vóór 30 dec)."""
    code, uit, _ = tel._run(["shell", f"content read --uri {ADRES}/stand"], timeout=60)
    m = re.search(r"\{.*\}", uit, re.S)
    try:
        return json.loads(m.group(0)) if m else None
    except ValueError:
        return None


def moet_lijst(ctx, op_telefoon):
    """Alleen kijken: heeft LTC Galerij een lijst nodig? op_telefoon: {rel: {"g": grootte}}"""
    try:
        s = stand(ctx.telefoon) if op_telefoon and heeft_galerij(ctx.telefoon) else None
    except TelefoonFout:
        return False
    return s is not None and (s.get("verwacht") != len(op_telefoon) or bool(s.get("ontbreekt"))
                              or s.get("plek_gevonden", 0) < s.get("plek_verwacht", 0))


def stuur(ctx, op_telefoon, wacht=90):
    """Lijst naar LTC Galerij. -> wat de app daarna meldt, of None als hij er niet is of het niet kent."""
    tel = ctx.telefoon
    if not heeft_galerij(tel):
        return None
    voor = stand(tel)
    if voor is None:                                       # sommige telefoons starten een app niet vanzelf: even openen
        tel._run(["shell", f"monkey -p {APP} -c android.intent.category.LAUNCHER 1"], timeout=30)
        time.sleep(4)
        voor = stand(tel)
        if voor is None:
            return None
    tekst, _, _ = maak(ctx, op_telefoon)
    tel._run(["shell", f"content write --uri {ADRES}/lijst"], timeout=120, invoer=tekst.encode("utf-8"))
    _, uit, _ = tel._run(["shell", f"content call --uri {ADRES} --method lijst"], timeout=120)
    if "uitkomst=goed" not in uit:
        return {"fout": "de lijst kwam niet goed over"}
    gemaakt, eind = tekst.split("\t", 2)[1], time.time() + wacht
    while True:
        s = stand(tel) or {}
        klaar = s.get("lijst") == gemaakt and s.get("ontbreekt") == 0 and s.get("plek_gevonden", 0) >= s.get("plek_verwacht", 0)
        if klaar or time.time() >= eind:
            return s
        time.sleep(TUSSEN)


def android_ziet(ctx, op_telefoon):
    """Paden in de kopie die Android (nog) niet in zijn lijst heeft staan."""
    troot = f"{ctx.cfg['telefoon_root']}/{ctx.cfg['telefoon_bibliotheek'].strip('/')}"
    ziet = {f["pad"]: f["grootte"] for f in ctx.telefoon.galerij(f"/{ctx.cfg['telefoon_bibliotheek'].strip('/')}/")}
    return [p for p in (f"{troot}/{rel}" for rel in op_telefoon) if p not in ziet], len(ziet)


def controleer(ctx, op_telefoon, meld=lambda tekst: None):
    """Na een export. -> (zin voor de gebruiker, [problemen]). Problemen zijn alleen dingen waar hij iets aan heeft."""
    zinnen, fouten = [], []
    meld("Kijken of Android alles ziet")
    mist, n = android_ziet(ctx, op_telefoon)
    if mist and n + len(mist):                             # nog eens laten zoeken; een klein aantal één voor één
        if len(mist) <= LOS_ZOEKEN:
            for p in mist:
                ctx.telefoon._run(["shell", f"content call --uri content://media --method scan_file --arg {shlex.quote(p)}"], timeout=60)
        else:
            ctx.telefoon.media_bijwerken()
        mist, n = android_ziet(ctx, op_telefoon)
    if mist:
        fouten.append(f"Android laat {len(mist)} van de {len(op_telefoon)} foto's nog niet zien (bijvoorbeeld {mist[0].rsplit('/', 1)[-1]}). "
                      "Ze staan wel goed op je telefoon. Start de telefoon opnieuw op en doe daarna een nieuwe proef")
    else:
        zinnen.append(f"Android ziet alle {len(op_telefoon)} foto's en video's.")
    meld("Lijst met datums en plekken naar LTC Galerij")
    s = stuur(ctx, op_telefoon)
    if s and s.get("fout"):
        zinnen.append(f"LTC Galerij: {s['fout']}; bij de volgende keer opnieuw.")
    elif s and s.get("toegang") == "GEEN":
        zinnen.append("Open LTC Galerij op je telefoon en geef toegang tot je foto's.")
    elif s and s.get("verwacht"):
        if s["ontbreekt"] or s["plek_gevonden"] < s["plek_verwacht"]:
            zinnen.append(f"LTC Galerij is nog bezig: {s['verwacht'] - s['ontbreekt']} van {s['verwacht']} foto's, "
                          f"{s['plek_gevonden']} van {s['plek_verwacht']} op de kaart. Open de app even.")
        else:
            zinnen.append(f"LTC Galerij heeft alles, met {s['plek_gevonden']} op de kaart.")
    return " ".join(zinnen), fouten
