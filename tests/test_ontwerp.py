"""Nieuw ontwerp (23 dec): iconen, letters, offline en contrast."""
import glob, os, re
import pytest

STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")
TEKST = [p for e in ("html", "css", "js") for p in glob.glob(os.path.join(STATIC, "*." + e))]
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\u2139\u21BB\u21B6\u26F6\u25B6\u25BE\u25CB\u2630\u21C4]")


def lees(p):
    return open(p, encoding="utf-8").read()


def test_elk_gebruikt_icoon_bestaat():
    er = set(re.findall(r'<symbol id="i-([\w-]+)"', lees(os.path.join(STATIC, "iconen.svg"))))
    js = "\n".join(lees(p) for p in TEKST)
    nodig = set(re.findall(r'icoon\(\s*"([\w-]+)"', js)) | set(re.findall(r'icoon: "([\w-]+)"', js)) | set(re.findall(r'href="#i-([\w-]+)', js))
    assert nodig and not nodig - er


def test_iconen_zitten_in_de_pagina():
    """28 dec: een los icoonbestand werd bij elk nieuw icoon opnieuw opgehaald; het icoon was dan even weg."""
    assert not [p for p in TEKST if "iconen.svg#" in lees(p)]


def test_iconen_in_een_kleur():
    svg = lees(os.path.join(STATIC, "iconen.svg"))
    assert set(re.findall(r'(?:fill|stroke)="([^"]+)"', svg)) <= {"currentColor", "none"}


def test_niets_van_internet():
    for p in TEKST:
        for u in re.findall(r"""(?:src|href|url|@import)\s*[=(]\s*["']?(https?:[^"')\s]+)""", lees(p)):
            pytest.fail(f"{os.path.basename(p)}: {u}")


def _l(h):
    v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    v = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in v]
    return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]


def test_contrast():
    css = lees(os.path.join(STATIC, "thema.css")).split(':root[data-accent="blauw"]')[0]
    k = dict(re.findall(r"--([\w-]+): (#[0-9a-f]{6})", css))
    for voor, achter in [(v, a) for v in ("tekst", "zacht") for a in ("achter", "zijbalk", "vlak", "vlak2", "aan", "hover")] + [("accent-tekst", "accent")]:
        a, b = sorted((_l(k[voor]), _l(k[achter])))
        assert (b + .05) / (a + .05) >= 4.5, (voor, achter)


def test_geen_emoji():
    rest = {os.path.basename(p): sorted(set(EMOJI.findall(lees(p)))) for p in TEKST if EMOJI.search(lees(p))}
    assert not rest, rest
