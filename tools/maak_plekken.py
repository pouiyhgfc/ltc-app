"""Maakt kern/plekken.csv.gz (23 dec, zoeken): dorpen en steden >= 1.000 inwoners, met de streek of provincie erbij.
Data: GeoNames (CC BY 4.0, geonames.org), via geonamescache (cities1000.json) en reverse_geocoder (rg_cities1000.csv: streken).
Gebruik: python tools/maak_plekken.py <geonamescache/data> <rg_cities1000.csv>"""
import csv, gzip, io, json, os, sys
import numpy as np
KERN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "kern")


def main(gn, rg):
    steden = json.load(open(os.path.join(gn, "cities1000.json"), encoding="utf-8")).values()
    per_land = {}
    for r in csv.DictReader(open(rg, encoding="utf-8")):
        per_land.setdefault(r["cc"], []).append((float(r["lat"]), float(r["lon"]), r["admin1"]))
    per_land = {cc: (np.array([x[:2] for x in v]), [x[2] for x in v]) for cc, v in per_land.items()}
    uit = io.StringIO()
    uit.write("# naam;lat;lon;land;streek. Bron: GeoNames (CC BY 4.0, geonames.org); gemaakt met tools/maak_plekken.py\n")
    for s in sorted(steden, key=lambda s: (s["countrycode"], s["name"])):
        la, lo, streek = s["latitude"], s["longitude"], ""
        if s["countrycode"] in per_land:
            xy, namen = per_land[s["countrycode"]]
            d = (xy[:, 0] - la) ** 2 + ((xy[:, 1] - lo) * np.cos(np.radians(la))) ** 2
            streek = namen[int(d.argmin())]
        uit.write(";".join((s["name"].replace(";", ","), f"{la:.3f}", f"{lo:.3f}", s["countrycode"], streek.replace(";", ","))) + "\n")
    with open(os.path.join(KERN, "plekken.csv.gz"), "wb") as f:                   # mtime=0: zelfde invoer = zelfde bestand
        with gzip.GzipFile(fileobj=f, mode="wb", compresslevel=9, mtime=0, filename="") as g:
            g.write(uit.getvalue().encode("utf-8"))


if __name__ == "__main__":
    main(*sys.argv[1:3])
