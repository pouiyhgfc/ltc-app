"""Maakt kern/steden.csv uit geonamescache (pip download geonamescache; data GeoNames CC BY 4.0).
Gebruik: python tools/maak_steden.py <pad/naar/geonamescache/data>
Per stad: standaardnaam (Nederlands uit kern/nl_steden.txt, anders GeoNames) + andere Latijnse schrijfwijzen."""
import json, os, re, sys
HIER = os.path.dirname(os.path.abspath(__file__))
KERN = os.path.join(HIER, "..", "kern")
LATIJN = re.compile(r"^[A-Za-zÀ-ɏ' .\-]+$")


def main(data):
    d = json.load(open(os.path.join(data, "cities15000.json"), encoding="utf-8"))
    nl = {}
    for r in open(os.path.join(KERN, "nl_steden.txt"), encoding="utf-8"):
        if r.strip() and not r.startswith("#"):
            k, v = r.strip().split("=", 1)
            nl[tuple(k.split(";", 1))] = v
    with open(os.path.join(KERN, "steden.csv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("# Steden >= 15.000 inwoners. Bron: GeoNames (CC BY 4.0, geonames.org) via geonamescache (MIT). "
                "naam;lat;lon;land;inwoners;andere schrijfwijzen (|)\n")
        for v in sorted(d.values(), key=lambda v: -v["population"]):
            naam = nl.get((v["countrycode"], v["name"]), v["name"])
            gezien, alts = {naam.lower()}, []
            for a in [v["name"]] + v["alternatenames"]:
                a = a.strip()
                if not a or len(a) > 40 or not LATIJN.match(a) or (a.isupper() and len(a) <= 4) or a.lower() in gezien:
                    continue
                gezien.add(a.lower()); alts.append(a)
            f.write(f"{naam};{v['latitude']:.4f};{v['longitude']:.4f};{v['countrycode']};{v['population']};{'|'.join(alts)}\n")


if __name__ == "__main__":
    main(sys.argv[1])
