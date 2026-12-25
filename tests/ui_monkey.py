"""Willekeurig klikken door de app + trips opslaan. Zoekt paginafouten en kapotte teksten."""
import json, os, random, re, sys, threading, tempfile, time, urllib.request
HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HIER)); sys.path.insert(0, HIER)
from playwright.sync_api import sync_playwright, expect
import demo, app as appmod
from kern.config import laad_config

CHROME = "/usr/bin/google-chrome" if os.path.exists("/usr/bin/google-chrome") else None
KAPOT = re.compile(r"\b(null|undefined|NaN|\[object Object\])\b")


def server(poort):
    cfg = laad_config(demo.maak_demo(os.path.join(tempfile.mkdtemp(), "d"), opnieuw=True))
    a, srv = appmod.start(cfg, poort=poort, browser=False)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_address[1]}", srv, cfg


def aap(pw, poort, stappen=120, seed=int(os.environ.get("SEED", 7))):
    base, srv, cfg = server(poort)
    rnd = random.Random(seed)
    br = pw.chromium.launch(executable_path=CHROME)
    page = br.new_page(viewport={"width": 1280, "height": 800})
    fouten = []
    page.on("pageerror", lambda e: fouten.append("js: " + str(e)))
    page.on("console", lambda m: m.type == "error" and "409" not in m.text and "400" not in m.text and fouten.append("console: " + m.text))
    page.on("dialog", lambda d: d.dismiss())
    page.goto(base + "/")
    expect(page.locator(".lamp").first).to_be_visible(timeout=15000)
    kapot = set()
    for i in range(stappen):
        if page.locator(".groot").count():
            page.keyboard.press("Escape")
        kandidaten = page.locator("button:visible:enabled, select:visible").all()
        if not kandidaten:
            continue
        k = rnd.choice(kandidaten)
        try:
            if k.evaluate("e => e.tagName") == "SELECT":
                opts = k.locator("option").all()
                if opts:
                    k.select_option(index=rnd.randrange(len(opts)))
            else:
                k.click(timeout=3000)
        except Exception:
            pass   # element verdween tussendoor: normaal bij herrenderen
        time.sleep(rnd.choice([0.05, 0.2, 0.6]))
        txt = page.locator("body").inner_text()
        for m in KAPOT.finditer(txt):
            kapot.add(txt[max(0, m.start() - 40): m.end() + 20].replace("\n", " "))
    br.close(); srv.shutdown()
    return fouten, kapot


def trips_opslaan(pw, poort):
    base, srv, cfg = server(poort)
    br = pw.chromium.launch(executable_path=CHROME)
    page = br.new_page()
    page.goto(base + "/#trips")
    expect(page.locator(".lamp").first).to_be_visible(timeout=15000)
    expect(page.locator("table.trips")).to_be_visible(timeout=15000)
    page.get_by_role("button", name="Trip toevoegen").click()
    rij = page.locator("table.trips tbody tr").last
    rij.locator('[data-k="van"]').fill("2026-12-10"); rij.locator('[data-k="tot"]').fill("2026-12-14")
    rij.locator('[data-k="map"]').fill("2026/2026-12 Malakka"); rij.locator('[data-k="plaats"]').fill("Malakka")
    rij.locator('[data-k="coord"]').fill("2.19, 102.25"); rij.locator('[data-k="tz"]').fill("Asia/Singapore")
    page.get_by_role("button", name="Opslaan").click()
    expect(page.locator(".melding.goed")).to_contain_text("Opgeslagen", timeout=10000)
    t = json.load(urllib.request.urlopen(base + "/api/trips"))
    malakka = [x for x in t if x["map"].endswith("Malakka")][0]
    assert malakka["locatie"] == {"plaats": "Malakka", "land": "", "lat": 2.19, "lon": 102.25}, malakka
    # foute invoer: tot voor van -> nette fout, niets opgeslagen (na opslaan is de tabel opnieuw getekend)
    rij = page.locator("table.trips tbody tr", has=page.locator('[data-k="map"][value="2026/2026-12 Malakka"]'))
    rij.locator('[data-k="tot"]').fill("2026-12-01")
    page.get_by_role("button", name="Opslaan").click()
    expect(page.locator(".melding.fout")).to_contain_text("na", timeout=10000)
    t2 = json.load(urllib.request.urlopen(base + "/api/trips"))
    assert [x for x in t2 if x["map"].endswith("Malakka")][0]["tot"] == "2026-12-14"
    br.close(); srv.shutdown()


if __name__ == "__main__":
    ok = True
    with sync_playwright() as pw:
        f, k = aap(pw, 19100)
        print(f"{len(f)} paginafouten, {len(k)} kapotte teksten", (f[:3], list(k)[:3]) if f or k else "")
        ok &= not f and not k
        try:
            trips_opslaan(pw, 19150); print("trips opslaan + foute invoer: goed")
        except Exception as e:
            ok = False; print("trips: MISLUKT", type(e).__name__, str(e)[:300])
    sys.exit(0 if ok else 1)
