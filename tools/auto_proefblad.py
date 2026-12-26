"""Proefblad voor Auto in de foto-editor: vergelijkt origineel, oude Auto en nieuwe Auto.

Gebruik:
  python tools/auto_proefblad.py <map> [--max 30] [--uit pad.html]

Leest <map> alleen en schrijft één zelfstandige HTML-pagina buiten de repo.
De nieuwe Auto wordt direct vanuit static/bewerken.js aangeroepen (Playwright).
"""
import argparse
import base64
import html
import io
import math
import os
import sys
import tempfile

import numpy as np
from PIL import Image

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HIER)
sys.path.insert(0, REPO)

from kern import render  # noqa: E402


def oude_auto(arr):
    """Exacte kopie van de oude Auto uit static/bewerken.js (vóór fase 1), bewaard voor vergelijking."""
    h, w, _ = arr.shape
    max_z = 256
    s = min(1.0, max_z / max(w, h))
    kw = max(1, round(w * s))
    kh = max(1, round(h * s))
    klein = np.asarray(Image.fromarray(arr).resize((kw, kh), Image.Resampling.BILINEAR), dtype=np.float32)
    r, g, b = klein[..., 0], klein[..., 1], klein[..., 2]
    lum = np.clip(np.rint(0.2126 * r + 0.7152 * g + 0.0722 * b), 0, 255).astype(np.int32)
    hist = np.bincount(lum.ravel(), minlength=256)
    n = kw * kh
    acc = 0
    p1 = 0
    for i in range(256):
        acc += int(hist[i])
        if acc >= n * 0.01:
            p1 = i
            break
    acc = 0
    p99 = 255
    for i in range(256):
        acc += int(hist[i])
        if acc >= n * 0.99:
            p99 = i
            break
    l1, l99 = p1 / 255.0, p99 / 255.0
    bereik = max(0.15, l99 - l1)
    klem = lambda v, m=0.5: max(-m, min(m, round(v, 2)))
    mid = (l1 + l99) / 2.0
    belichting = klem(math.log2(0.5 / max(0.1, mid)))
    contrast = klem((0.9 / bereik - 1.0) * 0.6)
    sum_r = float(np.sum(r))
    sum_b = float(np.sum(b))
    verhouding = (sum_b + 1.0) / (sum_r + 1.0)
    warmte = klem((verhouding - 1.0) * 0.8)
    return {
        "belichting": belichting,
        "contrast": contrast,
        "schaduwen": 0.0,
        "lichte_delen": 0.0,
        "warmte": warmte,
    }


def _naar_jpeg_data_uri(arr, kwaliteit=82):
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="JPEG", quality=kwaliteit)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _fmt_recept(r):
    def f(k):
        v = float(r.get(k, 0.0))
        return ("+" if v > 0 else "") + f"{v:.2f}".replace(".", ",")
    return (
        f"bel {f('belichting')} · con {f('contrast')} · "
        f"sch {f('schaduwen')} · licht {f('lichte_delen')} · war {f('warmte')}"
    )


def _verzamel_fotos(bronmap, max_aantal):
    gevonden = []
    for wortel, _, bestanden in os.walk(bronmap):
        for naam in sorted(bestanden):
            if os.path.splitext(naam)[1].lower() in render.FOTO:
                gevonden.append(os.path.join(wortel, naam))
    gevonden.sort()
    return gevonden[:max(1, int(max_aantal))]


def maak_proefblad(bronmap, uitpad, max_aantal=30, max_zijde=520):
    from playwright.sync_api import sync_playwright

    bronmap = os.path.abspath(bronmap)
    uitpad = os.path.abspath(uitpad)
    if os.path.commonpath([uitpad, REPO]) == REPO:
        raise ValueError("Uitvoerbestand moet buiten de repo staan")
    fotos = _verzamel_fotos(bronmap, max_aantal)
    if not fotos:
        raise ValueError(f"Geen foto's gevonden in {bronmap}")

    bewerken_js = open(os.path.join(REPO, "static", "bewerken.js"), encoding="utf-8").read()
    kaarten = []

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        page = br.new_page()
        page.set_content("<!doctype html><html><body></body></html>")
        page.add_script_tag(content=bewerken_js)

        for pad in fotos:
            try:
                with Image.open(pad) as raw:
                    im = render.rechtop_srgb(raw).convert("RGB")
            except Exception as e:
                print(f"Overgeslagen ({os.path.basename(pad)}): {e}", file=sys.stderr)
                continue
            im.thumbnail((max_zijde, max_zijde), Image.Resampling.LANCZOS)
            arr = np.asarray(im, dtype=np.uint8)
            orig_uri = _naar_jpeg_data_uri(arr, kwaliteit=86)

            r_oud = oude_auto(arr)
            arr_oud = render.pas_toe(arr, {**render.NEUTRAAL_FOTO, **r_oud})
            oud_uri = _naar_jpeg_data_uri(arr_oud)

            r_nieuw = page.evaluate("""async (src) => {
                const img = new Image();
                await new Promise((res, rej) => { img.onload = res; img.onerror = rej; img.src = src; });
                return window.Bewerk.berekenAutoVoorBeeld(img);
            }""", orig_uri)
            arr_nieuw = render.pas_toe(arr, {**render.NEUTRAAL_FOTO, **r_nieuw})
            nieuw_uri = _naar_jpeg_data_uri(arr_nieuw)

            rel = os.path.relpath(pad, bronmap)
            kaarten.append(f"""
            <article class="kaart">
              <h2>{html.escape(rel)}</h2>
              <div class="rij">
                <figure><img src="{orig_uri}" alt="Origineel"><figcaption>Origineel</figcaption></figure>
                <figure><img src="{oud_uri}" alt="Oude Auto"><figcaption>Oude Auto<br><span>{html.escape(_fmt_recept(r_oud))}</span></figcaption></figure>
                <figure><img src="{nieuw_uri}" alt="Nieuwe Auto"><figcaption>Nieuwe Auto<br><span>{html.escape(_fmt_recept(r_nieuw))}</span></figcaption></figure>
              </div>
            </article>""")
        br.close()

    pagina = f"""<!doctype html>
<html lang="nl">
<head>
<meta charset="utf-8">
<title>Auto-proefblad</title>
<style>
  body {{ margin: 24px; background: #161513; color: #ece7df; font-family: system-ui, -apple-system, sans-serif; }}
  h1 {{ margin: 0 0 6px; font-weight: 500; }}
  .sub {{ margin: 0 0 24px; color: #a8a196; font-size: 14px; }}
  .kaart {{ background: #211f1c; border-radius: 14px; padding: 16px; margin-bottom: 18px; }}
  .kaart h2 {{ margin: 0 0 12px; font-size: 15px; font-weight: 600; color: #ece7df; }}
  .rij {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }}
  figure {{ margin: 0; display: flex; flex-direction: column; gap: 6px; }}
  img {{ width: 100%; height: auto; border-radius: 8px; background: #0f0e0d; display: block; }}
  figcaption {{ font-size: 13px; color: #ece7df; }}
  figcaption span {{ color: #a8a196; font-variant-numeric: tabular-nums; font-size: 12px; }}
  @media (max-width: 820px) {{ .rij {{ grid-template-columns: 1fr; }} }}
</style>
</head>
<body>
<h1>Auto-proefblad</h1>
<p class="sub">{len(kaarten)} foto's vergeleken (origineel, oude Auto, nieuwe Auto).</p>
{''.join(kaarten)}
</body>
</html>
"""
    os.makedirs(os.path.dirname(uitpad) or ".", exist_ok=True)
    with open(uitpad, "w", encoding="utf-8") as f:
        f.write(pagina)
    return uitpad, len(kaarten)


def main():
    p = argparse.ArgumentParser(description="Vergelijk oude en nieuwe Auto op foto's uit een map (alleen lezen).")
    p.add_argument("map", help="Map met foto's (wordt alleen gelezen)")
    p.add_argument("--max", dest="max_aantal", type=int, default=30, help="Maximaal aantal foto's (standaard 30)")
    p.add_argument("--uit", default=os.path.join(tempfile.gettempdir(), "ltc-auto-proefblad.html"),
                   help="Uitvoerbestand (.html, buiten de repo)")
    args = p.parse_args()
    uit, n = maak_proefblad(args.map, args.uit, args.max_aantal)
    print(f"Proefblad geschreven ({n} foto's): {uit}")


if __name__ == "__main__":
    main()
