"""Hoe lang duurt het? (27 dec) Voor alles wat over de kabel gaat: vooraf in de proef, en tijdens het uitvoeren hoeveel er nog komt.
Basis: gemeten tijden (kabeltest) per foto en per MB. Daarna leert hij van je eigen keren: snelheid.json onthoudt per actie hoeveel
sneller of trager het echt ging."""
import os, statistics
from .bestanden import lees_json, schrijf_json_atomair

BESTAND = "snelheid.json"
#            seconden per foto, MB per seconde (0 = er gaat niets over de kabel)
TARIEF = {"ophalen": (0.03, 30.0), "erop": (0.05, 18.0), "verplaatsen": (0.03, 0), "verwijderen": (0.01, 0), "laptop": (0.02, 0)}
SOORT = {"bijwerken": [("verplaatsen op telefoon", "verplaatsen"), ("verwijderen op telefoon", "verwijderen"), ("gewijzigd", "erop"), ("nieuw", "erop")],
         "vernieuwen": [("verplaatsen", "laptop"), ("naar quarantaine", "laptop"), ("vervangen door telefoon", "ophalen"), ("ophalen", "ophalen")],
         "ophalen": [("ophalen", "ophalen")]}
VAST = {"bijwerken": 12}                                 # na afloop: de Galerij laten bijwerken en alles controleren


def _lees(cfg):
    d = lees_json(os.path.join(cfg["werkmap"], BESTAND), {})
    return d if isinstance(d, dict) else {}


def bewaar_tarief(cfg, tarief):
    """Uit de kabeltest: de echte tijden van deze telefoon en kabel. Wat er eerder geleerd was hoort bij de oude tijden."""
    schrijf_json_atomair(os.path.join(cfg["werkmap"], BESTAND), {"tarief": tarief, "geleerd": {}})


def kosten(cfg, actie, items):
    """Geschatte seconden per item, in de volgorde waarin de actie ze afwerkt; None als deze actie geen schatting heeft."""
    if actie not in SOORT:
        return None
    d = _lees(cfg)
    tarief = {**TARIEF, **{k: tuple(v) for k, v in (d.get("tarief") or {}).items()}}
    factor = statistics.median((d.get("geleerd") or {}).get(actie) or [1.0])
    uit = []
    for uitkomst, soort in SOORT[actie]:
        per, mbs = tarief[soort]
        uit += [factor * (per + (i.get("grootte", 0) / 1e6 / mbs if mbs else 0)) for i in items if i["uitkomst"] == uitkomst]
    return uit


def leer(cfg, actie, geschat, echt):
    """Alleen van een keer die lang genoeg duurde om iets te zeggen."""
    if geschat < 20 or echt <= 0:
        return
    d = _lees(cfg)
    rij = (d.setdefault("geleerd", {})).setdefault(actie, [])
    oud = statistics.median(rij or [1.0])                 # de schatting bevatte de oude factor al
    rij.append(round(max(0.1, min(10.0, oud * echt / geschat)), 3))
    d["geleerd"][actie] = rij[-5:]
    schrijf_json_atomair(os.path.join(cfg["werkmap"], BESTAND), d)


def tekst(sec, kort=False):
    if sec < 50:
        return "< 1 min" if kort else "minder dan een minuut"
    m = max(1, round(sec / 60))
    return f"{m} min" if m < 90 else f"{m // 60} uur en {m % 60} min"


class Klok:
    """Hoeveel tijd is er nog nodig? Begint met de schatting en schuift op naar hoe snel het nu echt gaat."""
    def __init__(self, per_item, vast=0):
        self.vast, som = vast, [0.0]
        for k in per_item:
            som.append(som[-1] + k)
        self.som = som

    def rest(self, n, verstreken):
        gedaan = self.som[min(n, len(self.som) - 1)]
        factor = (verstreken + 15) / (gedaan + 15)         # 15 s aan vertrouwen in de schatting, zodat het begin niet springt
        return (self.som[-1] - gedaan) * factor + self.vast

    def geschat(self, n):
        return self.som[min(n, len(self.som) - 1)]
