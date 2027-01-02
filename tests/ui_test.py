"""Klikt de hele route door de LTC-app en maakt screenshots. Gebruik: python tests/ui_test.py [uitmap]"""
import shutil, json, os, sys, threading, tempfile, time
HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HIER)); sys.path.insert(0, HIER)
from playwright.sync_api import sync_playwright, expect
import demo, testdata, app as appmod
from kern.config import laad_config

UIT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HIER, "..", "screenshots")
os.makedirs(UIT, exist_ok=True)
CHROME = "/usr/bin/google-chrome" if os.path.exists("/usr/bin/google-chrome") else None


def server(poort):
    root = tempfile.mkdtemp()
    cfg = laad_config(demo.maak_demo(os.path.join(root, "d"), opnieuw=True))
    os.makedirs(os.path.join(cfg["bibliotheek"], "2022", "Videotest"))      # 19 dec: video in de grote weergave
    from PIL import Image                                                  # 30 dec: map met veel dagen, om te zien of het beeld blijft staan
    d = os.path.join(cfg["bibliotheek"], "2022", "Veel dagen"); os.makedirs(d)
    for i in range(60):
        for j in range(1 + i * 7 % 19):
            Image.new("RGB", (60, 45), (4 * i, 12 * j, 120)).save(os.path.join(d, f"IMG_2022{1 + i // 28:02d}{1 + i % 28:02d}_1{j // 60}{j % 60:02d}00.jpg"))
    import testdata                                                        # 30 dec: één foto met zijn kleinere WhatsApp-kopie
    d = os.path.join(cfg["bibliotheek"], "2022", "Dubbeltest"); os.makedirs(d); im = testdata.plaatje(4321, w=1600, h=1200)
    im.save(os.path.join(d, "IMG_20220301_120000.jpg"), quality=95); im.resize((800, 600)).save(os.path.join(d, "IMG-20220302-WA0001.jpg"), quality=60)
    shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "sjabloon.mp4"), os.path.join(cfg["bibliotheek"], "2022", "Videotest", "clip.mp4"))
    a, srv = appmod.start(cfg, poort=poort, browser=False)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_address[1]}", srv, os.environ["NEP_ADB_DIR"]


def telefoon(nepdir, staat):
    p = os.path.join(nepdir, "state.json"); st = json.load(open(p)); st["staat"] = staat; json.dump(st, open(p, "w"))


def scherm(page, naam):
    page.locator(f'[data-scherm="{naam}"]').click()


def stap(page, naam):
    page.locator(f'[data-stap="{naam}"] .stapnaam').click()


GEZIEN = {}


def doorloop(page, wacht=90000):
    werk = page.locator("#werk")
    uit = werk.get_by_role("button", name="Uitvoeren")
    vink = werk.locator(".bevestig")
    start = werk.get_by_role("button", name="Starten")           # 31 dec: Ophalen en Back-up: één klik, tenzij er een waarschuwing is
    knop = start.or_(werk.get_by_role("button", name="Proefdraaien")); expect(knop).to_be_visible(); expect(uit).to_have_count(0)
    expect(werk.locator(".vereisten li").first).to_be_visible(); page.wait_for_timeout(200); kop = werk.locator("h2").first; hoogte = lambda k: k.bounding_box()["y"] - kop.bounding_box()["y"]; plek = (knop.bounding_box()["x"], hoogte(knop))
    if start.count():
        start.click(); af = werk.locator(".melding.goed, .melding.fout").first; toch = werk.get_by_role("button", name="Toch doorgaan")
        expect(af.or_(toch).first).to_be_visible(timeout=wacht)
        if toch.count():
            GEZIEN["toch"] = 1; expect(vink).to_have_count(0); expect(toch).to_be_enabled(); yield "proef"
            toch.click(); expect(af).to_be_visible(timeout=wacht)
        else:
            GEZIEN["meteen"] = 1; yield "proef"
        yield werk.locator(".melding").first.inner_text()
        return
    else:
        knop.dblclick()                                          # dubbelklik mag nooit meteen uitvoeren
    # 17 dec: bij een bevestig-waarschuwing blijft Uitvoeren uit tot "Toch doorgaan" is aangevinkt
    expect(uit).to_be_visible(timeout=wacht)
    expect(werk.get_by_role("button", name="Opnieuw proefdraaien")).to_be_visible(timeout=wacht)
    if vink.count() and vink.first.is_visible():
        expect(uit).to_be_disabled(); expect(vink.first).to_be_in_viewport(); expect(werk.locator(".melding").first).to_contain_text("zet het vinkje aan")
        page.screenshot(path=f"{UIT}/3c-vinkje.png")
        vink.first.check()
        GEZIEN["bevestig"] = GEZIEN.get("bevestig", 0) + 1
    expect(uit).to_be_enabled(timeout=wacht)
    b = (uit.bounding_box()["x"], hoogte(uit)); assert abs(b[0] - plek[0]) < 2 and abs(b[1] - plek[1]) < 2, f"de hoofdknop versprong: {plek} -> {b}"
    yield "proef"
    uit.click()
    expect(werk.locator(".melding.goed, .melding.fout").first).to_be_visible(timeout=wacht)
    yield werk.locator(".melding").first.inner_text()


def veel_dagen(page):
    """30 dec: na Gegevens aanpassen en Ctrl+Z blijft het beeld staan waar het stond; icoontjes tonen of datum en plek in het bestand zitten."""
    page.locator('.boom button[title="2022/Veel dagen"]').click()
    expect(page.locator(".raster .foto").first).to_be_visible(timeout=60000)
    vak = page.locator(".fotovak")
    vak.evaluate("v => { v.scrollTop = v.scrollHeight * .45; }"); page.wait_for_timeout(500)
    zicht = """v => { const r = v.getBoundingClientRect(); return [...v.querySelectorAll('.foto')].filter((f) => { const b = f.getBoundingClientRect();
        return b.top >= r.top + 5 && b.bottom <= r.bottom - 5; }).map((f) => [f.dataset.pad, Math.round(f.getBoundingClientRect().top)]); }"""
    voor = vak.evaluate(zicht); assert len(voor) >= 6, voor
    doel = voor[len(voor) // 2][0]
    blijft = lambda: {p: t for p, t in vak.evaluate(zicht)}
    for datum in (None, "2022-01-03"):                       # eerst alleen een land; dan een andere dag: de foto verhuist, het beeld niet
        page.locator(f".foto[data-pad={json.dumps(doel)}]").click(); page.locator("#bibmeta").click()
        expect(page.locator(".metapaneel .metanu")).not_to_contain_text("laden", timeout=15000)
        if datum: page.locator(".metapaneel input[type=date]").fill(datum)
        else: page.locator(".metapaneel input[aria-label=Plaats]").fill("Wenen"); page.locator(".metapaneel input[aria-label=Land]").fill("Oostenrijk"); page.locator(".metapaneel input[aria-label=Land]").blur()
        page.locator(".metapaneel").get_by_role("button", name="Opslaan").click()                # 31 dec: één klik
        expect(page.locator(".metapaneel")).to_have_count(0, timeout=20000); page.wait_for_timeout(700)
        nu = blijft(); zelfde = [p for p, t in voor if p != doel and p in nu and abs(nu[p] - t) <= 3]
        assert len(zelfde) >= (len(voor) - 1) * (.9 if not datum else .4), f"beeld versprong ({datum}): {len(zelfde)} van {len(voor)} op hun plek"
    expect(page.locator(f".foto[data-pad={json.dumps(doel)}] .kmeta.md.mp")).to_have_count(1)      # nu wel een plek (31 dec: door de getypte plaats) en een datum in het bestand
    expect(page.locator(f".foto[data-pad={json.dumps(voor[0][0])}] .kmeta")).to_have_count(0)      # en hier niet
    ander = voor[1][0]; testdata.exif(ander, "-XMP:City=Wenen", "-XMP:Country=Oostenrijk")       # plaats stond er al, nog geen punt: Opslaan zet hem alsnog op de kaart
    page.keyboard.press("Escape"); page.locator(f".foto[data-pad={json.dumps(ander)}]").click(); page.locator("#bibmeta").click()
    expect(page.locator(".metapaneel input[aria-label=Plaats]")).to_have_value("Wenen", timeout=15000); page.screenshot(path=f"{UIT}/4f-plaats.png")
    page.locator(".metapaneel").get_by_role("button", name="Opslaan").click(); expect(page.locator(".metapaneel")).to_have_count(0, timeout=20000)
    expect(page.locator(f".foto[data-pad={json.dumps(ander)}] .kmeta.mp")).to_have_count(1, timeout=15000); page.wait_for_timeout(500)
    page.keyboard.press("Control+z"); page.wait_for_timeout(1200)
    nu = blijft(); assert len([p for p, t in voor if p in nu and abs(nu[p] - t) <= 3]) >= len(voor) * .4, "beeld versprong na Ctrl+Z"
    page.locator('.boom button[title*="Kuching"]').first.click()
    expect(page.locator(".raster .kmeta").first).to_be_visible(timeout=15000); page.screenshot(path=f"{UIT}/4e-icoontjes.png")


def route(pw, poort):
    base, srv, nep = server(poort)
    br = pw.chromium.launch(executable_path=CHROME)
    page = br.new_page(viewport={"width": 1280, "height": 820})
    fouten = []
    page.on("console", lambda m: m.type == "error" and "409" not in m.text and fouten.append(m.text))
    page.on("pageerror", lambda e: fouten.append(str(e)))
    page.on("dialog", lambda d: d.accept())
    page.goto(base + "/")
    # Start: telefoon werkt, getallen verschijnen
    expect(page.locator(".telkaart")).to_contain_text("werkt", timeout=15000)
    expect(page.locator('[data-kaart="nieuw"] strong')).to_have_text("6", timeout=20000)
    page.screenshot(path=f"{UIT}/1-start-werkt.png")
    # Importeren: nieuwe foto's, sorteren, nakijken
    page.locator('[data-kaart="nieuw"] button').click()
    expect(page.get_by_role("heading", name="Nieuwe foto's", exact=True)).to_be_visible()
    stap(page, "ophalen"); s = doorloop(page); next(s); m = next(s); assert m.startswith("Gelukt"), m
    stap(page, "sorteren"); s = doorloop(page); next(s); m = next(s); assert m.startswith("Gelukt") and "Terugdraaien" in m, m
    # 31 dec: Terugdraaien zet alles terug in de import; daarna gewoon opnieuw
    terug = page.locator("#werk .knop.terug"); expect(terug).to_be_visible(timeout=10000); n = int(terug.inner_text().split("(")[1].rstrip(")")); assert n > 6
    page.screenshot(path=f"{UIT}/2a-terugdraaien.png"); terug.click()
    expect(page.locator("#werk .melding").first).to_have_text(f"{n} bestanden staan weer waar ze stonden.", timeout=30000); expect(terug).to_be_hidden()
    expect(page.locator("#werk .vereisten")).to_contain_text(f"Import: {n} bestanden")
    s = doorloop(page); next(s); m = next(s); assert m.startswith("Gelukt"), m; expect(terug).to_have_text(f"Terugdraaien ({n})", timeout=10000)
    scherm(page, "start"); scherm(page, "importeren"); stap(page, "sorteren"); expect(terug).to_have_text(f"Terugdraaien ({n})", timeout=10000)      # blijft er ook later
    page.screenshot(path=f"{UIT}/2-importeren.png", full_page=True)
    stap(page, "nakijken")
    page.get_by_role("button", name="Twijfelgevallen").click()
    kop = page.locator(".tw-kop h2")
    expect(kop).to_contain_text("geval 1 van", timeout=15000)
    page.keyboard.press("2")                                   # 2 = Zelfde foto (15 dec: één geval tegelijk)
    expect(kop).to_contain_text("geval 2 van", timeout=5000)
    # Exporteren: de laptop is de baas; een waarschuwing vraagt eerst "Toch doorgaan" (17 dec: geen verplicht vernieuwen meer)
    scherm(page, "exporteren"); stap(page, "bijwerken")
    expect(page.locator(".synclog")).to_be_visible()
    page.locator("#werk").get_by_role("button", name="Proefdraaien").click()
    expect(page.locator("#werk").get_by_role("button", name="Opnieuw proefdraaien")).to_be_visible(timeout=20000)
    expect(page.locator("#werk")).to_contain_text("duurt ongeveer")          # 27 dec: tijdschatting in de proef
    page.locator("#werk").get_by_text("duurt ongeveer").scroll_into_view_if_needed()
    page.screenshot(path=f"{UIT}/3-vangnet.png", full_page=True)
    # Vernieuwen (telefoon -> laptop) blijft kunnen, nu op eigen initiatief
    scherm(page, "importeren"); page.get_by_role("button", name="Vernieuwen").click()
    expect(page.locator("#werk h2")).to_have_text("Vernieuwen van telefoon")
    s = doorloop(page); next(s); m = next(s); assert m.startswith("Gelukt"), m
    scherm(page, "exporteren"); stap(page, "bijwerken")
    expect(page.locator(".synclog")).to_contain_text("Laatst naar telefoon", timeout=10000)
    s = doorloop(page); next(s); m = next(s); assert m.startswith("Gelukt"), m
    # 31 dec: alles staat op de telefoon, dus geen waarschuwing: Back-up en Ophalen zijn nu echt één klik
    stap(page, "backup"); s = doorloop(page); next(s); m = next(s); assert m.startswith("Gelukt"), m
    import testdata; testdata.plaatje(777).save(os.path.join(nep, "telefoon", "DCIM", "Camera", "IMG_20261204_090000.jpg"), quality=85)
    stap(page, "bijwerken"); s = doorloop(page); next(s); m = next(s); assert m.startswith("Gelukt"), m      # nog niet opgehaalde foto: hier blijft het vinkje "Toch doorgaan"
    scherm(page, "importeren"); stap(page, "ophalen"); s = doorloop(page); next(s); m = next(s); assert m.startswith("Gelukt. 1 nieuwe"), m
    page.screenshot(path=f"{UIT}/3b-een-klik.png")
    page.locator("#werk").get_by_role("button", name="Starten").click()                      # nog een keer: niets nieuws, en dan ook geen Uitvoeren
    expect(page.locator("#werk .melding").first).to_have_text("Geen nieuwe foto's op je telefoon.", timeout=30000); expect(page.locator("#werk").get_by_role("button", name="Uitvoeren")).to_have_count(0)
    # Bibliotheek: map openen, twee selecteren, verplaatsen, ongedaan maken
    scherm(page, "bibliotheek")
    page.locator(".boom button", has_text="Maleisië (Kuching)").first.click()
    expect(page.locator(".raster .foto").first).to_be_visible(timeout=15000)
    voor = page.locator(".raster .foto").count()
    assert page.evaluate("[...document.querySelectorAll('.raster')].length > 0 && [...document.querySelectorAll('.raster')].every((r) => getComputedStyle(r).contentVisibility === 'auto')"), "dag-secties missen content-visibility: auto"
    assert page.evaluate("[...document.querySelectorAll('.fotovak img')].every((i) => i.decoding === 'async' && i.loading === 'lazy')")
    fotos = page.locator(".raster .foto")
    fotos.nth(0).click(); fotos.nth(1).click(modifiers=["Control"]); fotos.nth(2).click(modifiers=["Control"])
    expect(page.locator(".bibbalk")).to_contain_text("3 gekozen")
    fotos.nth(1).click()                                                   # 17 dec: klik = alleen deze (Verkenner)
    expect(page.locator(".bibbalk")).to_contain_text("1 gekozen")
    page.keyboard.press("Control+a"); expect(page.locator(".bibbalk")).to_contain_text(f"{voor} gekozen")
    page.keyboard.press("Escape"); expect(page.locator(".bibbalk")).to_be_hidden(); expect(page.locator(".bibmeta")).to_contain_text(str(voor))
    page.locator(".dag").first.click()                                     # dagkop = hele dag
    expect(page.locator(".foto.gekozen")).to_have_count(page.locator(".raster").first.locator(".foto").count())
    page.keyboard.press("Escape")
    a, b = fotos.nth(0).bounding_box(), fotos.nth(1).bounding_box()        # slepen = rechthoek over twee foto's
    page.mouse.move(a["x"] + 5, a["y"] + 5); page.mouse.down()
    page.mouse.move(b["x"] + b["width"] - 5, b["y"] + b["height"] - 5, steps=8); page.mouse.up()
    expect(page.locator(".bibbalk")).to_contain_text("2 gekozen")
    page.evaluate("""() => { window.__vak = document.querySelector('.fotovak'); window.__laden = 0;
      new MutationObserver(() => { if (document.querySelector('.bib').textContent.includes('Laden…')) window.__laden++; })
        .observe(document.querySelector('.bib'), { childList: true, subtree: true }); }""")
    page.keyboard.press("Delete")                                          # Delete = naar quarantaine
    expect(page.locator(".raster .foto")).to_have_count(voor - 2, timeout=15000)
    assert page.evaluate("document.querySelector('.fotovak') === window.__vak"), "17 dec: na Delete niet hele map opnieuw tekenen"
    expect(page.locator(".bib .melding")).to_contain_text("Ctrl+Z")
    page.keyboard.press("Control+z")
    expect(page.locator(".raster .foto")).to_have_count(voor, timeout=15000)
    page.wait_for_function("[...document.querySelectorAll('.fotovak img')].every((i) => i.complete)")   # rijen liggen stil
    assert page.evaluate("window.__laden") == 0, "17 dec: geen 'Laden…' na Delete of Ctrl+Z"
    fotos.nth(0).click(); page.locator(".bibbalk select").first.focus()   # 19 dec: Delete werkt ook als een keuzemenu nog actief was
    page.keyboard.press("Delete")
    expect(page.locator(".raster .foto")).to_have_count(voor - 1, timeout=15000)
    page.keyboard.press("Control+z"); expect(page.locator(".raster .foto")).to_have_count(voor, timeout=15000)
    dagen = page.locator(".dag")                                           # 19 dec: Shift+klik op een latere dag = alles ertussen
    if dagen.count() > 1:
        dagen.first.click(); dagen.last.click(modifiers=["Shift"])
        expect(page.locator(".foto.gekozen")).to_have_count(voor)
    page.keyboard.press("Escape")
    page.locator(".boom button", has_text="Videotest").first.click()         # 19 dec: video afspelen in Bibliotheek
    page.locator(".raster .foto").first.dblclick()
    page.wait_for_function("document.querySelector('.groot video') && document.querySelector('.groot video').videoWidth > 0", timeout=20000)
    page.keyboard.press("Escape"); expect(page.locator(".groot")).to_have_count(0)
    page.locator("button[aria-label='Map weggooien']").click()                # 19 dec: map weggooien + Ctrl+Z
    page.locator("dialog[open] button[type=submit]").click()
    expect(page.locator(".boom button", has_text="Videotest")).to_have_count(0, timeout=15000)
    page.keyboard.press("Control+z")
    expect(page.locator(".boom button", has_text="Videotest")).to_have_count(1, timeout=15000)
    page.locator(".boom button", has_text="Maleisië (Kuching)").first.click()
    expect(page.locator(".raster .foto")).to_have_count(voor, timeout=15000)
    fotos.nth(0).click(); fotos.nth(1).click(modifiers=["Shift"])
    expect(page.locator(".bibbalk")).to_contain_text("2 gekozen")
    page.screenshot(path=f"{UIT}/4-bibliotheek.png")
    page.locator(".bibbalk select").select_option("2025")
    page.locator(".bibbalk").get_by_role("button", name="Verplaats").click()
    expect(page.locator(".raster .foto")).to_have_count(voor - 2, timeout=15000)
    page.locator(".bibkop").get_by_role("button", name="Ongedaan maken").click()
    expect(page.locator(".raster .foto")).to_have_count(voor, timeout=15000)
    page.keyboard.press("Escape")                                          # 17 dec: gegevens aanpassen, alleen proef
    expect(page.locator(".bibbalk")).to_be_hidden()
    fotos.nth(1).click()
    expect(page.locator("#bibmeta")).to_be_visible()
    expect(page.locator("#bibmeta")).to_be_enabled()
    page.locator("#bibmeta").click()
    expect(page.locator(".metapaneel")).to_be_visible()
    expect(page.locator(".metapaneel .metanu")).not_to_contain_text("laden", timeout=15000)   # 19 dec: huidige gegevens zichtbaar
    expect(page.locator(".metapaneel .metanu")).to_contain_text("met locatie")
    page.locator(".metapaneel input[aria-label=Land]").fill("Maleisi")                       # 19 dec: tikfout-hint
    page.locator(".metapaneel .metahint .linkknop").filter(has_text="Maleisië").click()
    expect(page.locator(".metapaneel input[aria-label=Land]")).to_have_value("Maleisië")
    page.locator(".metapaneel input[aria-label=Land]").fill("")
    page.locator(".metapaneel input[aria-label=Plaats]").fill("Kaohsuing")                     # wereldlijst steden
    page.locator(".metapaneel .metahint .linkknop").filter(has_text="Kaohsiung").click()
    expect(page.locator(".metapaneel input[aria-label=Plaats]")).to_have_value("Kaohsiung")
    page.locator(".metapaneel input[aria-label=Plaats]").fill("Munich")                        # andere schrijfwijze
    expect(page.locator(".metapaneel .metahint.info").first).to_contain_text("München (Duitsland)")
    page.locator(".metapaneel input[aria-label=Plaats]").blur()
    expect(page.locator(".metapaneel input[aria-label=Plaats]")).to_have_value("München")
    expect(page.locator(".metapaneel input[aria-label=Land]")).to_have_value("Duitsland")
    page.locator(".metapaneel input[aria-label=Plaats]").fill("")
    page.locator(".metapaneel input[aria-label=Land]").fill("")
    page.locator(".metapaneel").get_by_role("button", name="Opslaan").click(); expect(page.locator(".metapaneel .melding.fout")).to_contain_text("nog niets veranderd")
    page.locator(".metapaneel input[aria-label=Land]").fill("Maleisia"); page.locator(".metapaneel h3").click()   # onbekend land: eerst vragen, niets schrijven
    page.locator(".metapaneel").get_by_role("button", name="Opslaan").click()
    expect(page.locator(".metapaneel").get_by_role("button", name="Toch opslaan")).to_be_visible(timeout=15000); expect(page.locator(".metapaneel .melding.let")).to_contain_text("ken ik niet")
    page.locator(".metapaneel input[aria-label=Land]").fill(""); expect(page.locator(".metapaneel").get_by_role("button", name="Opslaan", exact=True)).to_be_visible()
    page.locator(".metapaneel input[type=date]").fill("2024-05-07")                         # typen kan nog steeds
    page.locator(".metapaneel input[type=date]").click()                                       # 30 dec: eigen kalender, ook in een venster
    expect(page.locator(".kal-titel")).to_have_text("mei 2024")
    page.screenshot(path=f"{UIT}/4c-kalender-dag.png")
    page.keyboard.press("Escape"); expect(page.locator(".kalender")).to_have_count(0); expect(page.locator(".metapaneel")).to_be_visible()
    page.locator(".metapaneel input[type=date]").click()
    page.locator('.kalender [data-dag="2024-05-06"]').click()
    expect(page.locator(".kalender")).to_have_count(0); expect(page.locator(".metapaneel input[type=date]")).to_have_value("2024-05-06")
    page.locator(".metapaneel").get_by_role("button", name="Voorbeeld").click()
    expect(page.locator(".metapaneel table tbody tr")).to_have_count(1, timeout=15000)
    expect(page.locator(".metapaneel").get_by_role("button", name="Opslaan")).to_be_enabled()
    page.screenshot(path=f"{UIT}/4c-gegevens-aanpassen.png")
    page.locator(".metapaneel").get_by_role("button", name="Annuleren").click()
    expect(page.locator(".metapaneel")).to_have_count(0)
    page.keyboard.press("Escape")
    page.locator(".raster .foto").first.dblclick()
    expect(page.locator(".groot img")).to_be_visible(); page.keyboard.press("Escape")
    expect(page.locator(".groot")).to_have_count(0)
    veel_dagen(page)
    # 30 dec: dubbele foto's
    page.locator("#onderhoud summary").click() if not page.locator('[data-scherm="dubbelen"]').is_visible() else None
    scherm(page, "dubbelen"); page.get_by_role("button", name="Zoeken", exact=True).click()
    expect(page.locator(".dub-groep")).to_have_count(1, timeout=60000)
    expect(page.locator(".dub-groep h3")).to_have_text("Lijkt hetzelfde"); expect(page.locator(".dub-foto.weg")).to_have_count(0)
    page.get_by_role("button", name="Alles aan").click(); expect(page.locator(".dub-foto.weg")).to_have_count(1)
    expect(page.locator(".dub-foto.weg strong")).to_contain_text("WA")
    page.screenshot(path=f"{UIT}/4d-dubbelen.png")
    page.locator(".dub-foto:not(.weg) input").click(); expect(page.locator(".dub-foto.weg")).to_have_count(1)      # er blijft er altijd één
    page.locator(".dub-foto:not(.weg) input").click()
    page.locator(".dub-beeld").first.click(); expect(page.locator(".dub-groot img")).to_have_count(2); page.keyboard.press("Escape")
    page.get_by_role("button", name="1 naar quarantaine").click()
    expect(page.locator(".dub-groep")).to_have_count(0, timeout=10000)
    page.get_by_role("button", name="Terugzetten").click(); expect(page.locator(".dub-groep")).to_have_count(1, timeout=10000)
    # Trips
    scherm(page, "trips")
    rij = page.locator("table.trips tbody tr").last                      # 16 dec: lege rij = nieuwe trip
    rij.locator('[data-k="naam"]').fill("Malakka")
    van, tot = rij.locator('[data-k="van"]'), rij.locator('[data-k="tot"]')                # 30 dec: van en tot in één keer
    van.click(); kal = page.locator(".kalender"); expect(kal).to_be_in_viewport(ratio=1)
    kal.locator(".kal-titel").click()
    while int(kal.locator(".kal-titel").inner_text()) != 2026:
        kal.locator(".kal-pijl").nth(1 if int(kal.locator(".kal-titel").inner_text()) < 2026 else 0).click()
    page.screenshot(path=f"{UIT}/4b-kalender-maanden.png")
    kal.get_by_role("button", name="december", exact=True).click()
    kal.locator('[data-dag="2026-12-12"]').click(); expect(van).to_have_value("2026-12-12"); expect(kal).to_be_visible()
    kal.locator('[data-dag="2026-12-10"]').hover(); page.screenshot(path=f"{UIT}/4b-kalender-reeks.png")
    kal.locator('[data-dag="2026-12-10"]').click()                                            # andersom aangeklikt: draait zelf om
    expect(kal).to_have_count(0); expect(van).to_have_value("2026-12-10"); expect(tot).to_have_value("2026-12-12")
    tot.click(); expect(page.locator('.kal-stap[aria-pressed="true"]')).to_contain_text("Tot en met")
    page.locator(".kalender").get_by_role("button", name="Hele maand").click()
    expect(van).to_have_value("2026-12-01"); expect(tot).to_have_value("2026-12-31")
    van.focus(); page.keyboard.press("F4"); page.keyboard.press("ArrowDown"); page.keyboard.press("ArrowRight"); page.keyboard.press("Enter")
    expect(van).to_have_value("2026-12-09"); page.keyboard.press("Enter"); expect(tot).to_have_value("2026-12-09")
    van.fill("2026-12-10"); tot.fill("2026-12-12")
    page.get_by_role("button", name="Opslaan").click()
    expect(page.locator(".trips-melding.goed")).to_have_text("Opgeslagen.", timeout=5000)
    expect(page.locator("table.trips")).to_contain_text("2026/2026-12 Malakka")
    naam = page.locator('tr[data-was="2026/2026-12 Malakka"] [data-k="naam"]'); naam.fill("Malakka stad"); page.get_by_role("button", name="Opslaan").click()
    expect(page.locator("table.trips")).to_contain_text("2026/2026-12 Malakka stad")                       # 2 jan: hernoemen onthoudt de oude map, zodat hij meeverhuist
    with page.expect_request(lambda r: r.url.endswith("/api/trips") and r.method == "POST") as q:
        page.locator('tr[data-was="2026/2026-12 Malakka stad"] [data-k="naam"]').fill("Malakka"); page.get_by_role("button", name="Opslaan").click()
    assert any(t.get("was") == "2026/2026-12 Malakka stad" and t["naam"] == "Malakka" for t in q.value.post_data_json)
    expect(page.locator('tr[data-was="2026/2026-12 Malakka"]')).to_have_count(1)
    expect(page.get_by_role("button", name="Starten", exact=True)).to_be_visible(timeout=10000)
    page.set_viewport_size({"width": 720, "height": 700})
    assert page.evaluate("document.querySelector('main').scrollWidth <= document.querySelector('main').clientWidth + 1"), "horizontale schuifbalk op half scherm"
    breed = page.locator("table.trips").evaluate("t => [t.scrollWidth, t.parentElement.clientWidth]")
    assert breed[0] <= breed[1] + 1, f"tripstabel breder dan het scherm: {breed}"
    expect(page.get_by_role("button", name="Weghalen").first).to_be_in_viewport()
    naam_b = page.locator('table.trips [data-k="naam"]').first.evaluate("e => e.offsetWidth")
    assert naam_b >= 140, f"naamkolom te smal op half scherm: {naam_b}px"
    page.screenshot(path=f"{UIT}/4b-trips-half.png")
    page.set_viewport_size({"width": 1280, "height": 800})
    # Telefoon eruit: Start zonder opties, stap wacht op telefoon
    telefoon(nep, "none")
    scherm(page, "start")
    expect(page.locator(".start-titel")).to_contain_text("Sluit je telefoon aan", timeout=15000)
    expect(page.locator(".telkaart")).to_contain_text("USB-kabel")
    expect(page.locator("[data-kaart]")).to_have_count(0)
    expect(page.locator(".laatst-bekeken")).to_be_visible(timeout=15000)
    expect(page.locator(".laatst-bekeken")).to_contain_text("Maleisië (Kuching)")
    expect(page.locator(".laatst-foto img")).to_have_count(5)
    page.screenshot(path=f"{UIT}/5-start-geen-telefoon.png")
    scherm(page, "importeren")
    expect(page.locator('[data-stap="ophalen"]')).to_contain_text("wacht op telefoon", timeout=10000)
    expect(page.locator('[data-stap="sorteren"]')).not_to_contain_text("wacht op telefoon")
    telefoon(nep, "unauthorized"); scherm(page, "start")
    expect(page.locator(".start-titel")).to_contain_text("Toestaan", timeout=15000)
    expect(page.locator(".telkaart")).to_contain_text("USB-foutopsporing")
    br.close(); srv.shutdown()
    return fouten


if __name__ == "__main__":
    with sync_playwright() as pw:
        try:
            f = route(pw, 18900)
            assert GEZIEN.get("meteen"), "Starten in één klik kwam in de route nergens voor"
            assert GEZIEN.get("toch"), "Toch doorgaan bij Ophalen kwam in de route nergens voor"
            assert GEZIEN.get("bevestig"), "het Toch doorgaan-vinkje kwam in de route nergens voor"
            print(f"route geslaagd; paginafouten: {f or 'geen'}")
            sys.exit(1 if f else 0)
        except Exception as e:
            import traceback; regel = [f.lineno for f in traceback.extract_tb(e.__traceback__) if f.filename.endswith("ui_test.py")][-1]
            print(f"MISLUKT (regel {regel}): {type(e).__name__}: {str(e)[:600]}")
            sys.exit(1)
