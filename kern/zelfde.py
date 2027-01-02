"""Is dit dezelfde foto, ook al zette de laptop er later een datum of plek in? (30 dec)
De laptop schrijft gegevens vooraan in een foto en vooraan of achteraan in een video. Het beeld zelf blijft gelijk. Daarom: zelfde naam,
bijna even groot, en de laatste 8 KB gelijk (of bij een video de eerste 8 KB). Zo haalt Ophalen een WhatsApp-foto niet nog eens op.
Staat de inhoudsopgave (moov) van een video achteraan, dan zet ExifTool haar naar voren: begin én eind veranderen. Zie begin_zonder_index."""
import hashlib, os, re, struct

BLOK, SPELING = 8192, 70_000


def kale_naam(naam):
    """'IMG-…-WA0001 (2).jpg' op de laptop is 'IMG-…-WA0001.jpg' op de telefoon."""
    b, e = os.path.splitext(naam.lower())
    return re.sub(r" \(\d+\)$", "", b) + e


def vinger(pad):
    with open(pad, "rb") as f:
        kop = f.read(BLOK)
        f.seek(max(0, os.path.getsize(pad) - BLOK))
        return hashlib.md5(kop).hexdigest(), hashlib.md5(f.read(BLOK)).hexdigest()


def begin_zonder_index(pad):
    """md5 van de eerste 8 KB zoals die waren vóór ExifTool de inhoudsopgave (moov) en XMP (uuid) vóór het beeld zette; None als het niet kan."""
    voor = b""
    with open(pad, "rb") as f:
        while True:
            plek, kop = f.tell(), f.read(16)
            if len(kop) < 8:
                return None
            n, soort = struct.unpack(">I", kop[:4])[0], kop[4:8]
            if n == 1 and len(kop) == 16:
                n = struct.unpack(">Q", kop[8:])[0]
            f.seek(plek)
            if soort == b"mdat":
                return hashlib.md5((voor + f.read(BLOK))[:BLOK]).hexdigest() if n == 0 or n >= 16 else None
            if n < 8:
                return None
            if soort not in (b"moov", b"uuid") and len(voor) < BLOK:
                voor += f.read(min(n, BLOK))
            f.seek(plek + n)


def al_op_laptop(telefoon, kandidaten, laptop):
    """kandidaten: [{"pad", "grootte"}] van de telefoon; laptop: {kale naam: [(pad, grootte)]}. -> {telefoonpad: [laptoppad, ...]} voor wat de laptop al heeft."""
    paren = {}
    for f in kandidaten:
        rij = [p for p, g in laptop.get(kale_naam(f["pad"].rsplit("/", 1)[-1]), []) if abs(g - f["grootte"]) <= SPELING]
        if rij:
            paren[f["pad"]] = rij
    if not paren:
        return {}
    index = {}

    def _index(p):
        if p not in index:
            try:
                index[p] = begin_zonder_index(p)
            except OSError:
                index[p] = None
        return index[p]
    ver, hier, uit = telefoon.vingers(list(paren)), {}, {}
    for pad, rij in paren.items():
        video = pad.lower().endswith((".mp4", ".mov", ".3gp", ".m4v"))
        gelijk = []
        for p in rij:
            try:
                if p not in hier:
                    hier[p] = vinger(p)
            except OSError:
                continue
            a, b = ver.get(pad), hier[p]
            if a and (a[1] == b[1] or (video and a[0] in (b[0], _index(p)))):
                gelijk.append(p)
        if gelijk:
            uit[pad] = gelijk
    return uit
