"""Klikt door de kijkstand (map, raster, groot beeld, zoom, video, extra's, grote map).
Gebruik: python tests/kijk_ui_test.py"""
import json, os, shutil, subprocess, sys, tempfile, threading, time
HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HIER)); sys.path.insert(0, HIER)
from playwright.sync_api import sync_playwright, expect
from PIL import Image
import numpy as np
import pillow_heif, imageio_ffmpeg
import demo, app as appmod
from kern import bewerken, kijken, render
from kern.config import laad_config

CHROME = "/usr/bin/google-chrome" if os.path.exists("/usr/bin/google-chrome") else None
TMP = tempfile.gettempdir()
SHOTS = os.path.join(HIER, "..", "screenshots")
os.makedirs(SHOTS, exist_ok=True)


def maak_grote_map(bib):
    """Maakt 2025/GroteMap met 310 JPEG-kopieën verdeeld over 6 dagen voor prestatietests."""
    doel = os.path.join(bib, "2025", "GroteMap")
    os.makedirs(doel, exist_ok=True)
    bron = os.path.join(doel, "IMG_20250610_100000.jpg")
    Image.new("RGB", (64, 48), (90, 120, 160)).save(bron, quality=75)
    for i in range(1, 310):
        dag = 10 + (i // 52)
        minuut = i % 52
        shutil.copyfile(bron, os.path.join(doel, f"IMG_202506{dag:02d}_10{minuut:02d}00.jpg"))


def maak_zoekmap(bib):
    """23 dec: foto's met een echte plek, om op te zoeken."""
    import testdata
    doel = os.path.join(bib, "2024", "Zoektest")
    os.makedirs(doel, exist_ok=True)
    for i, (naam, plek) in enumerate((("IMG_20241028_101500.jpg", (35.039, 135.729)), ("IMG_20241028_203000.jpg", (35.012, 135.768)),
                                      ("IMG-20241028-WA0007.jpg", None), ("IMG_20241103_120000.jpg", (35.659, 139.7005)),
                                      ("IMG_20241015_090000.jpg", (25.109, 121.845)))):
        p = os.path.join(doel, naam)
        testdata.plaatje(700 + i).save(p, quality=80)
        if plek:
            testdata.exif(p, f"-GPSLatitude={plek[0]}", "-GPSLatitudeRef=N", f"-GPSLongitude={plek[1]}", "-GPSLongitudeRef=E", "-Make=Google", "-Model=Pixel 9")


def server(poort):
    root = tempfile.mkdtemp()
    cfg = laad_config(demo.maak_demo(os.path.join(root, "d"), opnieuw=True))
    map26 = os.path.join(cfg["bibliotheek"], "2026")
    os.makedirs(map26, exist_ok=True)
    pillow_heif.register_heif_opener()
    Image.new("RGB", (800, 600), (200, 80, 40)).save(os.path.join(map26, "heic-test.heic"), format="HEIF")
    Image.new("RGB", (300, 200), (100, 110, 120)).save(os.path.join(map26, "bewerk-foto.jpg"), quality=95)
    snij = Image.new("RGB", (400, 200), (40, 80, 220))
    snij.paste(Image.new("RGB", (200, 200), (220, 50, 50)), (0, 0))
    snij.save(os.path.join(map26, "snij-foto.jpg"), quality=95)
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    subprocess.run([ffmpeg, "-v", "error", "-y", "-i", os.path.join(HIER, "sjabloon.mp4"), "-c:v", "libx265",
                    "-tag:v", "hvc1", "-an", os.path.join(map26, "hevc-test.mp4")], check=True)
    subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x336699:s=320x240:d=12",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", os.path.join(map26, "h264-test.mp4")], check=True)
    subprocess.run([ffmpeg, "-v", "error", "-y",
                    "-f", "lavfi", "-i", "color=c=0x2277aa:s=320x240:r=25:d=12",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=12",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-g", "100", "-keyint_min", "100", "-sc_threshold", "0",
                    "-c:a", "aac", "-shortest",
                    os.path.join(map26, "bewerk-video.mp4")], check=True)
    weg = os.path.join(cfg["bibliotheek"], "2022", "Weggooitest", "sub")
    os.makedirs(weg); Image.new("RGB", (64, 48)).save(os.path.join(weg, "w.jpg"))
    maak_grote_map(cfg["bibliotheek"])
    maak_zoekmap(cfg["bibliotheek"])
    a, srv = appmod.start(cfg, poort=poort, browser=False, kijken=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_address[1]}", srv, cfg


def test_mappen_en_raster(page):
    assert "LTC Foto's" in page.title()
    expect(page.locator(".kmap").first).to_be_visible(timeout=15000)
    jaren = [t.strip() for t in page.locator(".kjaar").all_inner_texts()]
    assert jaren == sorted(jaren, reverse=True), jaren
    mappen_voor = page.locator(".kmap").count()
    page.locator(".kjaarknop").first.click()
    assert page.locator(".kmap").count() < mappen_voor, "jaar klapte niet in"
    page.locator(".kjaarknop").first.click()
    assert page.locator(".kmap").count() == mappen_voor, "jaar klapte niet weer uit"
    kandidaat = page.locator('.kmap[title="2026"]')
    expect(kandidaat).to_have_count(1)
    kandidaat.click()
    expect(page.locator(".kfoto").first).to_be_visible(timeout=20000)
    # 23 dec: het afspeelteken zit in de miniatuur zelf (stond er eerst dubbel op): midden van het plaatje is wit
    assert page.locator(".kfoto.video").count() >= 1, "video's niet herkenbaar"
    midden = page.locator(".kfoto.video img").first.evaluate("""async (i) => { await i.decode(); const c = document.createElement("canvas");
        c.width = i.naturalWidth; c.height = i.naturalHeight; const x = c.getContext("2d"); x.drawImage(i, 0, 0);
        return [...x.getImageData(c.width >> 1, c.height >> 1, 1, 1).data].slice(0, 3); }""")
    assert min(midden) > 180, f"geen afspeelteken in de miniatuur: {midden}"
    page.locator("#maat-s").click()
    w_s = page.locator(".kfoto").first.bounding_box()["width"]
    page.locator("#maat-l").click()
    w_l = page.locator(".kfoto").first.bounding_box()["width"]
    assert w_l > w_s + 30, (w_s, w_l)
    page.locator("#maat-m").click()
    page.locator(".kfoto").first.focus()
    pad_tweede = page.locator(".kfoto").nth(1).get_attribute("data-pad")
    page.keyboard.press("ArrowRight")
    assert page.evaluate("() => document.activeElement.dataset.pad") == pad_tweede
    page.keyboard.press("Enter")
    expect(page.locator("#groot")).to_be_visible()
    page.locator("#terug").click()
    expect(page.locator("#groot")).to_be_hidden()
    page.reload()
    expect(page.locator(".kfoto").first).to_be_visible(timeout=15000)
    page.locator("#editorknop").click()
    expect(page.locator('.kmap.aan[title="2026"]')).to_have_count(1)
    page.screenshot(path=os.path.join(SHOTS, "kijk-raster.png"))
    page.screenshot(path=os.path.join(TMP, "kijk_raster.png"))


def test_standen(page):
    """26 dec: elke start is Bekijken (rustig). Editor zet weggooien, bewerken, filmstrip en icoontjes aan."""
    expect(page.locator(".kfoto").first).to_be_visible(timeout=20000)
    page.locator('.kmap[title="2024/Zoektest"]').click()
    expect(page.locator("#raster .kfoto")).to_have_count(5, timeout=20000)
    beheer = ["#weg", "#bewerkknop", "#draaiknop", "#verkenner", "#panelenknop", "#helpknop", "#strip"]
    expect(page.locator("#editorknop")).to_have_text("Editor")
    expect(page.locator("#mapweg")).to_be_hidden()
    assert page.locator(".kmeta").count() == 0
    kn = page.locator("#raster .kfoto")
    kn.first.focus(); page.keyboard.press("Delete")
    expect(page.locator("#toast")).to_have_text("Zet eerst Editor aan")
    kn.first.click()
    expect(page.locator("#groot")).to_be_visible()
    for k in beheer:
        expect(page.locator(k)).to_be_hidden()
    for k in ("#infoknop", "#diaknop", "#volscherm", "#editorgroot"):
        expect(page.locator(k)).to_be_visible()
    page.screenshot(path=os.path.join(TMP, "stand_kijk_groot.png"))
    page.keyboard.press("Delete"); page.wait_for_timeout(400)
    expect(page.locator("#teller")).to_have_text("1 van 5")
    # 27 dec: wat er altijd staat blijft op zijn plek, ook als Editor er knoppen bij zet
    vast = lambda: [round(page.locator(k).bounding_box()["x"]) for k in ("#infoknop", "#diaknop", "#volscherm", "#editorgroot")]
    plek = vast()
    page.locator("#editorgroot").click()
    for k in beheer:
        expect(page.locator(k)).to_be_visible()
    page.wait_for_timeout(300)
    assert vast() == plek, "knoppen verschuiven bij Editor"
    pan = lambda: round(page.locator("#panelenknop").bounding_box()["x"])
    x = pan(); page.locator("#panelenknop").click(); page.wait_for_timeout(300)
    assert pan() == x, "Panelen tonen staat ergens anders dan Panelen verbergen"
    page.locator("#panelenknop").click()
    # na een klik met de muis en een pijltoets: geen ring op de knop, en de spatiebalk drukt hem niet nog eens in
    page.locator("#strip button").nth(1).click(); page.keyboard.press("ArrowLeft")
    expect(page.locator("#teller")).to_have_text("1 van 5")
    assert page.locator(":focus-visible").count() == 0, "er blijft een ring hangen"
    page.locator("#infoknop").click(); page.keyboard.press(" ")
    expect(page.locator("#info")).to_be_visible()
    page.locator("#infoknop").click()
    page.wait_for_timeout(300)
    assert len({b["width"] for b in (page.locator("#strip button").nth(i).bounding_box() for i in range(5))}) == 1, "gekozen foto onderin is breder"
    expect(page.locator("#editorgroot")).to_have_text("Klaar")
    page.screenshot(path=os.path.join(TMP, "stand_editor_groot.png"))
    page.locator("#bewerkknop").click()
    expect(page.locator("#bewerkpaneel")).to_be_visible(timeout=15000)
    expect(page.locator("#editorgroot")).to_be_hidden()      # 30 dec: tijdens bewerken alleen Ongedaan, Opnieuw, Annuleren en Opslaan
    page.locator("#b-klaar").click()
    expect(page.locator("#bewerkpaneel")).to_be_hidden(); page.locator("#editorgroot").click()
    expect(page.locator("#bewerkpaneel")).to_be_hidden()
    expect(page.locator("#weg")).to_be_hidden()
    page.keyboard.press("Escape")
    expect(page.locator("#groot")).to_be_hidden()
    page.screenshot(path=os.path.join(TMP, "stand_kijk_raster.png"))
    page.locator("#editorknop").click()
    expect(page.locator("#mapweg")).to_be_visible()
    # vier foto's met plaats; de WhatsApp-foto heeft geen plaats
    expect(page.locator('.kmeta.mp')).to_have_count(4, timeout=10000)
    wa = page.locator('.kfoto[data-pad$="IMG-20241028-WA0007.jpg"]')
    assert wa.locator('use[href$="#i-locatie"]').count() == 0
    page.screenshot(path=os.path.join(TMP, "stand_editor_raster.png"))
    page.reload()                                            # opnieuw openen: weer Bekijken
    expect(page.locator(".kfoto").first).to_be_visible(timeout=15000)
    expect(page.locator("#editorknop")).to_have_text("Editor")
    page.locator("#editorknop").click()


def test_zoeken(page, cfg):
    """Zoeken: snelkeuzes, begrepen termen met kruisjes, ruimer zoeken, bekijken, weggooien + Ctrl+Z, en terug naar de map."""
    map_voor = page.locator(".kmap.aan").get_attribute("title")
    for _ in range(120):                                  # inlezen op de achtergrond afwachten
        b = page.evaluate("async () => (await fetch('/api/zoek/begin')).json()")
        if not b["bezig"] and any("Pixel" in t[0] for t in b["toestellen"]):
            break
        page.wait_for_timeout(500)
    assert any("Pixel" in t[0] for t in b["toestellen"]), b
    page.keyboard.press("/")
    expect(page.locator("#zoekpaneel")).to_be_visible()
    expect(page.locator("#zoekpaneel")).to_contain_text("Japan")
    page.wait_for_timeout(300)
    page.screenshot(path=os.path.join(SHOTS, "kijk-zoekpaneel.png"))
    page.locator("#zoekpaneel .kchip", has_text="Kyoto").click()
    expect(page.locator("#raster .kfoto")).to_have_count(2)
    expect(page.locator("#zoekpaneel")).to_be_hidden()
    expect(page.locator("#zoektermen .kchip")).to_have_text(["Kyoto"])
    assert page.locator(".kmap.aan").count() == 0
    # foto zonder locatie van dezelfde dag: pas erbij als je dat vraagt
    page.locator("#zoekruim .klink").click()
    expect(page.locator("#raster .kfoto")).to_have_count(3)
    expect(page.locator("#raster .kfoto.vermoed")).to_have_count(1)
    page.screenshot(path=os.path.join(SHOTS, "kijk-zoeken.png"))
    # typen: laatste woord wordt afgemaakt; kruisje haalt precies dat stuk weg
    page.locator("#zoek").fill("japan zonder video novem")
    expect(page.locator("#zoektermen .kchip")).to_have_text(["Japan", "Niet: video's", "november"])
    expect(page.locator("#raster .kfoto")).to_have_count(1)
    page.locator("#zoektermen .kchip", has_text="november").click()
    expect(page.locator("#raster .kfoto")).to_have_count(3)
    assert page.locator("#zoek").input_value() == "japan zonder video"
    # onbekend woord en tikfout
    page.locator("#zoek").fill("kyto strand ")
    expect(page.locator("#zoektermen .kchip.onbekend")).to_have_count(2)
    expect(page.locator("#raster .kleegstaat")).to_be_visible()
    page.locator(".klink", has_text="Kyoto").click()
    expect(page.locator("#raster .kfoto")).to_have_count(2)
    # bekijken: eigen map en plaats in het infopaneel, bladeren binnen het resultaat
    page.locator("#zoek").fill("japan")
    expect(page.locator("#raster .kfoto")).to_have_count(3)
    page.locator("#raster .kfoto").first.click()
    expect(page.locator("#teller")).to_have_text("1 van 3")
    expect(page.locator("#mappad")).to_have_text("Zoektest")
    page.keyboard.press("i")
    expect(page.locator("#info")).to_contain_text("Shibuya")
    expect(page.locator("#info")).to_contain_text("Pixel")
    page.keyboard.press("i")
    # weggooien en Ctrl+Z vanuit een zoekresultaat
    n_map = page.locator('.kmap[title="2024/Zoektest"] .n')
    voor = int(n_map.inner_text())
    page.keyboard.press("Delete")
    expect(page.locator("#teller")).to_have_text("1 van 2")
    expect(n_map).to_have_text(str(voor - 1))
    page.wait_for_timeout(300)
    page.keyboard.press("Control+z")
    expect(page.locator("#teller")).to_have_text("1 van 3", timeout=10000)
    expect(n_map).to_have_text(str(voor))
    page.locator("#terug").click()
    expect(page.locator("#groot")).to_be_hidden()
    # volgorde omdraaien
    eerste = page.locator("#raster .kfoto").first.get_attribute("data-pad")
    page.locator("#zoekvolgorde").click()
    expect(page.locator("#raster .kfoto").last).to_have_attribute("data-pad", eerste)
    page.locator("#zoekvolgorde").click()
    # Esc: terug naar de map van voor het zoeken; laatst gezocht wordt onthouden
    page.keyboard.press("Control+f")
    page.keyboard.press("Escape")
    expect(page.locator(f'.kmap.aan[title="{map_voor}"]')).to_have_count(1)
    expect(page.locator("#raster .kfoto").first).to_be_visible()
    assert page.locator("#zoek").input_value() == ""
    page.locator("#zoek").blur()
    page.locator("#zoek").focus()
    expect(page.locator("#zoekpaneel section").first).to_contain_text("japan")
    page.locator("#zoek").blur()
    # zoeken en dan een map kiezen: zoekveld leeg, map open
    page.locator("#zoek").fill("japan")
    expect(page.locator("#raster .kfoto")).to_have_count(3)
    page.locator(f'.kmap[title="{map_voor}"]').click()
    expect(page.locator(f'.kmap.aan[title="{map_voor}"]')).to_have_count(1)
    assert page.locator("#zoek").input_value() == "" and page.locator("#zoektermen").count() == 0
    # smal venster: zoekbalk past
    page.set_viewport_size({"width": 560, "height": 700})
    page.locator("#zoek").fill("japan video taiwan oktober ")
    page.wait_for_timeout(500)
    assert page.evaluate("() => document.documentElement.scrollWidth <= innerWidth"), "zoeken past niet op 560 px"
    page.screenshot(path=os.path.join(TMP, "kijk_zoek_smal.png"))
    page.set_viewport_size({"width": 1280, "height": 820})
    page.locator("#zoekwis").click()
    page.locator("#zoek").blur()
    expect(page.locator(f'.kmap.aan[title="{map_voor}"]')).to_have_count(1)


def test_zoeken_beeld(page, cfg):
    """Zoeken op wat er op de foto staat en op tekst: kopjes, reden, volgorde, pauze (met nagebootst model)."""
    import numpy as np
    from kern import beeld, beeld_werker, zoeken as zk
    sl = {r.naam: r.sleutel for r in zk.rijen(cfg, [])["rijen"]}
    c = beeld_werker.maak_db(beeld._db(cfg))
    with c:
        for n, x in (("IMG_20241028_101500.jpg", .14), ("IMG_20241103_120000.jpg", .12), ("IMG_20241015_090000.jpg", .08)):
            v = np.zeros(768, "f2"); v[0] = x
            c.execute("INSERT INTO beeld VALUES(?,?,?)", (sl[n], None, v.tobytes()))
        c.execute("INSERT INTO tekst VALUES(?,?)", (sl["IMG_20241028_203000.jpg"], "Kassa 3\nTotaal 2580 yen"))
    c.close(); beeld._M.clear()
    oud = beeld.geinstalleerd, beeld.woordvector, beeld.voorladen, beeld._IN["stand"]
    een = np.zeros(768, "f4"); een[0] = 1
    beeld.geinstalleerd, beeld.voorladen = (lambda cfg: True), (lambda cfg: None)
    beeld.woordvector = lambda cfg, q: een if q == "strand" else een * 0
    beeld._IN["stand"] = {"fase": "beeld", "klaar": 1200, "totaal": 8952, "accu": False}
    try:
        page.locator("#zoek").fill("strand")
        expect(page.locator(".kdag")).to_have_text(["Past goed · 2", "Misschien · 1"])
        expect(page.locator("#zoektermen .kchip")).to_have_text(["strand"])
        expect(page.locator("#zoekvolgorde")).to_have_text("Beste eerst")
        expect(page.locator("#zoekbeeld")).to_contain_text("1.200 van 8.952")
        page.locator("#zoekbeeld .klink").click()
        expect(page.locator("#zoekbeeld")).to_contain_text("gepauzeerd")
        page.locator("#zoekbeeld .klink").click()
        expect(page.locator("#zoekbeeld .klink")).to_have_text("Pauze")
        page.wait_for_timeout(300)
        page.screenshot(path=os.path.join(SHOTS, "kijk-zoeken-beeld.png"))
        page.locator("#zoekvolgorde").click()
        expect(page.locator("#zoekvolgorde")).to_have_text("Nieuwste eerst")
        expect(page.locator(".kdag")).to_have_count(3)
        page.locator("#zoek").fill("2580")
        expect(page.locator(".kwaarom")).to_have_text("Totaal 2580 yen")
        expect(page.locator(".kdag").first).to_contain_text("oktober")
        page.locator("#raster .kfoto").first.click()
        page.keyboard.press("i")
        expect(page.locator("#info")).to_contain_text("Kassa 3 · Totaal 2580 yen")
        page.keyboard.press("i")
        page.locator("#terug").click()
        page.locator("#zoek").fill("2 strand")
        expect(page.locator(".kzoekregel", has_text="Tellen lukt niet")).to_have_count(1)
        page.locator("#zoekwis").click()
        page.locator("#zoek").blur()
    finally:
        beeld.geinstalleerd, beeld.woordvector, beeld.voorladen, beeld._IN["stand"] = oud


def test_groot_zoom_en_extras(page):
    heic = page.locator('.kfoto[data-pad$="heic-test.heic"]')
    expect(heic).to_have_count(1)
    heic.click()
    expect(page.locator("#groot")).to_be_visible()
    img = page.locator("#podium img.kbeeld")
    expect(img).to_be_visible()
    page.wait_for_function("() => { const i = document.querySelector('#podium img.kbeeld'); return i && i.complete && i.naturalWidth > 0; }", timeout=20000)
    assert img.evaluate("i => i.naturalWidth") > 0, "HEIC toont geen beeld"
    t1 = page.locator("#teller").inner_text()
    assert " van " in t1, t1
    page.screenshot(path=os.path.join(TMP, "kijk_groot.png"))
    # resize -> beeld blijft passend
    page.set_viewport_size({"width": 700, "height": 520})
    page.wait_for_timeout(150)
    pb, ib = page.locator("#podium").bounding_box(), img.bounding_box()
    assert ib["width"] <= pb["width"] + 1 and ib["height"] <= pb["height"] + 1, (ib, pb)
    assert ib["width"] >= pb["width"] * 0.92 or ib["height"] >= pb["height"] * 0.92, (ib, pb)
    page.set_viewport_size({"width": 1280, "height": 820})
    page.wait_for_timeout(150)
    # dubbelklik -> 2,5x + badge, pijltjes-pan, 0 -> terug
    ib_z = img.bounding_box()
    page.mouse.dblclick(ib_z["x"] + ib_z["width"] / 2, ib_z["y"] + ib_z["height"] / 2)
    page.wait_for_function("() => document.querySelector('#podium img.kbeeld').style.transform.includes('scale(2.5')", timeout=5000)
    expect(page.locator("#zoombadge")).to_be_visible()
    expect(page.locator("#zoombadge")).to_contain_text("250%")
    tr_voor = img.evaluate("i => i.style.transform")
    page.keyboard.press("ArrowRight")
    assert page.locator("#teller").inner_text() == t1, "ingezoomd pijltje hoort te verschuiven, niet te bladeren"
    assert img.evaluate("i => i.style.transform") != tr_voor, "pijltje verschoof ingezoomd beeld niet"
    page.keyboard.press("0")
    page.wait_for_function("() => document.querySelector('#podium img.kbeeld').style.transform.includes('scale(1)')", timeout=5000)
    # scrollwielzoom en bladeren
    page.mouse.move(640, 400); page.mouse.wheel(0, -300)
    assert img.evaluate("i => i.style.transform").count("scale(1)") == 0, "zoom werkte niet"
    page.keyboard.press("0")
    page.wait_for_function("() => document.querySelector('#podium img.kbeeld').style.transform.includes('scale(1)')", timeout=5000)
    page.keyboard.press("ArrowRight" if not t1.startswith(f"{page.locator('.kfoto').count()} ") else "ArrowLeft")
    page.wait_for_function("t => document.querySelector('#teller').innerText !== t", arg=t1, timeout=10000)
    assert page.locator("#strip button.aan").count() == 1
    # I, R, H, ?, S
    page.locator("#terug").click()
    heic.click()
    page.wait_for_function("() => { const i = document.querySelector('#podium img.kbeeld'); return i && i.complete && i.naturalWidth > 0; }", timeout=10000)
    page.keyboard.press("i")
    expect(page.locator("#info")).to_be_visible()
    expect(page.locator("#info")).to_contain_text("heic-test.heic")
    expect(page.locator("#info")).to_contain_text("×")
    page.keyboard.press("i")
    expect(page.locator("#info")).to_be_hidden()
    # Tab verbergt panelen en onthoudt dit bij volgende foto
    page.keyboard.press("Tab")
    expect(page.locator("#panelenknop")).to_contain_text("Panelen tonen")
    page.wait_for_function("() => document.querySelector('#groot').classList.contains('panelen-weg')", timeout=5000)
    page.keyboard.press("ArrowRight")
    expect(page.locator("#panelenknop")).to_contain_text("Panelen tonen")
    page.keyboard.press("ArrowLeft")
    page.keyboard.press("Tab")
    expect(page.locator("#panelenknop")).to_contain_text("Panelen verbergen")
    page.screenshot(path=os.path.join(SHOTS, "kijk-foto.png"))
    page.keyboard.press("r")
    assert "rotate(90deg)" in page.locator("#podium img.kbeeld").evaluate("i => i.style.transform")
    page.keyboard.press("h")
    expect(page.locator("#strip")).to_be_hidden()
    page.keyboard.press("h")
    expect(page.locator("#strip")).to_be_visible()
    page.keyboard.press("?")
    expect(page.locator("#helpdialoog")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#helpdialoog")).to_be_hidden()
    expect(page.locator("#groot")).to_be_visible()
    t_dia = page.locator("#teller").inner_text()
    page.keyboard.press("s")
    page.wait_for_function("t => document.querySelector('#teller').innerText !== t", arg=t_dia, timeout=6000)
    page.keyboard.press("Escape")
    rot_na = page.evaluate("() => { const i = document.querySelector('#podium img.kbeeld'); return i ? i.style.transform : ''; }")
    assert "rotate(" not in rot_na, rot_na
    # volledig scherm: 2 s stilstand -> balken weg, muisbeweging -> terug, Esc -> verlaten
    page.mouse.move(640, 400)
    page.keyboard.press("f")
    page.wait_for_function("() => document.querySelector('#groot').classList.contains('vol')", timeout=5000)
    page.wait_for_timeout(2300)
    page.wait_for_function("() => document.querySelector('#groot').classList.contains('stil')", timeout=5000)
    page.mouse.move(660, 410)
    page.wait_for_function("() => !document.querySelector('#groot').classList.contains('stil')", timeout=5000)
    page.keyboard.press("Escape")
    page.wait_for_function("() => !document.querySelector('#groot').classList.contains('vol')", timeout=5000)
    expect(page.locator("#groot")).to_be_visible()
    page.locator("#terug").click()
    expect(page.locator("#groot")).to_be_hidden()


def midden_pixel(page):
    return page.evaluate("""() => {
        const c = document.getElementById('b-doek');
        if (!c || !c.width || !c.height) return null;
        const t = document.createElement('canvas');
        t.width = c.width; t.height = c.height;
        const ctx = t.getContext('2d');
        ctx.drawImage(c, 0, 0);
        const d = ctx.getImageData(Math.floor(c.width / 2), Math.floor(c.height / 2), 1, 1).data;
        return [d[0], d[1], d[2]];
    }""")


def zet_schuif(page, selector, waarde):
    page.locator(selector).evaluate("""(el, v) => {
        el.value = String(v);
        el.dispatchEvent(new Event('input', { bubbles: true }));
        el.dispatchEvent(new Event('change', { bubbles: true }));
    }""", waarde)


def test_bewerk_foto(page, cfg):
    page.locator('.kmap[title="2026"]').click()
    foto = page.locator('.kfoto[data-pad$="bewerk-foto.jpg"]')
    expect(foto).to_have_count(1, timeout=15000)
    pad_foto = foto.get_attribute("data-pad")
    with Image.open(pad_foto) as im:
        orig_schijf = tuple(int(round(v)) for v in np.asarray(im.convert("RGB")).mean(axis=(0, 1)))
    foto.click()
    expect(page.locator("#groot")).to_be_visible()
    page.keyboard.press("e")
    expect(page.locator("#bewerkpaneel")).to_be_visible(timeout=10000)
    page.wait_for_function("() => { const c = document.getElementById('b-doek'); return c && c.width > 0 && c.height > 0; }", timeout=15000)

    # Pixelcontrole: belichting +1 komt overeen met kern.render.pas_toe (±3)
    orig = midden_pixel(page)
    assert orig is not None, "doek is leeg"
    verwacht = render.pas_toe(np.array([[orig]], np.uint8), {**render.NEUTRAAL_FOTO, "belichting": 1.0})[0, 0].tolist()
    zet_schuif(page, "#b-belichting", 1.0)
    page.wait_for_timeout(120)
    na = midden_pixel(page)
    assert all(abs(na[i] - verwacht[i]) <= 3 for i in range(3)), (orig, na, verwacht)

    # '\' ingedrukt toont origineel
    page.keyboard.down("\\")
    page.wait_for_timeout(80)
    tijdens_bs = midden_pixel(page)
    page.keyboard.up("\\")
    page.wait_for_timeout(80)
    na_bs = midden_pixel(page)
    assert all(abs(tijdens_bs[i] - orig[i]) <= 3 for i in range(3)), (tijdens_bs, orig)
    assert all(abs(na_bs[i] - verwacht[i]) <= 3 for i in range(3)), (na_bs, verwacht)

    # Terugzetten naar 0 en opnieuw openen: → zonder wijziging geeft 0 POSTs
    page.keyboard.press("Control+z")
    page.wait_for_timeout(80)
    page.keyboard.press("Escape")
    expect(page.locator("#bewerkpaneel")).to_be_hidden()
    posts = []
    volg_post = lambda req: req.method == "POST" and "/api/kijk/bewerk/opslaan" in req.url and posts.append(req.url)
    page.on("request", volg_post)
    page.keyboard.press("e")
    expect(page.locator("#bewerkpaneel")).to_be_visible(timeout=10000)
    page.wait_for_function("() => { const c = document.getElementById('b-doek'); return c && c.width > 0; }", timeout=15000)
    t_begin = page.locator("#teller").inner_text()
    page.keyboard.press("ArrowRight")
    page.wait_for_function("t => document.querySelector('#teller').innerText !== t", arg=t_begin, timeout=5000)
    page.wait_for_timeout(150)
    assert len(posts) == 0, f"verwachtte 0 POSTs zonder wijziging, kreeg {posts}"
    page.remove_listener("request", volg_post)

    # → met wijziging en 2 s vertraagde opslag wisselt < 0.3 s
    page.keyboard.press("ArrowLeft")
    page.wait_for_function("t => document.querySelector('#teller').innerText === t", arg=t_begin, timeout=5000)
    page.wait_for_function("() => { const c = document.getElementById('b-doek'); return c && c.width > 0; }", timeout=15000)
    echte_render = render.render_foto
    def trage_render(*a, **kw):
        time.sleep(2.0)
        return echte_render(*a, **kw)
    render.render_foto = trage_render
    try:
        zet_schuif(page, "#b-belichting", 1.0)
        t0 = time.perf_counter()
        page.keyboard.press("ArrowRight")
        page.wait_for_function("t => document.querySelector('#teller').innerText !== t", arg=t_begin, timeout=5000)
        wissel_duur = time.perf_counter() - t0
        assert wissel_duur < 0.3, f"bladeren duurde {wissel_duur:.3f} s"
        assert bewerken.wacht_klaar(30), "opslaan werd niet klaar"
        page.wait_for_timeout(900)
    finally:
        render.render_foto = echte_render

    expect(page.locator("#b-stand")).to_be_hidden(timeout=10000)
    with Image.open(pad_foto) as im:
        na_schijf = tuple(int(round(v)) for v in np.asarray(im.convert("RGB")).mean(axis=(0, 1)))
    assert na_schijf[0] > orig_schijf[0] + 60, (orig_schijf, na_schijf)
    orig_kopie = os.path.join(cfg["quarantaine"], "Bewerkt-origineel", "2026", "bewerk-foto.jpg")
    assert os.path.isfile(orig_kopie), "origineel ontbreekt in Bewerkt-origineel"

    # Sluit paneel en druk Ctrl+Z buiten het paneel -> terug naar origineel
    page.keyboard.press("e")
    expect(page.locator("#bewerkpaneel")).to_be_hidden()
    page.keyboard.press("Control+z")
    page.wait_for_timeout(1200)
    with Image.open(pad_foto) as im:
        herstel_schijf = tuple(int(round(v)) for v in np.asarray(im.convert("RGB")).mean(axis=(0, 1)))
    assert all(abs(herstel_schijf[i] - orig_schijf[i]) <= 3 for i in range(3)), (orig_schijf, herstel_schijf)

    # HEIC krijgt nieuw .jpg-pad in items en raster
    page.locator("#terug").click()
    heic = page.locator('.kfoto[data-pad$="heic-test.heic"]')
    expect(heic).to_have_count(1, timeout=10000)
    heic.click()
    page.keyboard.press("e")
    expect(page.locator("#bewerkpaneel")).to_be_visible(timeout=10000)
    page.wait_for_function("() => { const c = document.getElementById('b-doek'); return c && c.width > 0; }", timeout=15000)
    zet_schuif(page, "#b-belichting", 0.5)
    page.keyboard.press("e")
    expect(page.locator("#bewerkpaneel")).to_be_hidden()
    assert bewerken.wacht_klaar(30), "HEIC opslaan werd niet klaar"
    page.wait_for_function("() => !!document.querySelector('.kfoto[data-pad$=\"heic-test.jpg\"]')", timeout=10000)
    assert os.path.isfile(os.path.join(cfg["bibliotheek"], "2026", "heic-test.jpg"))

    # Smal venster 560x480
    page.set_viewport_size({"width": 560, "height": 480})
    page.keyboard.press("e")
    expect(page.locator("#bewerkpaneel")).to_be_visible(timeout=10000)
    expect(page.locator("#b-belichting")).to_be_visible(timeout=15000)
    page.screenshot(path=os.path.join(SHOTS, "kijk-560.png"))
    page.screenshot(path=os.path.join(TMP, "kijk_bewerk_smal.png"))
    page.keyboard.press("Escape")
    page.locator("#terug").click()
    expect(page.locator("#groot")).to_be_hidden()
    page.set_viewport_size({"width": 1280, "height": 820})


def sleep_greep(page, greep, doel_x, doel_y):
    gb = page.locator(f'[data-greep="{greep}"]').bounding_box()
    page.mouse.move(gb["x"] + gb["width"] / 2, gb["y"] + gb["height"] / 2)
    page.mouse.down()
    page.mouse.move(doel_x, doel_y, steps=8)
    page.mouse.up()


def test_bewerk_auto_en_schuiven(page, cfg):
    page.locator('.kmap[title="2026"]').click()
    foto = page.locator('.kfoto[data-pad$="bewerk-foto.jpg"]')
    expect(foto).to_have_count(1, timeout=15000)
    foto.click()
    page.keyboard.press("e")
    expect(page.locator("#bewerkpaneel")).to_be_visible(timeout=10000)
    page.wait_for_function("() => { const c = document.getElementById('b-doek'); return c && c.width > 0; }", timeout=15000)

    # Volgorde in het paneel: Auto (met Sterkte), Belichting, Contrast, Schaduwen, Lichte delen, Verzadiging, Warmte, Rechtzetten
    volgorde = page.locator("#bewerkpaneel #b-auto, #bewerkpaneel input[type='range']").evaluate_all(
        "els => els.map(e => e.id)"
    )
    assert volgorde == [
        "b-auto", "b-sterkte", "b-belichting", "b-contrast",
        "b-schaduwen", "b-lichte-delen", "b-verzadiging", "b-warmte",
    ], volgorde                                                     # 30 dec: Rechtzetten staat bij Bijsnijden
    expect(page.locator("#b-sterkte-vak")).to_be_hidden()

    # Zet verzadiging, draai en hoek: Auto moet deze altijd laten staan
    zet_schuif(page, "#b-verzadiging", 0.30)
    page.keyboard.press("c"); expect(page.locator("#b-auto")).to_have_count(0)
    zet_schuif(page, "#b-hoek", 3.5); page.keyboard.press("Enter")
    page.keyboard.press("r")
    voor_auto = page.evaluate("() => Bewerk.recept")

    # Auto aan -> knop aan, Sterkte zichtbaar op 100
    page.locator("#b-auto").click()
    expect(page.locator("#b-auto")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#b-sterkte-vak")).to_be_visible()
    expect(page.locator("#b-sterkte")).to_have_value("100")
    auto_100 = page.evaluate("() => Bewerk.recept")
    assert auto_100["verzadiging"] == voor_auto["verzadiging"]
    assert auto_100["draai"] == voor_auto["draai"]
    assert auto_100["hoek"] == voor_auto["hoek"]

    # Auto uit klikken -> waarden van vóór de klik komen terug, Sterkte verdwijnt
    page.locator("#b-auto").click()
    expect(page.locator("#b-auto")).to_have_attribute("aria-pressed", "false")
    expect(page.locator("#b-sterkte-vak")).to_be_hidden()
    auto_uit = page.evaluate("() => Bewerk.recept")
    for k in ("belichting", "contrast", "schaduwen", "lichte_delen", "warmte", "verzadiging", "draai", "hoek"):
        assert auto_uit[k] == voor_auto[k], (k, auto_uit, voor_auto)
    page.locator("#b-auto").click()
    expect(page.locator("#b-auto")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#b-sterkte-vak")).to_be_visible()
    expect(page.locator("#b-sterkte")).to_have_value("100")

    # Sterkte 0 geeft exact de waarden van vóór de klik terug
    zet_schuif(page, "#b-sterkte", 0)
    auto_0 = page.evaluate("() => Bewerk.recept")
    for k in ("belichting", "contrast", "schaduwen", "lichte_delen", "warmte"):
        assert auto_0[k] == voor_auto[k], (k, auto_0, voor_auto)
    zet_schuif(page, "#b-sterkte", 50)
    auto_50 = page.evaluate("() => Bewerk.recept")
    for k in ("belichting", "contrast", "schaduwen", "lichte_delen", "warmte"):
        verwacht = round((voor_auto[k] + auto_100[k]) / 2, 2)
        assert abs(auto_50[k] - verwacht) <= 0.01, (k, auto_50[k], verwacht)

    # Andere schuif verzetten -> Auto uit, Sterkte weg, waarden blijven staan
    zet_schuif(page, "#b-schaduwen", 0.20)
    expect(page.locator("#b-auto")).to_have_attribute("aria-pressed", "false")
    expect(page.locator("#b-sterkte-vak")).to_be_hidden()
    na_hand = page.evaluate("() => Bewerk.recept")
    assert na_hand["schaduwen"] == 0.20
    assert na_hand["belichting"] == auto_50["belichting"]

    # Ctrl+Z zet schuifstap terug én zet Auto-knop weer aan
    page.keyboard.press("Control+z")
    expect(page.locator("#b-auto")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#b-sterkte-vak")).to_be_visible()
    expect(page.locator("#b-sterkte")).to_have_value("50")

    # Ctrl+Z (sterkte 50->0->100), Ctrl+Z (auto aan) -> exact weer vóór Auto
    page.keyboard.press("Control+z")
    expect(page.locator("#b-sterkte")).to_have_value("0")
    page.keyboard.press("Control+z")
    expect(page.locator("#b-sterkte")).to_have_value("100")
    page.keyboard.press("Control+z")
    expect(page.locator("#b-auto")).to_have_attribute("aria-pressed", "false")
    expect(page.locator("#b-sterkte-vak")).to_be_hidden()

    # Ctrl+Y zet Auto weer aan; opslaan + heropenen: Auto uit, waarden behouden
    page.keyboard.press("Control+y")
    expect(page.locator("#b-auto")).to_have_attribute("aria-pressed", "true")
    opgeslagen = page.evaluate("() => Bewerk.recept")
    page.keyboard.press("e")
    expect(page.locator("#bewerkpaneel")).to_be_hidden()
    assert bewerken.wacht_klaar(30)
    page.wait_for_timeout(850)
    page.keyboard.press("e")
    expect(page.locator("#bewerkpaneel")).to_be_visible(timeout=10000)
    expect(page.locator("#b-auto")).to_have_attribute("aria-pressed", "false")
    expect(page.locator("#b-sterkte-vak")).to_be_hidden()
    heropend = page.evaluate("() => Bewerk.recept")
    for k in ("belichting", "contrast", "schaduwen", "lichte_delen", "verzadiging", "warmte", "draai", "hoek"):
        assert heropend[k] == opgeslagen[k], (k, heropend, opgeslagen)

    # Opruimen: terug naar origineel voor de volgende tests
    page.locator("#b-origineel").click()
    page.wait_for_timeout(250)
    page.keyboard.press("Escape")
    expect(page.locator("#bewerkpaneel")).to_be_hidden()
    page.locator("#terug").click()
    expect(page.locator("#groot")).to_be_hidden()


def test_bewerk_bijsnijden(page, cfg):
    page.locator('.kmap[title="2026"]').click()
    foto = page.locator('.kfoto[data-pad$="snij-foto.jpg"]')
    expect(foto).to_have_count(1, timeout=15000)
    pad = foto.get_attribute("data-pad")
    foto.click()
    page.keyboard.press("e")
    expect(page.locator("#bewerkpaneel")).to_be_visible(timeout=10000)
    page.wait_for_function("() => { const c = document.getElementById('b-doek'); return c && c.width > 0; }", timeout=15000)
    page.screenshot(path=os.path.join(SHOTS, "kijk-bewerken.png"))

    # Esc annuleert de uitsnede
    page.keyboard.press("c")
    expect(page.locator("#b-kader")).to_be_visible(timeout=5000)
    page.wait_for_timeout(120)
    kb = page.locator("#b-kader").bounding_box()
    pb = page.locator("#bewerkpaneel").bounding_box()
    assert kb["x"] + kb["width"] <= pb["x"] + 2, f"bewerkpaneel overlapt snijkader: {kb} vs {pb}"
    page.screenshot(path=os.path.join(SHOTS, "kijk-snijden.png"))
    db = page.locator("#b-doek").bounding_box()
    sleep_greep(page, "e", db["x"] + db["width"] / 2, db["y"] + db["height"] / 2)
    page.keyboard.press("Escape")
    expect(page.locator("#b-kader")).to_be_hidden()
    assert page.evaluate("() => Bewerk.recept.uitsnede") is None, "Esc had uitsnede moeten annuleren"

    # 30 dec: Annuleren laat alles zoals het was; de foto ligt nergens onder een paneel
    page.keyboard.press("c"); db = page.locator("#b-doek").bounding_box()
    sleep_greep(page, "e", db["x"] + db["width"] / 2, db["y"] + db["height"] / 2)
    expect(page.locator("#b-klaar")).to_have_text("Opslaan")
    page.locator("#b-tab-licht").click()                                              # ander tabblad: de uitsnede blijft staan
    assert page.evaluate("() => Bewerk.recept.uitsnede") is not None
    expect(page.locator("#b-klaar")).to_have_text("Opslaan")
    page.locator("#b-ongedaan").click(); expect(page.locator("#b-klaar")).to_have_text("Sluiten")
    page.locator("#b-opnieuw").click(); expect(page.locator("#b-klaar")).to_have_text("Opslaan")
    d, bp, bb = (page.locator(x).bounding_box() for x in ("#b-doek", "#bewerkpaneel", ".kpil-rechts"))
    assert d["x"] + d["width"] <= bp["x"] and d["y"] >= bb["y"] + bb["height"], (d, bp, bb)
    page.locator("#b-annuleer").click()
    expect(page.locator("#bewerkpaneel")).to_be_hidden(); page.wait_for_timeout(300)
    with Image.open(pad) as im:
        assert im.size == (400, 200) and bewerken.stand()["wacht"] == 0
    page.keyboard.press("e")
    page.wait_for_function("() => { const c = document.getElementById('b-doek'); return c && c.width > 0; }", timeout=15000)

    # Linkerhelft kiezen -> breedte ~200 px, rood
    page.keyboard.press("c")
    expect(page.locator("#b-kader")).to_be_visible()
    db = page.locator("#b-doek").bounding_box()
    sleep_greep(page, "e", db["x"] + db["width"] / 2, db["y"] + db["height"] / 2)
    page.keyboard.press("Enter")
    expect(page.locator("#b-kader")).to_be_hidden()
    page.keyboard.press("e")
    expect(page.locator("#bewerkpaneel")).to_be_hidden()
    assert bewerken.wacht_klaar(30)
    page.wait_for_timeout(850)
    with Image.open(pad) as im:
        w, h = im.size
        gem = np.asarray(im.convert("RGB")).mean(axis=(0, 1))
    assert abs(w - 200) <= 2 and abs(h - 200) <= 2, (w, h)
    assert gem[0] > 180 and gem[2] < 90, gem

    # 1:1 verhouding -> vierkant
    page.keyboard.press("e")
    expect(page.locator("#b-origineel")).to_be_enabled(timeout=10000)
    page.locator("#b-origineel").click()
    page.wait_for_function("() => { const c = document.getElementById('b-doek'); return c && c.width >= 390; }", timeout=10000)
    page.keyboard.press("c")
    page.locator('[data-ratio="1:1"]').click()
    page.keyboard.press("Enter")
    page.keyboard.press("e")
    assert bewerken.wacht_klaar(30)
    page.wait_for_timeout(850)
    with Image.open(pad) as im:
        w, h = im.size
    assert abs(w - h) <= 2, (w, h)

    # Linkerkwart (rood, staand 100x200) uitsnijden + 90° draaien -> liggend 200x100 én nog steeds rood
    page.keyboard.press("e")
    expect(page.locator("#b-origineel")).to_be_enabled(timeout=10000)
    page.locator("#b-origineel").click()
    page.wait_for_function("() => { const c = document.getElementById('b-doek'); return c && c.width >= 390; }", timeout=10000)
    page.keyboard.press("c")
    db = page.locator("#b-doek").bounding_box()
    sleep_greep(page, "e", db["x"] + db["width"] * 0.25, db["y"] + db["height"] / 2)
    page.keyboard.press("Enter")
    page.keyboard.press("r")
    page.keyboard.press("e")
    assert bewerken.wacht_klaar(30)
    page.wait_for_timeout(850)
    with Image.open(pad) as im:
        w, h = im.size
        gem = np.asarray(im.convert("RGB")).mean(axis=(0, 1))
    assert w > h and abs(w - 200) <= 2 and abs(h - 100) <= 2, (w, h)
    assert gem[0] > 180 and gem[2] < 90, gem
    page.locator("#terug").click()
    expect(page.locator("#groot")).to_be_hidden()


def test_bewerk_video(page, cfg):
    page.locator('.kmap[title="2026"]').click()
    vid = page.locator('.kfoto[data-pad$="bewerk-video.mp4"]')
    expect(vid).to_have_count(1, timeout=15000)
    pad = vid.get_attribute("data-pad")
    vid.click()
    page.keyboard.press("e")
    expect(page.locator("#bewerkpaneel")).to_be_visible(timeout=10000)
    expect(page.locator("#b-knip")).to_be_visible(timeout=10000)
    expect(page.locator("#b-draai")).to_be_visible()
    expect(page.locator("#b-stil")).to_be_visible()
    expect(page.locator("#b-frame")).to_be_visible()
    page.wait_for_function("() => { const v = document.querySelector('#podium video'); return v && v.readyState >= 1 && v.duration >= 11; }", timeout=20000)

    # Begin op 5.3 -> dichtstbijzijnde knippunt 0:04,0; eind op 8.0; stil aan
    page.locator("#podium video").evaluate("v => { v.pause(); v.currentTime = 5.3; }")
    page.wait_for_timeout(120)
    page.keyboard.press("[")
    expect(page.locator("#b-tijd-van")).to_have_text("Begin: 0:04,0", timeout=5000)      # 30 dec: de greep staat waar echt geknipt wordt
    expect(page.locator("#b-knip-info")).to_contain_text("0:04,0")
    page.locator("#podium video").evaluate("v => { v.currentTime = 8.0; }")
    page.wait_for_timeout(120)
    page.keyboard.press("]")
    expect(page.locator("#b-tijd-blijft")).to_have_text("Blijft over: 0:04,0")
    page.locator("#podium video").evaluate("v => { v.currentTime = 1.0; }"); page.locator("#b-speel").click()   # speelt alleen wat blijft
    page.wait_for_function("() => { const v = document.querySelector('#podium video'); return !v.paused && v.currentTime >= 4 && v.currentTime < 8; }", timeout=5000)
    page.keyboard.press(" "); assert page.locator("#podium video").evaluate("v => v.paused")
    t0 = page.locator("#podium video").evaluate("v => v.currentTime"); page.keyboard.press("."); page.wait_for_timeout(200)
    assert 0.02 < page.locator("#podium video").evaluate("v => v.currentTime") - t0 < 0.05
    page.wait_for_function("() => { const c = document.getElementById('b-knip-film'); return c.width && c.getContext('2d').getImageData(c.width - 9, 9, 1, 1).data[3] > 0; }", timeout=20000)
    vb, kb = page.locator("#podium").bounding_box(), page.locator("#b-gereedschap").bounding_box()
    assert vb["y"] + vb["height"] <= kb["y"] and kb["x"] + kb["width"] <= page.locator("#bewerkpaneel").bounding_box()["x"], "tijdlijn ligt over de video of het paneel"
    page.locator("#b-stil").click()
    expect(page.locator("#b-stil")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#b-klaar")).to_contain_text("Opslaan")
    page.screenshot(path=os.path.join(SHOTS, "kijk-video-bewerk.png"))

    # Opslaan en controleren: duur ~4 s, geen audiostroom
    with page.expect_response(lambda r: "/api/kijk/bewerk/opslaan" in r.url and r.status == 200, timeout=10000):
        page.keyboard.press("e")
    expect(page.locator("#bewerkpaneel")).to_be_hidden()
    assert bewerken.wacht_klaar(30), "video opslaan werd niet klaar"
    page.wait_for_timeout(850)
    expect(page.locator("#b-stand")).to_be_hidden(timeout=10000)
    info = kijken._info(pad)
    duur = kijken._duur(info)
    assert abs(duur - 4.0) <= 0.2, (duur, info)
    assert "Audio:" not in info, info

    # Frame opslaan -> nieuwe foto in lijst; Ctrl+Z haalt hem weg
    page.keyboard.press("e")
    expect(page.locator("#b-frame")).to_be_visible(timeout=10000)
    page.wait_for_function("() => { const v = document.querySelector('#podium video'); return v && v.readyState >= 1; }", timeout=20000)
    page.locator("#podium video").evaluate("v => { v.pause(); v.currentTime = 1.0; }")
    page.wait_for_timeout(120)
    page.locator("#b-frame").click()
    frame_el = page.locator('.kfoto[data-pad*="bewerk-video (beeld "]')
    expect(frame_el).to_have_count(1, timeout=15000)
    frame_pad = frame_el.get_attribute("data-pad")
    assert os.path.isfile(frame_pad), f"frame bestaat niet op schijf: {frame_pad}"
    page.keyboard.press("e")
    expect(page.locator("#bewerkpaneel")).to_be_hidden()
    page.keyboard.press("Control+z")
    expect(page.locator('.kfoto[data-pad*="bewerk-video (beeld "]')).to_have_count(0, timeout=15000)
    assert not os.path.exists(frame_pad), "Ctrl+Z haalde het opgeslagen beeld niet weg"
    page.locator("#terug").click()
    expect(page.locator("#groot")).to_be_hidden()


def test_bewerk_lastig(page, cfg):
    """Gevallen uit de eindcontrole (22 dec): weggooien, sluiten, fouten, zwarte hoeken en veel foto's achter elkaar."""
    from kern import bewerken as bw
    m = os.path.join(cfg["bibliotheek"], "2026", "Lastig")
    os.makedirs(m, exist_ok=True)
    for i in range(24):
        Image.new("RGB", (900, 600), (250, 250, 255 - i)).save(os.path.join(m, f"l{i:02d}.jpg"))
    page.reload()
    page.locator("#editorknop").click()
    page.locator('.kmap[title="2026/Lastig"]').click()
    page.locator('.kfoto[data-pad$="l00.jpg"]').click()
    klaar = lambda: page.wait_for_function("() => { const c = document.getElementById('b-doek'); return c && c.width > 0; }", timeout=15000)
    page.keyboard.press("e"); klaar()

    # sluiten midden in een bewerking: de tussenstand is bekend bij de server en wordt dan alsnog opgeslagen
    zet_schuif(page, "#b-contrast", 0.4)
    page.wait_for_function("() => true"); page.wait_for_timeout(700)
    assert bw._CONCEPT["werk"][2]["contrast"] == 0.4 and bw.stand()["wacht"] == 0
    page.keyboard.press("Control+z"); page.wait_for_timeout(700)
    assert bw._CONCEPT["werk"] is None

    # rechtzetten na bijsnijden: uitsnede schuift mee, geen zwarte hoeken
    page.keyboard.press("c"); page.locator('[data-ratio="1:1"]').click()
    sleep_greep(page, "nw", 0, 0)
    page.locator('[data-ratio="vrij"]').click(); sleep_greep(page, "nw", 0, 0)
    k = page.locator("#b-kader").bounding_box(); sleep_greep(page, "e", k["x"] + k["width"] * 0.6, k["y"] + k["height"] / 2)
    page.keyboard.press("Enter")
    page.keyboard.press("c"); zet_schuif(page, "#b-hoek", 20); page.wait_for_timeout(150)      # 30 dec: en doorgaan zonder Toepassen telt ook
    p0 = os.path.join(m, "l00.jpg")
    page.keyboard.press("ArrowRight")
    assert bw.wacht_klaar(30)
    with Image.open(p0) as im:
        assert np.asarray(im.convert("L")).min() > 200, "zwarte hoek"
    page.keyboard.press("ArrowRight"); klaar()

    # een fout blijft niet onzichtbaar als een andere foto daarna wel lukt
    pads = {i: page.locator(f'.kfoto[data-pad$="l{i:02d}.jpg"]').get_attribute("data-pad") for i in (1, 2)}
    echt = render.maak

    def maak(cfg_, bron, *a):
        if bron.endswith("l01.jpg"):
            raise RuntimeError("nagebootste fout")
        return echt(cfg_, bron, *a)
    render.maak = maak
    page.evaluate("""async (p) => { for (const pad of [p[1], p[2]]) await API.post("/api/kijk/bewerk/opslaan", { pad, recept: { contrast: 0.3 } }); }""", {str(k): v for k, v in pads.items()})
    assert bw.wacht_klaar(30)
    render.maak = echt
    page.evaluate("Bewerk.peilStand()")
    expect(page.locator("#toast")).to_contain_text("Opslaan mislukt", timeout=5000)

    # weggooien met een open bewerking: geen foutmelding en niets komt terug
    zet_schuif(page, "#b-contrast", 0.5)
    weg = page.evaluate("document.querySelector('#strip button.aan').dataset.pad")
    page.keyboard.press("Delete")
    expect(page.locator("#toast")).to_contain_text("Weggegooid", timeout=5000)
    page.wait_for_timeout(900)
    assert "mislukt" not in page.locator("#toast").inner_text() and not os.path.exists(weg) and bw.stand()["wacht"] == 0

    # 20 foto's achter elkaar: het snelle voorbeeld (WebGL) blijft werken
    if not page.evaluate("Bewerk.actief"):
        page.keyboard.press("e")
    klaar()
    for _ in range(20):
        page.keyboard.press("ArrowRight"); page.wait_for_timeout(60)
    klaar(); page.wait_for_timeout(300)
    assert page.evaluate("!!document.getElementById('b-doek').getContext('webgl2')"), "teruggevallen op 2D"
    for naam, maat in (("foto", (1280, 820)), ("klein", (560, 480))):
        page.set_viewport_size({"width": maat[0], "height": maat[1]}); page.wait_for_timeout(250)
        page.screenshot(path=os.path.join(tempfile.gettempdir(), f"bewerk-{naam}.png"))
    expect(page.locator("#b-snij")).to_be_visible()                          # 23 dec: gereedschap ook in een smal venster bereikbaar
    page.set_viewport_size({"width": 1280, "height": 820})
    page.keyboard.press("e"); page.keyboard.press("Tab"); page.wait_for_timeout(150)
    page.keyboard.press("e")                                                # E terwijl de panelen verborgen zijn: paneel moet zichtbaar worden
    expect(page.locator("#b-belichting")).to_be_visible()
    page.keyboard.press("Escape"); page.locator("#terug").click()


def test_weggooien_en_map(page, cfg):
    page.wait_for_function("() => document.querySelectorAll('.kfoto').length > 0")
    jpg = page.locator('.kfoto[data-pad$=".jpg"], .kfoto[data-pad$=".jpeg"]').first
    expect(jpg).to_be_visible()
    pad_jpg, naam_jpg = jpg.get_attribute("data-pad"), os.path.basename(jpg.get_attribute("data-pad"))
    n0 = page.locator(".kfoto").count()
    jpg.click()
    expect(page.locator("#groot")).to_be_visible()
    assert "thumb" in page.locator("#podium img.kbeeld").get_attribute("src")
    page.keyboard.press("1")
    page.wait_for_function("() => document.querySelector('#podium img.kbeeld').src.includes('kijk/bestand')", timeout=10000)
    page.keyboard.press("0")
    assert page.locator("#teller").inner_text().endswith(f" van {n0}")
    expect(page.locator("#volscherm")).to_have_count(1)
    expect(page.locator("#draaiknop")).to_be_visible()
    # vertraagde weggooi-actie: knop is disabled tot antwoord binnen is
    def vertraag_weg(route_):
        page.wait_for_timeout(450)
        route_.continue_()
    page.route("**/api/bib/weggooien", vertraag_weg)
    page.locator("#weg").click()
    expect(page.locator("#weg")).to_be_disabled(timeout=2000)
    page.wait_for_function("n => document.querySelector('#teller').innerText.endsWith(' van ' + n)", arg=n0 - 1, timeout=10000)
    expect(page.locator("#weg")).to_be_enabled(timeout=5000)
    page.unroute("**/api/bib/weggooien", vertraag_weg)
    expect(page.locator("#toast")).to_contain_text("Weggegooid")
    gevonden = [r for r, _, fs in os.walk(os.path.join(cfg["quarantaine"], "Weggegooid")) if naam_jpg in fs]
    assert gevonden and not os.path.exists(pad_jpg), "bestand niet in quarantaine/Weggegooid"
    assert page.locator(f'.kfoto[data-pad="{pad_jpg}"]').count() == 0
    page.keyboard.press("Control+z")
    page.wait_for_function("n => document.querySelector('#teller').innerText.endsWith(' van ' + n)", arg=n0, timeout=15000)
    expect(page.locator("#toast")).to_contain_text("teruggezet")
    assert os.path.exists(pad_jpg), "Ctrl+Z zette het bestand niet terug"
    assert page.locator(".kfoto").count() == n0
    page.locator("#terug").click()
    # raster: Ctrl+klik kiest meer, Delete gooit weg, Ctrl+Z terug
    kn = page.locator(".kfoto")
    kn.nth(0).click(); page.locator("#terug").click()
    kn.nth(1).click(modifiers=["Control"])
    assert page.locator(".kfoto.sel").count() == 2
    page.keyboard.press("Delete")
    page.wait_for_function("n => document.querySelectorAll('.kfoto').length === n", arg=n0 - 2, timeout=10000)
    page.keyboard.press("Control+z")
    page.wait_for_function("n => document.querySelectorAll('.kfoto').length === n", arg=n0, timeout=15000)
    # map weggooien en met Ctrl+Z terug
    page.locator('.kmap[title="2022/Weggooitest"]').click()
    page.locator("#mapweg").click()
    page.locator("#mapwegja").click()
    expect(page.locator('.kmap[title="2022/Weggooitest"]')).to_have_count(0, timeout=15000)
    assert os.path.exists(os.path.join(cfg["quarantaine"], "Weggegooid", "2022", "Weggooitest", "sub", "w.jpg"))
    assert not os.path.exists(os.path.join(cfg["bibliotheek"], "2022", "Weggooitest"))
    page.keyboard.press("Control+z")
    expect(page.locator('.kmap[title="2022/Weggooitest"]')).to_have_count(1, timeout=15000)
    assert os.path.exists(os.path.join(cfg["bibliotheek"], "2022", "Weggooitest", "sub", "w.jpg"))


def test_videos(page):
    page.locator('.kmap[title="2026"]').click()
    expect(page.locator('.kfoto[data-pad$="h264-test.mp4"]')).to_have_count(1, timeout=15000)
    page.locator('.kfoto[data-pad$="h264-test.mp4"]').click()
    expect(page.locator("#vbalk")).to_be_visible(timeout=15000)
    expect(page.locator("#draaiknop")).to_be_hidden()
    page.wait_for_function("() => { const v = document.querySelector('#podium video'); return v && v.readyState >= 1 && v.duration > 0; }", timeout=20000)
    assert page.locator("#podium video").evaluate("v => v.hasAttribute('controls')") is False
    p0 = page.locator("#podium video").evaluate("v => v.paused")
    page.locator("#vplay").click()
    assert page.locator("#podium video").evaluate("v => v.paused") != p0, "#vplay wisselde paused niet"
    page.locator("#vplay").click()
    dur = page.locator("#podium video").evaluate("v => v.duration")
    lb = page.locator("#vlijn").bounding_box()
    page.mouse.click(lb["x"] + lb["width"] / 2, lb["y"] + lb["height"] / 2)
    ct = page.locator("#podium video").evaluate("v => v.currentTime")
    assert abs(ct - dur / 2) < max(0.6, dur * 0.1), (ct, dur)
    assert "/" in page.locator("#vtijd").inner_text()
    page.locator("#podium video").evaluate("v => { v.pause(); v.currentTime = 1.0; }")
    page.keyboard.press("Shift+ArrowRight"); page.wait_for_timeout(150)
    assert abs(page.locator("#podium video").evaluate("v => v.currentTime") - 6.0) < 0.6
    page.keyboard.press("Shift+ArrowLeft"); page.wait_for_timeout(150)
    assert abs(page.locator("#podium video").evaluate("v => v.currentTime") - 1.0) < 0.6
    pk0 = page.locator("#podium video").evaluate("v => v.paused")
    page.keyboard.press("k")
    assert page.locator("#podium video").evaluate("v => v.paused") != pk0, "toets K wisselde paused niet"
    page.keyboard.press("k")
    page.locator("#vherhaal").click()
    assert page.locator("#podium video").evaluate("v => v.loop") is True
    page.mouse.move(lb["x"] + lb["width"] * 0.25, lb["y"] + lb["height"] / 2)
    expect(page.locator(".vtip")).to_be_visible()
    assert ":" in page.locator(".vtip").inner_text()
    page.screenshot(path=os.path.join(TMP, "kijk_video.png"))
    page.locator("#terug").click()
    expect(page.locator("#groot")).to_be_hidden()
    # HEVC -> omzetten
    page.locator('.kfoto[data-pad$="hevc-test.mp4"]').click()
    expect(page.locator("#omzetten")).to_be_visible(timeout=20000)
    expect(page.locator("#podium")).to_contain_text("Deze video kan dit venster niet direct afspelen.")
    page.locator("#omzetten").click()
    page.wait_for_function("() => { const v = document.querySelector('#podium video'); return v && v.videoWidth > 0; }", timeout=60000)
    page.locator("#terug").click()
    expect(page.locator("#groot")).to_be_hidden()


def test_autogroep(page, cfg):
    """27 dec: Auto op veel foto's: proef, uitvinken, uitvoeren, alles terug; en een deel kiezen met Shift+klik."""
    from kern import media
    m = os.path.join(cfg["bibliotheek"], "2026", "Autotest")
    os.makedirs(m, exist_ok=True)
    rng = np.random.default_rng(5); yy, xx = np.mgrid[0:400, 0:600]
    goed = np.clip(np.stack([25 + 205 * (xx / 600) + 15 * np.sin(yy * .05)] * 3, -1) + rng.normal(0, 6, (400, 600, 3)), 0, 255)
    for i in range(6):
        a = goed if i == 5 else 255 * ((goed / 255) ** 2.2 * 2.0 ** -(1.2 + i * .3)) ** (1 / 2.2)
        Image.fromarray(a.astype(np.uint8)).save(os.path.join(m, f"a{i}.jpg"), quality=92)
    shutil.copyfile(os.path.join(HIER, "sjabloon.mp4"), os.path.join(m, "film.mp4"))
    pad = lambda i: os.path.join(m, f"a{i}.jpg")
    voor = [media.sha(pad(i)) for i in range(6)]
    nu = lambda: [media.sha(pad(i)) != voor[i] for i in range(6)]
    page.reload()
    page.locator('.kmap[title="2026/Autotest"]').click()
    expect(page.locator("#raster .kfoto")).to_have_count(7, timeout=20000)
    expect(page.locator("#autogroep")).to_be_hidden()        # in Bekijken niet
    page.locator("#editorknop").click()
    expect(page.locator("#autogroep")).to_have_text("Auto op deze map")
    page.locator("#autogroep").click()
    expect(page.locator(".kautokaart")).to_have_count(5, timeout=20000)
    expect(page.locator(".kautostand")).to_have_text("5 foto's veranderen · 1 al goed · 1 video overgeslagen")
    expect(page.locator("#autodoen")).to_have_text("Uitvoeren (5)")
    page.wait_for_timeout(200)
    page.screenshot(path=os.path.join(TMP, "auto_proef.png"))
    assert [k[-6:] for k in page.locator(".kautokaart").evaluate_all("(a) => a.map((k) => k.dataset.pad)")] == [f"a{i}.jpg" for i in range(5)]
    assert page.locator(".kautokaart").evaluate_all("""(a) => a.every((k) => { const v = k.querySelector("input").getBoundingClientRect(), r = k.getBoundingClientRect();
        return v.height >= 14 && v.bottom <= r.bottom && k.querySelector(".kautouitleg").getBoundingClientRect().bottom <= r.bottom; })"""), "vinkje of uitleg valt buiten de kaart"
    page.locator('.kautokaart[data-pad$="a1.jpg"] .kautobeeld').click()
    expect(page.locator(".kgroter canvas")).to_have_count(2)
    page.screenshot(path=os.path.join(TMP, "auto_groter.png"))
    page.keyboard.press("Escape")
    expect(page.locator(".kgroter")).to_have_count(0)
    expect(page.locator("#autoscherm")).to_be_visible()
    page.locator("#autoalles").click()
    expect(page.locator("#autodoen")).to_be_disabled()
    page.locator("#autoalles").click()
    page.locator('.kautokaart[data-pad$="a0.jpg"] input').uncheck()
    expect(page.locator("#autodoen")).to_have_text("Uitvoeren (4)")
    assert nu() == [False] * 6, "de proef heeft iets veranderd"
    page.locator("#autodoen").click()
    expect(page.locator("#autoscherm")).to_have_count(0)
    expect(page.locator("#autobalk")).to_contain_text("4 foto's met Auto aangepast", timeout=60000)
    assert nu() == [False, True, True, True, True, False], nu()
    page.wait_for_timeout(300)
    page.screenshot(path=os.path.join(TMP, "auto_balk.png"))
    # nog een keer: wat al gedaan is telt niet meer mee; annuleren verandert niets; de vorige groep kan van hier uit terug
    page.locator("#autogroep").click()
    expect(page.locator(".kautostand")).to_have_text("1 foto verandert · 1 al goed · 4 al bewerkt · 1 video overgeslagen", timeout=20000)
    expect(page.locator("#autovorige")).to_be_visible()
    page.keyboard.press("Escape")
    page.locator("#autoterug").click()
    expect(page.locator("#toast")).to_have_text("4 teruggezet", timeout=30000)
    assert nu() == [False] * 6, nu()
    expect(page.locator("#autobalk")).to_be_hidden()
    # een deel kiezen: Ctrl+klik en dan Shift+klik
    kn = lambda i: page.locator(f'#raster .kfoto[data-pad$="a{i}.jpg"]')
    kn(1).click(modifiers=["Control"]); kn(3).click(modifiers=["Shift"])
    expect(page.locator("#raster .kfoto.sel")).to_have_count(3)
    expect(page.locator("#autogroep")).to_have_text("Auto op 3 gekozen")
    page.locator("#autogroep").click()
    expect(page.locator("#autodoen")).to_have_text("Uitvoeren (3)", timeout=20000)
    page.locator("#autodoen").click()
    expect(page.locator("#autobalk")).to_contain_text("3 foto's met Auto aangepast", timeout=60000)
    assert nu() == [False, True, True, True, False, False], nu()
    page.keyboard.press("Control+z")                         # Ctrl+Z is ook één stap
    expect(page.locator("#toast")).to_have_text("3 teruggezet", timeout=30000)
    assert nu() == [False] * 6
    expect(page.locator("#autobalk")).to_be_hidden()


def test_naar_map(page, cfg):
    """30 dec: een foto direct in een map: vanuit het grote beeld, nieuwe map, slepen en vanuit zoeken."""
    bib = cfg["bibliotheek"]; m = os.path.join(bib, "2026", "Sorteertest"); os.makedirs(m)
    for i in range(6):
        Image.new("RGB", (320, 240), (40 * i, 90, 200)).save(os.path.join(m, f"IMG_20260301_10000{i}.jpg"))
    er = lambda rel: sorted(os.listdir(os.path.join(bib, *rel.split("/")))) if os.path.isdir(os.path.join(bib, *rel.split("/"))) else []
    page.reload()
    page.locator('.kmap[title="2026/Sorteertest"]').click()
    kn = page.locator("#raster .kfoto"); expect(kn).to_have_count(6, timeout=20000)
    page.locator("#editorknop").click()
    assert page.locator(".kvink, #kiesbalk").count() == 0                          # geen vinkjes of kiesbalk: niet gewenst
    kn.nth(0).click(); page.locator("#naarmap").click()                             # vanuit de open foto, in een nieuwe map
    page.locator(".knaarmap input").fill("Bergen")
    page.keyboard.press("Enter")
    expect(page.locator("#toast")).to_contain_text("1 bestand naar Bergen", timeout=10000)
    expect(page.locator("#teller")).to_have_text("1 van 5")                        # de volgende foto komt in beeld
    page.route("**/api/bib/verplaats", lambda r: (time.sleep(0.8), r.continue_()))      # traag verplaatsen: een snelle tweede M, Enter mag niet verloren gaan
    page.keyboard.press("m"); expect(page.locator(".kmapregel").first).to_contain_text("Bergen"); page.keyboard.press("Enter")   # laatst gebruikte map: M, Enter
    expect(page.locator("#teller")).to_have_text("1 van 4", timeout=10000); page.keyboard.press("m"); page.keyboard.press("Enter")
    expect(page.locator("#teller")).to_have_text("1 van 3", timeout=10000); page.unroute("**/api/bib/verplaats"); page.locator("#terug").click()
    page.wait_for_function("() => !document.querySelector('#naarmap').disabled", timeout=10000)
    expect(kn).to_have_count(3); assert len(er("2026/Bergen")) == 3, er("2026/Bergen")
    expect(page.locator('.kmap[title="2026/Bergen"] .n')).to_have_text("3")
    page.keyboard.press("Control+z"); expect(kn).to_have_count(4, timeout=10000); assert len(er("2026/Bergen")) == 2
    kn.nth(1).drag_to(page.locator('.kmap[title="2026/Bergen"]'))                    # slepen
    expect(kn).to_have_count(3, timeout=10000); assert len(er("2026/Bergen")) == 3
    kn.nth(0).click(); expect(page.locator("#groot")).to_be_visible()
    page.keyboard.press("m"); expect(page.locator(".knaarmap")).to_be_visible(); page.keyboard.press("Escape")
    expect(page.locator(".knaarmap")).to_have_count(0); expect(page.locator("#groot")).to_be_visible()
    page.locator("#naarmap").click(); page.keyboard.press("Enter")
    expect(page.locator("#teller")).to_have_text("1 van 2", timeout=10000)          # de volgende komt in beeld
    page.locator("#terug").click()
    page.locator("#zoek").fill("Bergen"); expect(kn).to_have_count(4, timeout=20000)
    kn.nth(0).click(); expect(page.locator("#groot")).to_be_visible()
    page.keyboard.press("m"); page.locator(".knaarmap input").fill("sorteertest"); page.keyboard.press("Enter")
    expect(kn).to_have_count(3, timeout=20000); assert len(er("2026/Sorteertest")) == 3
    page.locator("#zoekwis").click()
    # buiten de trip: gewoon doen; Trips bijwerken laat hem daar staan (2 jan)
    r = page.evaluate("""async () => (await API.get("/api/trips"))[0]""")
    page.locator('.kmap[title="2026/Sorteertest"]').click(); expect(kn).to_have_count(3, timeout=10000)
    kn.nth(0).click(); page.locator("#naarmap").click()
    page.locator(".knaarmap input").fill(r["map"]); page.keyboard.press("Enter")
    expect(page.locator("#toast")).to_contain_text("1 bestand naar", timeout=10000); expect(page.locator("#toast")).not_to_contain_text("Let op")
    page.locator("#terug").click(); page.keyboard.press("Control+z"); expect(kn).to_have_count(3, timeout=10000)


def test_esc_editor(page):
    """30 dec: Esc zet de editor uit, steeds één stap tegelijk; daarna doet Esc weer wat hij altijd deed."""
    knop, groot, raster = page.locator("#editorgroot"), page.locator("#groot"), page.locator("#editorknop")
    esc = lambda: page.keyboard.press("Escape")
    uit = lambda: page.evaluate("() => !document.body.classList.contains('editor')")
    page.locator('.kmap[title="2026"]').click(); expect(page.locator(".kfoto").first).to_be_visible(timeout=20000)
    if uit(): raster.click()
    page.locator(".kfoto").nth(1).click(modifiers=["Control"]); expect(page.locator(".kfoto.sel")).to_have_count(1)
    esc(); expect(raster).to_have_text("Editor"); assert uit(); expect(page.locator(".kfoto.sel")).to_have_count(0)
    raster.click(); page.keyboard.press("?"); expect(page.locator("#helpdialoog")).to_be_visible()
    esc(); expect(page.locator("#helpdialoog")).to_be_hidden(); assert not uit(), "Esc hoort eerst het venster te sluiten"
    page.locator(".kfoto:not(.video)").first.click(); expect(groot).to_be_visible(); teller = page.locator("#teller").inner_text()
    page.keyboard.press("e"); expect(page.locator("#bewerkpaneel")).to_be_visible()
    esc(); expect(page.locator("#bewerkpaneel")).to_be_hidden(); assert not uit()       # 1: bewerken dicht
    esc(); expect(knop).to_have_text("Editor"); assert uit()                             # 2: editor uit, zelfde foto blijft staan
    expect(groot).to_be_visible(); assert page.locator("#teller").inner_text() == teller
    esc(); expect(groot).to_be_hidden()                                                  # 3: terug naar het raster
    raster.click()


def test_grote_map(page):
    t0 = time.perf_counter()
    page.locator('.kmap[title="2025/GroteMap"]').click()
    page.wait_for_function("() => document.querySelectorAll('.kfoto').length === 310", timeout=60000)
    duur = time.perf_counter() - t0
    cv = page.locator(".kdagblok").nth(1).evaluate("e => getComputedStyle(e).contentVisibility")
    assert cv == "auto", cv
    # 31 dec: bij 6000 foto's maakten deze dingen elke klik seconden traag
    eindeloos = page.evaluate("() => document.getAnimations().filter((a) => a.effect.getTiming().iterations === Infinity).length")
    assert eindeloos == 0, f"{eindeloos} eindeloze animaties in het raster"
    stand = lambda: page.evaluate("""() => ({ nrs: [...document.querySelectorAll('.kfoto')].every((k, i) => k.dataset.i === String(i)), n: document.querySelectorAll('.kfoto').length,
        koppen: [...document.querySelectorAll('.kdagblok')].every((b) => b.querySelector('.kdag').textContent.endsWith(' · ' + b.querySelectorAll('.kfoto').length)),
        zelfde: document.querySelector('.kfoto[data-i="299"]') === window._blijft, kop: document.querySelectorAll('.krasterkop').length })""")
    vragen = []; luister = lambda r: vragen.append(r.url) if "zonder_datum" in r.url else None; page.on("request", luister)
    if not page.evaluate("() => document.body.classList.contains('editor')"): page.locator("#editorknop").click()
    page.evaluate("() => { window._blijft = document.querySelector('.kfoto[data-i=\"300\"]'); }")
    page.locator(".kfoto").nth(2).click(modifiers=["Control"]); page.keyboard.press("Delete")
    expect(page.locator(".kfoto")).to_have_count(309, timeout=10000); s = stand()
    assert s == {"nrs": True, "n": 309, "koppen": True, "zelfde": True, "kop": 1}, f"weggooien tekende alles opnieuw of telt verkeerd: {s}"
    page.keyboard.press("Control+z"); expect(page.locator(".kfoto")).to_have_count(310, timeout=10000); s = stand(); assert s["nrs"] and s["koppen"], s
    page.remove_listener("request", luister); assert not vragen, "de mapinhoud weet al waar een datum in zit"
    page.locator("#raster").evaluate("e => { e.scrollTop = e.scrollHeight / 2; }")
    page.wait_for_timeout(120)
    page.locator(".kfoto").nth(150).click()
    expect(page.locator("#groot")).to_be_visible()
    page.evaluate("() => { window._stripRef = document.querySelector('#strip button'); }")
    for _ in range(5):
        page.keyboard.press("ArrowRight")
    assert page.evaluate("() => document.querySelector('#strip button') === window._stripRef"), "filmstrip werd herbouwd"
    n = page.locator("#strip button").count(); assert 0 < n < 80, f"filmstrip maakt {n} plaatjes voor 310 foto's"
    assert page.locator("#teller").inner_text() == "156 van 310"
    page.locator("#terug").click()
    expect(page.locator("#groot")).to_be_hidden()
    print(f"grote map (310 foto's, 6 dagen): geladen in {duur:.2f} s; content-visibility=auto; filmstrip hergebruikt")


VORIGE_ZICHT = """([bak, foto]) => { const v = document.querySelector(bak), r = v.getBoundingClientRect(); return [...v.querySelectorAll(foto)].filter((f) => {
    const b = f.getBoundingClientRect(); return b.top >= r.top + 5 && b.bottom <= r.bottom - 5; }).map((f) => [f.dataset.pad, Math.round(f.getBoundingClientRect().top)]); }"""


def test_vorige_map(page, grote, andere, derde, bak, foto, gekozen):
    """31 dec: per ongeluk een andere map: binnen 10 s terug = zelfde plek en selectie. Alleen de laatste map; daarna vergeten. Werkt voor beide apps."""
    zicht = lambda: page.evaluate(VORIGE_ZICHT, [bak, foto]); top = lambda: page.locator(bak).evaluate("e => e.scrollTop")
    def naar(m, n=None):
        page.locator(m).click(); expect(page.locator(f"{bak} {foto}").first).to_be_visible(timeout=20000)
        if n: expect(page.locator(f"{bak} {foto}")).to_have_count(n, timeout=20000)
        page.wait_for_timeout(350)
    def plek():
        page.locator(bak).evaluate("e => { e.scrollTop = e.scrollHeight * .6; }"); page.wait_for_timeout(500); z = zicht(); assert len(z) >= 4 and top() > 500; return z
    def zelfde(voor):
        nu = dict(zicht()); goed = [p for p, t in voor if p in nu and abs(nu[p] - t) <= 3]; assert len(goed) == len(voor), f"{len(goed)} van {len(voor)} op hun plek"
    page.clock.install()
    naar(grote, 310); voor = plek(); page.locator(f"{bak} {foto}[data-pad={json.dumps(voor[1][0])}]").click(modifiers=["Control"])
    naar(andere); assert top() < 50; expect(page.locator(gekozen)).to_have_count(0)
    page.clock.fast_forward(6000); page.locator(grote).dblclick(); expect(page.locator(f"{bak} {foto}")).to_have_count(310, timeout=20000); page.wait_for_timeout(500)
    zelfde(voor); expect(page.locator(gekozen)).to_have_count(1)                      # ook met een dubbelklik
    assert page.locator(gekozen).get_attribute("data-pad") == voor[1][0]
    naar(andere); naar(derde); naar(grote, 310); assert top() < 50                    # doorgeklikt: alleen de laatste map telt nog
    voor = plek(); naar(andere); page.clock.fast_forward(11000); naar(grote, 310); assert top() < 50      # na 10 s vergeten
    voor = plek(); page.locator(andere).click(); page.locator(grote).click(); page.locator(andere).click(); naar(grote, 310); zelfde(voor)       # heel snel heen en weer


def test_twee_apps(page, cfg):
    """30 dec: LTC-app en LTC Foto's naast elkaar. Terug in het venster: wat in de andere app veranderde is te zien, op dezelfde plek."""
    import urllib.request
    a, srv = appmod.start(dict(cfg), poort=18960, browser=False)
    threading.Thread(target=srv.serve_forever, daemon=True).start(); url = f"http://127.0.0.1:{srv.server_address[1]}"
    def lt(adres, data):
        r = urllib.request.Request(url + adres, data=json.dumps(data).encode(), headers={"Content-Type": "application/json", "X-Fotobeheer": "1"}, method="POST")
        return json.loads(urllib.request.urlopen(r).read())
    def weg_en_terug(p, doe):                                                       # ander venster aanklikken, daar iets doen, terugkomen
        with p.expect_response("**/api/bib/stand"): p.evaluate("() => { dispatchEvent(new Event('blur')); }")
        p.wait_for_timeout(100); doe(); p.evaluate("() => { dispatchEvent(new Event('focus')); }")
    grote = '.kmap[title="2025/GroteMap"]'
    page.locator(grote).click(); kn = page.locator(".kfoto"); expect(kn).to_have_count(310, timeout=60000)
    page.locator("#raster").evaluate("e => { e.scrollTop = e.scrollHeight / 2; }"); page.wait_for_timeout(400)
    y = page.locator("#raster").evaluate("e => e.scrollTop")
    weg_en_terug(page, lambda: None); page.wait_for_timeout(400); expect(kn).to_have_count(310)
    pad = kn.nth(3).get_attribute("data-pad")
    weg_en_terug(page, lambda: lt("/api/bib/weggooien", {"paden": [pad]}))
    expect(kn).to_have_count(309, timeout=20000); expect(page.locator(grote + " .n")).to_have_text("309")
    page.wait_for_timeout(300); assert abs(page.locator("#raster").evaluate("e => e.scrollTop") - y) < 250, "beeld versprong"
    page.keyboard.press("Control+z"); expect(page.locator("#toast")).to_contain_text("De laatste stap was in de LTC-app", timeout=10000)
    assert not os.path.exists(pad)                                                  # eerst vragen
    page.keyboard.press("Control+z"); expect(kn).to_have_count(310, timeout=20000); assert os.path.exists(pad)
    # en andersom
    b = page.context.browser.new_page(viewport={"width": 1280, "height": 820}); b.goto(url + "/#bibliotheek")
    b.locator('.boom button[title="2025/GroteMap"]').click(); expect(b.locator(".raster .foto")).to_have_count(310, timeout=60000)
    c = page.context.browser.new_page(viewport={"width": 1280, "height": 820}); c.goto(url + "/#bibliotheek")
    test_vorige_map(c, '.boom button[title="2025/GroteMap"]', '.boom button[title="2026"]', '.boom button[title="2025"]', ".fotovak", ".foto", ".fotovak .foto.gekozen")
    c.set_viewport_size({"width": 620, "height": 820}); c.close()
    page.keyboard.press("Escape"); page.locator("#editorknop").click() if page.locator("#editorknop").inner_text() == "Editor" else None
    kn.nth(3).focus()
    weg_en_terug(b, lambda: (page.keyboard.press("Delete"), expect(kn).to_have_count(309, timeout=10000)))
    expect(b.locator(".raster .foto")).to_have_count(309, timeout=20000)
    b.locator("body").press("Control+z"); expect(b.locator(".zone-status")).to_contain_text("De laatste stap was in LTC Foto's", timeout=10000)
    b.locator("body").press("Control+z"); expect(b.locator(".raster .foto")).to_have_count(310, timeout=20000)
    b.close(); srv.shutdown(); page.reload(); expect(page.locator(".kfoto").first).to_be_visible(timeout=20000); page.locator("#editorknop").click()


def test_smal_venster(page):
    page.set_viewport_size({"width": 600, "height": 700})
    expect(page.locator("#zijbalkknop")).to_be_visible()
    page.locator("#zijbalkknop").click()
    expect(page.locator("#kijkapp")).to_have_class("kijkapp mappen-open")
    page.locator("#ksluier").click(position={"x": 520, "y": 300})
    expect(page.locator("#kijkapp")).to_have_class("kijkapp")
    page.locator("#zijbalkknop").click()
    expect(page.locator("#kijkapp")).to_have_class("kijkapp mappen-open")
    page.keyboard.press("Escape")
    expect(page.locator("#kijkapp")).to_have_class("kijkapp")
    page.set_viewport_size({"width": 1280, "height": 820})


def route(pw, poort):
    base, srv, cfg = server(poort)
    br = pw.chromium.launch(executable_path=CHROME)
    page = br.new_page(viewport={"width": 1280, "height": 820})
    fouten = []
    page.on("console", lambda m: m.type == "error" and "favicon" not in m.text and "404" not in m.text and "network" not in m.text.lower() and fouten.append(m.text))
    page.on("pageerror", lambda e: fouten.append(str(e)))
    los = []
    page.on("request", lambda r: "iconen.svg" in r.url and los.append(r.url))
    page.goto(base + "/")
    test_standen(page)
    test_mappen_en_raster(page)
    test_zoeken(page, cfg)
    test_zoeken_beeld(page, cfg)
    test_groot_zoom_en_extras(page)
    test_videos(page)
    test_bewerk_foto(page, cfg)
    test_bewerk_auto_en_schuiven(page, cfg)
    test_bewerk_bijsnijden(page, cfg)
    test_bewerk_video(page, cfg)
    test_bewerk_lastig(page, cfg)
    test_weggooien_en_map(page, cfg)
    test_autogroep(page, cfg)
    test_naar_map(page, cfg)
    test_esc_editor(page)
    test_grote_map(page)
    c = page.context.browser.new_page(viewport={"width": 1280, "height": 820}); c.goto(page.url); c.locator("#editorknop").click()      # kiezen kan alleen met Editor aan
    test_vorige_map(c, '.kmap[title="2025/GroteMap"]', '.kmap[title="2026"]', '.kmap[title="2025"]', "#raster", ".kfoto", "#raster .kfoto.sel"); c.close()
    test_twee_apps(page, cfg)
    test_smal_venster(page)
    assert not los, "iconen komen uit de pagina zelf; los ophalen laat ze even verdwijnen"
    br.close(); srv.shutdown()
    return fouten


if __name__ == "__main__":
    with sync_playwright() as pw:
        try:
            f = route(pw, 18920)
            print(f"kijkroute geslaagd; paginafouten: {f or 'geen'}")
            sys.exit(1 if f else 0)
        except Exception as e:
            import traceback; regel = [f.lineno for f in traceback.extract_tb(e.__traceback__) if f.filename.endswith("kijk_ui_test.py")][-1]
            print(f"MISLUKT (regel {regel}): {type(e).__name__}: {str(e)[:600]}")
            sys.exit(1)
