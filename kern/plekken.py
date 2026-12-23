"""Bij een GPS-punt alle namen waarmee je het zou zoeken (23 dec): wijk, stad, streek, bekende plek en land.
Alleen de dichtstbijzijnde stad is te weinig: een foto in Kyoto heet dan 'Kamigyo-ku' en Jiufen heet 'Keelung'.
Bronnen: plekken.csv.gz (GeoNames, plaatsen >= 1.000 inwoners met streek), steden.csv (andere schrijfwijzen), plekken_eigen.txt."""
import functools, gzip, os, re, threading
from kern import plaatsen

HIER = os.path.dirname(__file__)
KLEIN_KM = 15                                      # dorp of wijk: hooguit zo ver weg
STREEK_NL = {"South Holland": "Zuid-Holland", "North Holland": "Noord-Holland", "North Brabant": "Noord-Brabant"}
_ACHTER = re.compile(r" (?:shi|ku|cho|machi|city)$")   # Nara-shi -> nara, Kidapawan City -> kidapawan
_D = {}
_LOCK = threading.Lock()


def norm(t):
    """Zelfde vergelijking als bij plaatsen, en apostrofs tellen niet mee (foto's = fotos)."""
    return plaatsen._plat(re.sub("['’‘`]", "", t or ""))


def _laad():
    with _LOCK:
        if not _D:
            import numpy as np
            with gzip.open(os.path.join(HIER, "plekken.csv.gz"), "rt", encoding="utf-8") as f:
                klein = [r.rstrip("\n").split(";") for r in f if not r.startswith("#")]
            klein.sort(key=lambda r: float(r[1]))                  # op breedtegraad: dan hoeft bij() maar een strook te bekijken
            steden = sorted(plaatsen._steden(), key=lambda s: s[1])
            eigen = []
            for r in plaatsen._regels("plekken_eigen.txt"):
                n, la, lo, km, cc = r.split(";")
                eigen.append((n.split("|"), float(la), float(lo), float(km), cc.strip()))
            _D["klein_xy"] = np.array([(float(r[1]), float(r[2])) for r in klein])
            _D["steden_xy"] = np.array([(s[1], s[2]) for s in steden])
            _D["bereik"] = np.array([_bereik(s[4]) for s in steden])
            _D["eigen"], _D["steden"], _D["klein"] = eigen, steden, klein
    return _D


def _bereik(inwoners):
    """Zo ver (km) hoort een foto nog bij die stad: Taipei ruim, een stadje alleen als het de dichtstbijzijnde is."""
    for grens, km in ((5_000_000, 20), (1_000_000, 16), (400_000, 8), (100_000, 5)):
        if inwoners >= grens:
            return km
    return 0


def _strook(xy, la, lo, km):
    """(rijnummers, km) van alles binnen `km` van het punt."""
    import numpy as np
    a, b = np.searchsorted(xy[:, 0], (la - km / 111, la + km / 111))
    d = _km(xy[a:b], la, lo)
    raak = (d <= km).nonzero()[0]
    return raak + a, d[raak]


def _km(xy, la, lo):
    import numpy as np
    dlon = (xy[:, 1] - lo + 180) % 360 - 180
    return 111.2 * np.hypot(xy[:, 0] - la, dlon * np.cos(np.radians(la)))


@functools.lru_cache(maxsize=20000)
def schrijfwijzen(naam, cc):
    """{genormaliseerd: mooi}: de naam zelf plus de andere schrijfwijzen van een stad in dat land (Tokyo/Tokio)."""
    n, st = norm(naam), plaatsen._steden()
    uit = {n: naam}
    hits = [st[i] for i in plaatsen._C["index"].get(plaatsen._plat(naam), []) if not cc or st[i][3] == cc]
    # alleen de stad die zo HEET (of zo heette vóór de Nederlandse naam: Tokyo -> Tokio), niet een wijk met die bijnaam
    stad = next((s for s in hits if norm(s[0]) == n), None) or next((s for s in hits if s[5] and norm(s[5][0]) == n), None)
    if stad:
        for x in (stad[0],) + stad[5]:
            uit.setdefault(norm(x), stad[0])
    for k in list(uit):
        kort = _ACHTER.sub("", k)
        if kort != k and len(kort) > 2:
            uit.setdefault(kort, uit[k])
    uit.pop("", None)
    return uit


@functools.lru_cache(maxsize=20000)
def bij(la, lo):
    """{namen: {genormaliseerd: mooi}, cc, hoofd: naam voor in lijstjes, label: tekst voor op het scherm}.
    Punt midden op zee of zo: geen namen."""
    import numpy as np
    d = _laad()
    is_, km_s = _strook(d["steden_xy"], la, lo, plaatsen.MAX_KM)
    ik, km_k = _strook(d["klein_xy"], la, lo, KLEIN_KM)
    stad = d["steden"][is_[km_s.argmin()]] if len(is_) else None
    klein = d["klein"][ik[km_k.argmin()]] if len(ik) else None
    if not stad and not klein:
        return {"namen": {}, "cc": None, "hoofd": None, "label": ""}
    cc = klein[3] if klein and (not stad or km_k.min() <= km_s.min()) else stad[3]
    namen = {}

    def erbij(naam):
        for k, mooi in schrijfwijzen(naam, cc).items():
            namen.setdefault(k, mooi)
    groot = [d["steden"][x] for x in is_[km_s <= d["bereik"][is_]] if d["steden"][x][3] == cc]
    groot.sort(key=lambda s: -s[4])
    eigen = [e for e in d["eigen"] if e[4] == cc and float(_km(np.array([(e[1], e[2])]), la, lo)[0]) <= e[3]]
    for e in eigen:
        for n in e[0]:
            namen[norm(n)] = e[0][0]
    for s in groot:
        erbij(s[0])
    if stad and stad[3] == cc:
        erbij(stad[0])
    if klein and klein[3] == cc:
        erbij(klein[0])
        if klein[4]:
            erbij(STREEK_NL.get(klein[4], klein[4]))
            namen.setdefault(norm(klein[4]), STREEK_NL.get(klein[4], klein[4]))
    dichtbij = klein[0] if klein and klein[3] == cc else stad[0]
    hoofd = eigen[0][0][0] if eigen else groot[0][0] if groot else (stad[0] if stad and stad[3] == cc else dichtbij)
    delen = []
    for x in (eigen[0][0][0] if eigen else dichtbij, groot[0][0] if groot else hoofd, plaatsen.land_naam(cc)):
        if x and norm(x) not in {norm(y) for y in delen}:
            delen.append(x)
    return {"namen": namen, "cc": cc, "hoofd": re.sub(r"-(?:shi|ku)$", "", hoofd), "label": ", ".join(delen)}


def bekend(k):
    """Mooie naam als dit een echte plaats is (ook als je er geen foto's hebt), anders None."""
    for namen, *_ in _laad()["eigen"]:
        if k in [norm(n) for n in namen]:
            return namen[0]
    st = plaatsen._steden()
    hits = [st[i][0] for i in plaatsen._C["index"].get(k, [])]
    return next((h for h in hits if norm(h) == k), hits[0] if hits and len(k) >= 5 else None)
