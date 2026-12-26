"""Tests voor nieuwe Auto, schaduwen/lichte delen, shader-pariteit en auto_proefblad (fase 1).

Roept de echte static/bewerken.js (echte Auto en echte WebGL2-shader / 2D-terugval) aan via Playwright.
"""
import base64
import io
import os
import sys
import numpy as np
import pytest
from PIL import Image

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from kern import render  # noqa: E402
from tools import auto_proefblad  # noqa: E402


def _laad_bewerken(page):
    bewerken_js = open(os.path.join(REPO, "static", "bewerken.js"), encoding="utf-8").read()
    page.set_content("<!doctype html><html><body></body></html>")
    page.add_script_tag(content=bewerken_js)


def _naar_png_uri(arr):
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _van_data_uri(uri):
    raw = base64.b64decode(uri.split(",", 1)[1])
    return np.asarray(Image.open(io.BytesIO(raw)).convert("RGB"), dtype=np.uint8)


def _lum(arr):
    return 0.2126 * arr[..., 0].astype(np.float64) + 0.7152 * arr[..., 1].astype(np.float64) + 0.0722 * arr[..., 2].astype(np.float64)


def _hue_deg(rgb):
    r, g, b = rgb[..., 0] / 255.0, rgb[..., 1] / 255.0, rgb[..., 2] / 255.0
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    d = mx - mn
    h = np.zeros_like(mx)
    m = d > 1e-6
    mr = m & (mx == r)
    mg = m & (mx == g) & ~mr
    mb = m & ~mr & ~mg
    h[mr] = (60.0 * ((g[mr] - b[mr]) / d[mr])) % 360.0
    h[mg] = (60.0 * ((b[mg] - r[mg]) / d[mg]) + 120.0) % 360.0
    h[mb] = (60.0 * ((r[mb] - g[mb]) / d[mb]) + 240.0) % 360.0
    return h


def _maak_testbeelden():
    rng = np.random.default_rng(7)
    H, W = 200, 260
    yy, xx = np.mgrid[0:H, 0:W]
    ruis = lambda s=6.0: rng.normal(0, s, (H, W, 3))

    # Tegenlicht: groot licht vlak (boven) naast donkere voorgrond (onder)
    tl = np.zeros((H, W, 3), np.float32)
    tl[:90] = np.array([220, 232, 246]) + (xx[:90, :, None] / W) * 12
    tl[90:] = np.array([32, 38, 30]) + np.sin(xx[90:, :, None] * 0.1) * 12 + (yy[90:, :, None] - 90) * 0.15
    tl = np.clip(tl + ruis(6), 0, 255).astype(np.uint8)

    # Goede foto: volledig bereik, neutraal, structuur + ruis
    goed = np.clip(np.stack([
        25 + 195 * (xx / W) + 15 * np.sin(yy * 0.08),
        30 + 185 * (xx / W) + 12 * np.cos(yy * 0.07),
        35 + 180 * (xx / W) - 10 * np.sin(yy * 0.06),
    ], axis=-1) + ruis(7), 0, 255).astype(np.uint8)

    # Zonsondergang: oranje-gouden lucht + donkere horizon
    zon = np.zeros((H, W, 3), np.float32)
    t = (yy[:130] / 130.0)[..., None]
    zon[:130] = (1 - t) * np.array([225, 110, 45]) + t * np.array([250, 175, 65])
    zon[130:] = np.array([45, 28, 22]) + np.sin(xx[130:, :, None] * 0.12) * 8
    zon = np.clip(zon + ruis(6), 0, 255).astype(np.uint8)

    # Nacht met echt felle lampen (enkele procenten felle punten op 255)
    nl = np.clip(np.full((H, W, 3), [18, 22, 30], np.float32) + np.sin(xx[..., None] * 0.09) * 8 + ruis(5), 0, 255)
    for (ly, lx) in [(40, 50), (45, 130), (42, 210), (110, 80), (115, 180)]:
        halo = np.exp(-(np.hypot(yy - ly, xx - lx) / 10.0) ** 2)[..., None]
        nl += halo * np.array([255, 240, 200])
    nl = np.clip(nl, 0, 255).astype(np.uint8)

    # Nacht zonder felle lampen
    nz = np.clip(np.full((H, W, 3), [20, 24, 32], np.float32) + 15 * (yy[..., None] / H) + np.sin(xx[..., None] * 0.1) * 6 + ruis(5), 0, 255).astype(np.uint8)

    # Grijs met blauwe zweem
    gb = 50 + 140 * (xx / W) + 15 * np.sin(yy * 0.08)
    blauw = np.clip(np.stack([gb - 18, gb, gb + 24], axis=-1) + ruis(6), 0, 255).astype(np.uint8)

    # Huidtint op fletse achtergrond
    huid = np.clip(np.full((H, W, 3), [132, 134, 133], np.float32) + 12 * np.sin(xx[..., None] * 0.05) + ruis(5), 0, 255)
    mh = (yy >= 55) & (yy < 145) & (xx >= 85) & (xx < 175)
    huid[mh] = np.clip(np.array([205, 152, 124]) + ruis(4)[mh], 0, 255)
    huid = huid.astype(np.uint8)

    # Zwart-wit (R == G == B)
    bw = np.clip(35 + 170 * (xx / W) + 20 * np.sin(yy * 0.09) + rng.normal(0, 7, (H, W)), 0, 255).astype(np.uint8)
    zw = np.stack([bw, bw, bw], axis=-1)

    # 26 dec: te donkere dagfoto's (goede foto, 1,5 en 3 stops te weinig licht) en een blauwe lucht boven een gekleurde voorgrond
    onder = lambda st: np.clip(255 * ((goed / 255.0) ** 2.2 * 2.0 ** -st) ** (1 / 2.2) + ruis(1.5), 0, 255).astype(np.uint8)
    lucht = np.zeros((H, W, 3), np.float32)
    lucht[:120] = np.array([95, 150, 215]) + (yy[:120, :, None] / 120) * 35
    lucht[120:] = np.array([150, 140, 95]) + np.sin(xx[120:, :, None] * 0.1) * 30
    lucht = np.clip(lucht + ruis(6), 0, 255).astype(np.uint8)

    # 26 dec: heiig (de goede foto achter een grijze waas), flets (minder contrast) en een egale lucht zonder randen
    heiig = np.clip(goed * 0.65 + np.array([200, 204, 209]) * 0.35 + ruis(1.0), 0, 255).astype(np.uint8)
    flets = np.clip((goed - 127.5) * 0.6 + 127.5 + ruis(1.0), 0, 255).astype(np.uint8)
    egaal = np.clip(np.array([165, 172, 180]) + (yy[..., None] / H) * 20 + ruis(1.0), 0, 255).astype(np.uint8)

    return {
        "heiig": heiig,
        "flets": flets,
        "egale_lucht": egaal,
        "donker_1_5": onder(1.5),
        "donker_3": onder(3.0),
        "blauwe_lucht": lucht,
        "tegenlicht": tl,
        "goed": goed,
        "zonsondergang": zon,
        "nacht_lamp": nl,
        "nacht_zonder": nz,
        "blauw_zweem": blauw,
        "huid": huid,
        "zwartwit": zw,
    }, mh


def test_shader_en_teken2d_gelijk_aan_pas_toe():
    pw = pytest.importorskip("playwright.sync_api")
    rng = np.random.default_rng(123)
    invoer = rng.integers(0, 256, (64, 64, 3), dtype=np.uint8)
    uri = _naar_png_uri(invoer)

    gevallen = [
        {"schaduwen": -1.0, "lichte_delen": 0.0},
        {"schaduwen": 0.0, "lichte_delen": 0.0},
        {"schaduwen": 1.0, "lichte_delen": 0.0},
        {"schaduwen": 0.0, "lichte_delen": -1.0},
        {"schaduwen": 0.0, "lichte_delen": 1.0},
        {"schaduwen": 1.0, "lichte_delen": -1.0},
        {"schaduwen": -1.0, "lichte_delen": 1.0},
        {"belichting": 0.4, "contrast": 0.25, "schaduwen": 0.7, "lichte_delen": -0.6, "verzadiging": 0.2, "warmte": -0.25},
        {"belichting": -0.3, "contrast": -0.2, "schaduwen": -0.5, "lichte_delen": 0.8, "verzadiging": -0.3, "warmte": 0.4},
    ]

    with pw.sync_playwright() as p:
        br = p.chromium.launch()
        page = br.new_page()
        _laad_bewerken(page)
        for rec in gevallen:
            vol = {**render.NEUTRAAL_FOTO, **rec}
            py_uit = render.pas_toe(invoer, vol)
            res = page.evaluate("""async ({src, r}) => {
                const img = new Image();
                await new Promise((res, rej) => { img.onload = res; img.onerror = rej; img.src = src; });
                return {
                    gl: window.Bewerk.tekenOpCanvas(img, r, false).toDataURL('image/png'),
                    d2: window.Bewerk.tekenOpCanvas(img, r, true).toDataURL('image/png'),
                };
            }""", {"src": uri, "r": vol})
            gl_uit = _van_data_uri(res["gl"])
            d2_uit = _van_data_uri(res["d2"])
            diff_gl = int(np.max(np.abs(gl_uit.astype(int) - py_uit.astype(int))))
            diff_d2 = int(np.max(np.abs(d2_uit.astype(int) - py_uit.astype(int))))
            assert diff_gl <= 2, f"WebGL2 shader wijkt {diff_gl} af bij {rec}"
            assert diff_d2 <= 2, f"teken2D wijkt {diff_d2} af bij {rec}"
        br.close()


def test_auto_op_alle_testbeelden():
    pw = pytest.importorskip("playwright.sync_api")
    beelden, mask_huid = _maak_testbeelden()

    with pw.sync_playwright() as p:
        br = p.chromium.launch()
        page = br.new_page()
        _laad_bewerken(page)

        for naam, arr in beelden.items():
            uri = _naar_png_uri(arr)
            res = page.evaluate("""async (src) => {
                const img = new Image();
                await new Promise((res, rej) => { img.onload = res; img.onerror = rej; img.src = src; });
                const auto = window.Bewerk.berekenAutoVoorBeeld(img);
                const c = window.Bewerk.tekenOpCanvas(img, auto, false);
                return { auto, out: c.toDataURL('image/png') };
            }""", uri)
            auto = res["auto"]
            uit = _van_data_uri(res["out"])
            l0, l1 = _lum(arr), _lum(uit)
            clip0 = float(np.mean(np.max(arr, axis=-1) >= 255)) * 100.0
            clip1 = float(np.mean(np.max(uit, axis=-1) >= 255)) * 100.0
            assert clip1 <= clip0 + 0.5, f"{naam}: clip steeg {clip0:.2f}% -> {clip1:.2f}% ({auto})"

            if naam == "tegenlicht":
                delta = float(np.median(l1[90:]) - np.median(l0[90:]))
                assert delta >= 20.0, f"tegenlicht donker mediaan {delta:+.1f} (< 20): {auto}"
            elif naam == "goed":
                gem = float(np.mean(np.abs(uit.astype(float) - arr.astype(float))))
                assert gem <= 3.0, f"goed gem. verschil {gem:.2f} (> 3): {auto}"
            elif naam == "zonsondergang":
                rb0 = float(np.mean(arr[..., 0].astype(float) - arr[..., 2].astype(float)))
                rb1 = float(np.mean(uit[..., 0].astype(float) - uit[..., 2].astype(float)))
                assert rb1 >= 0.9 * rb0, f"zonsondergang R-B {rb1:.1f} < 90% van {rb0:.1f}: {auto}"
            elif naam == "nacht_lamp":
                delta = float(np.median(l1) - np.median(l0))
                assert delta <= 15.0, f"{naam} mediaan {delta:+.1f} (> 15): {auto}"
            elif naam == "nacht_zonder":
                # Bewuste keuze (26 dec): zonder één lichtpunt is nacht in cijfers gelijk aan een veel te donkere dagfoto.
                # Zulke nachtfoto's zijn zeldzaam, dus Auto maakt lichter, maar het beeld blijft wel donker.
                assert np.median(l1) <= 80, f"{naam} mediaan {np.median(l1):.0f} (> 80): {auto}"
            elif naam.startswith("donker_"):
                doel = beelden["goed"].astype(float)
                f0, f1 = np.abs(arr - doel).mean(), np.abs(uit - doel).mean()
                assert f1 <= 0.55 * f0, f"{naam}: afstand tot de goede foto {f0:.0f} -> {f1:.0f}: {auto}"
            elif naam in ("heiig", "flets"):
                doel = beelden["goed"].astype(float)
                f0, f1 = np.abs(arr - doel).mean(), np.abs(uit - doel).mean()
                # waas gaat bewust maar voor 60% weg, met hooguit 0,5 contrast
                assert f1 <= 0.8 * f0, f"{naam}: afstand tot de goede foto {f0:.1f} -> {f1:.1f}: {auto}"
                if naam == "heiig":                          # contrast alleen maakt waas lichter; dat mag niet terugkomen
                    assert np.median(l1) <= np.median(l0), f"{naam} wordt lichter: {auto}"
                assert auto["contrast"] >= 0.1, f"{naam}: geen contrast: {auto}"
            elif naam == "egale_lucht":
                assert auto["contrast"] == 0, f"egale lucht krijgt contrast: {auto}"
            elif naam == "blauwe_lucht":
                assert abs(auto["warmte"]) <= 0.05, f"blauwe lucht krijgt een kleurcorrectie: {auto}"
            elif naam == "blauw_zweem":
                br0 = float(np.mean(arr[..., 2].astype(float) - arr[..., 0].astype(float)))
                br1 = float(np.mean(uit[..., 2].astype(float) - uit[..., 0].astype(float)))
                assert br1 <= 0.5 * br0, f"blauw_zweem B-R {br1:.1f} > 50% van {br0:.1f}: {auto}"
            elif naam == "huid":
                h0 = float(np.median(_hue_deg(arr[mask_huid])))
                h1 = float(np.median(_hue_deg(uit[mask_huid])))
                dh = abs((h1 - h0 + 180.0) % 360.0 - 180.0)
                assert dh <= 3.0, f"huid kleurtint verschoof {dh:.2f} graden (> 3): {auto}"
            elif naam == "zwartwit":
                mx_diff = int(np.max(np.max(uit, axis=-1) - np.min(uit, axis=-1)))
                assert mx_diff <= 1, f"zwart-wit RGB-verschil {mx_diff} (> 1): {auto}"
        br.close()


def test_auto_proefblad_tool(tmp_path):
    pytest.importorskip("playwright.sync_api")
    bron = tmp_path / "bron"
    bron.mkdir()
    beelden, _ = _maak_testbeelden()
    tijden = {}
    for naam in ("tegenlicht", "goed", "zonsondergang"):
        p = bron / f"{naam}.jpg"
        Image.fromarray(beelden[naam]).save(p, quality=92)
        tijden[p.name] = p.read_bytes()

    uit = tmp_path / "uit" / "proefblad.html"
    pad, n = auto_proefblad.maak_proefblad(str(bron), str(uit), max_aantal=2)
    assert n == 2
    assert os.path.isfile(pad)
    inhoud = open(pad, encoding="utf-8").read()
    assert "Origineel" in inhoud and "Oude Auto" in inhoud and "Nieuwe Auto" in inhoud
    assert "data:image/jpeg;base64," in inhoud
    assert "sch " in inhoud and "licht " in inhoud
    for naam, ruw in tijden.items():
        assert (bron / naam).read_bytes() == ruw
