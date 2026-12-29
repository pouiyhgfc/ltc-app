"""Is dit dezelfde foto, ook al zette de laptop er later een datum of plek in? (30 dec)
De laptop schrijft gegevens vooraan in een foto en vooraan of achteraan in een video. Het beeld zelf blijft gelijk. Daarom: zelfde naam,
bijna even groot, en de laatste 8 KB gelijk (of bij een video de eerste 8 KB). Zo haalt Ophalen een WhatsApp-foto niet nog eens op."""
import hashlib, os, re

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


def al_op_laptop(telefoon, kandidaten, laptop):
    """kandidaten: [{"pad", "grootte"}] van de telefoon; laptop: {kale naam: [(pad, grootte)]}. -> de paden die de laptop al heeft."""
    paren = {}
    for f in kandidaten:
        rij = [p for p, g in laptop.get(kale_naam(f["pad"].rsplit("/", 1)[-1]), []) if abs(g - f["grootte"]) <= SPELING]
        if rij:
            paren[f["pad"]] = rij
    if not paren:
        return set()
    ver, hier, uit = telefoon.vingers(list(paren)), {}, set()
    for pad, rij in paren.items():
        video = pad.lower().endswith((".mp4", ".mov", ".3gp", ".m4v"))
        for p in rij:
            try:
                hier.setdefault(p, vinger(p))
            except OSError:
                continue
            a, b = ver.get(pad), hier[p]
            if a and (a[1] == b[1] or (video and a[0] == b[0])):
                uit.add(pad)
                break
    return uit
