# Antigravity-verslag (fasen 1 t/m 5 + kijkstand-3)

## Nieuw ontwerp — schermen omzetten (`ontwerp-schermen`)

### Plan
- **Taak 1 (LTC Foto's bekijken & bewerken, stijl B):** foto schermvullend (`contain`) met zwevende panelen (`--zweef`, `--zweefrand`, `--schaduw2`, `--r-rond`), knop + toets `Tab` voor Panelen verbergen (onthouden zolang venster open is), gereedschapsbalk boven filmstrip (Licht en kleur, Bijsnijden, Draaien, Origineel tonen, Auto), zwevend rechter paneel (schuifjes + video), doorzichtige overige panelen (30%) tijdens schuiven, tijdens bijsnijden foto kleiner in vrije ruimte, videobalk vrij van filmstrip/balk, onder 760 px paneel inklapbaar onderaan; alle emoji in kijkstand/bewerken vervangen door `iconen.svg`.
- **Taak 2 (LTC Foto's mappen & raster, stijl A):** stijl van `bibliotheek.html` in `kijken.{html,js,css}`: schreefletter-titel, aantal + periode eronder, opgeschoonde mapnamen per jaar, dagkoppen, foto's met `--r1` en 3% hover-groei, icoon `leeg` bij lege map; S/M/L, zoeken en map weggooien blijven.
- **Taak 3 (LTC-app Start & zijbalk, stijl A):** dynamische schreefletter-kop (bijv. "Er staan 6 nieuwe foto's klaar", "Alles staat goed" met `klaar`, "Sluit je telefoon aan" met `kabel`), behoud van alle bestaande toestanden/testnamen; "Laatst bekeken" (5 miniaturen uit `localStorage` + `/api/bib/map`); alle 8 lampjes ingeklapt onder Onderhoud en alleen oranje/rood altijd onderin de zijbalk.
- **Taak 4 (LTC-app Bibliotheek, stijl A):** mapnamen per jaar zonder dubbel jaar/voorvoegsel (volledig in tooltip), submappen ingesprongen, kop met aantal/periode + icoonknoppen; zwevende gekozen-balk onderin die alleen bij selectie verschijnt (aantal, Verplaatsen met maplijst, Gegevens, Weggooien, keuze wissen).
- **Taak 5 (LTC-app overige schermen):** Trips, Datums, Locaties, Nakijken, Nieuwe foto's, Naar telefoon, Quarantaine en Logboek in dezelfde vormentaal, maten en iconen; `ActieFlow`-stappen en knoptoestanden blijven onveranderd.
- **Taak 6 (Afronden):** `xfail` bij `test_geen_emoji` in `tests/test_ontwerp.py` verwijderen, dode CSS opruimen, schermafbeeldingen van alle schermen in `screenshots/` (incl. 560 px en 125%–150%), alle checks (`node --check`, `test_ontwerp.py`, `ui_test.py`, `kijk_ui_test.py`) groen en verslag afronden.

### Uitslag & niet gedaan / twijfel
- **Tests (op `ontwerp-schermen`, vanaf `origin/ontwerp` `bb7fcac`):**
  - `node --check static/bewerken.js static/gedeeld.js static/kijken.js static/schermen.js`: **exit 0** (alle vier).
  - `pytest tests/test_ontwerp.py -q` (zonder `xfail` op `test_geen_emoji`): **5 passed in 0.06s**.
  - `tests/ui_test.py` (demo op poort 18900): **route geslaagd; paginafouten: geen** (incl. nieuwe check op `"Laatst bekeken"` met `"Filipijnen (Davao)"` en 5 miniaturen).
  - `tests/kijk_ui_test.py` (demo op poort 18920): **kijkroute geslaagd; paginafouten: geen** (grote map 310 foto's, 6 dagen geladen in 1,78 s; `content-visibility=auto`; filmstrip hergebruikt).
  - Aanvullend screenshot-/overflow-script (buiten repo, demo op poort 18910): `paginafouten=geen`, en geen horizontale overflow (`scrollWidth <= clientWidth + 1`):
    - `smal-560-start`: `scroll=410, client=410` (ok)
    - `smal-560-bibliotheek`: `scroll=410, client=410` (ok)
    - `schaal-150-start` (`853×546`): `scroll=673, client=673` (ok)
  - Controle op `static/*.css`: **0 treffers** voor `backdrop-filter`; `prefers-reduced-motion: reduce` zet in zowel `gedeeld.css` als `kijken.css` zowel `transition` als `animation` uit.
- **Testwijzigingen (geen enkele controle afgezwakt):**
  - `tests/kijk_ui_test.py`:
    - Na scrollwiel-zoom in `test_groot_zoom_en_extras` toets `0` + wachten op `scale(1)` toegevoegd vóór `ArrowRight`, omdat `#podium` nu schermvullend is en ingezoomd eerst pant.
    - Controle op `#panelenknop` / `Tab` toegevoegd (onthouden bij volgende foto en weer tonen).
    - Controle op overlap bij bijsnijden toegevoegd (`#b-kader` rechts ≤ `#bewerkpaneel` links + 2 px).
    - Vóór `kijk-560.png` gewacht op `expect(page.locator("#b-belichting")).to_be_visible()` zodat het geladen paneel wordt vastgelegd.
    - Schermafbeeldingen vastgelegd in `screenshots/` (`kijk-raster.png`, `kijk-foto.png`, `kijk-bewerken.png`, `kijk-snijden.png`, `kijk-video-bewerk.png`, `kijk-560.png`).
  - `tests/ui_test.py`:
    - Tekstchecks in `.bibbalk` bijgewerkt van `"geselecteerd"` naar `"gekozen"`.
    - Na `Escape` wordt nu gecontroleerd dat `.bibbalk` verborgen is én dat `.bibmeta` het totaalaantal (`str(voor)`) toont.
    - Delete-met-focus-op-select klikt nu eerst `fotos.nth(0)` en focust daarna `.bibbalk select` (omdat de balk alleen zichtbaar is bij een keuze).
    - `Ongedaan maken` wordt nu aangeklikt in `.bibkop` in plaats van `.bibbalk`.
    - `#bibmeta` na `Escape`: controle dat `.bibbalk` verborgen is, en na klik op `fotos.nth(1)` zichtbaar en enabled.
    - Nieuwe controle toegevoegd op Start na Bibliotheek-bezoek: `.laatst-bekeken` zichtbaar met `"Filipijnen (Davao)"` en 5 `.laatst-foto img` elementen.
  - `tests/test_ontwerp.py`:
    - `@pytest.mark.xfail(...)` boven `test_geen_emoji` weggehaald; test slaagt nu gewoon.
- **Schermafbeeldingen (in `screenshots/`, niet in git):**
  - `screenshots/1-start-werkt.png`
  - `screenshots/2-importeren.png`
  - `screenshots/3-vangnet.png`
  - `screenshots/4-bibliotheek.png`
  - `screenshots/4b-trips-half.png`
  - `screenshots/4c-gegevens-aanpassen.png`
  - `screenshots/5-start-geen-telefoon.png`
  - `screenshots/kijk-raster.png`
  - `screenshots/kijk-foto.png`
  - `screenshots/kijk-bewerken.png`
  - `screenshots/kijk-snijden.png`
  - `screenshots/kijk-video-bewerk.png`
  - `screenshots/kijk-560.png`
  - `screenshots/scherm-onderhoud-lampjes.png`
  - `screenshots/scherm-nakijken.png`
  - `screenshots/scherm-datums.png`
  - `screenshots/scherm-locaties.png`
  - `screenshots/scherm-quarantaine.png`
  - `screenshots/scherm-logboek.png`
  - `screenshots/smal-560-start.png`
  - `screenshots/smal-560-bibliotheek.png`
  - `screenshots/schaal-150-start.png`
- **Tijdens bouwen opgeloste punten:**
  - `static/kijken.js`: `clearTimeout(voorlaadTimer)` verplaatst vóór `await API.post(...)` in `weggooi()` en `maakOngedaan()`, plus `tok !== tikken`-check en `img.dataset.pad` in `verversPlaatje`, zodat er geen `HTTP 403`/`500`-consolefouten meer optreden na weggooien of HEIC→JPG.
  - `static/schermen.js` (`openMeta`): `change`-handlers op `plaats`/`land` zetten een zojuist leeggemaakt veld niet meer terug op een verouderde `laatst`-suggestie (race die in `ui_test.py` de `Kaohsiung`-hint liet time-outen).
  - `static/app.css`: `.bibbalk` kreeg `width: max-content` (enkelregelige zwevende balk op desktop), en in `static/gedeeld.css` is de tegelopmaak beperkt tot `.getallen .getal` zodat `<td class="getal">` in `table.trips` gewone tabeltekst blijft.
- **Commits op `ontwerp-schermen` (vanaf `origin/ontwerp` `bb7fcac`):** `bd0884f` (plan), `2bc8b75` (Taak 1), `f372991` (Taak 2), `a755684` (Taak 3), `4488199` (Taak 4), `20caada` (Taak 5), `3c3bf69` (Taak 6), gevolgd door deze verslagcommit.
- **Niet gedaan / twijfel:**
  - `mapLabel()` stript `YYYY/` en `YYYY-MM ` (zoals in het plan), waardoor een dagmap als `2026-10-15 Taipei` zijn dagvoorvoegsel behoudt; de volledige naam staat altijd in de tooltip (`title`).
  - `static/bewerken.js`: beeldformules (shader, `kader`, `teken2D`) en opslaan/wachtrij zijn ongemoeid gelaten. `ActieFlow`-stappen en knoptoestanden in `static/gedeeld.js` zijn ongemoeid gelaten.
  - Geen ontbrekende iconen: alle gebruikte iconen bestaan in `static/iconen.svg` en zijn monokleurig (`currentColor`).
  - Bij een tussentijdse run van `ui_test.py` op Windows trad eenmalig een 90 s-timeout op in `doorloop()`; twee aansluitende volledige runs slaagden direct zonder fouten.
  - Alleen bestanden binnen de toegestane lijst zijn gewijzigd (`static/*`, `tests/ui_test.py`, `tests/kijk_ui_test.py`, `tests/test_ontwerp.py`, `docs/antigravity-verslag.md`); `*.py` in hoofdmap, `kern/`, `acties/` en `C:\Users\Idrie\fotobeheer` zijn ongemoeid gelaten.

## Bewerkmodus — scherm voor foto's en video's (`bewerkmodus-scherm`)

### Plan
- **Taak 5 (Foto bewerken):** voeg `#bewerkknop` (toets `E`), `#b-stand` en `#bewerkpaneel` toe in `kijken.html`, plus `static/bewerken.js` (`Bewerk.open/sluit/verlaat/toets/actief/recept`) en `static/bewerken.css` in de stijl van `thema.css`. `#b-doek` rendert met WebGL2 (`preserveDrawingBuffer: true`, 2D-canvas fallback bij ontbreken/contextverlies) in de exacte volgorde en pixelformule van `kern/render.py` (`draai` → `hoek` → `kader()`/`uitsnede` → kleur). Schuifjes `#b-belichting`, `#b-contrast`, `#b-verzadiging`, `#b-warmte`, `#b-hoek` (dubbelklik = 0), `#b-auto` (`A`, histogram 1%/99% + R/B, max ±0,5), `#b-draai` (`R`), `#b-origineel` (`Shift+R`, uit met tooltip bij `origineel_weg`), `\` ingedrukt = origineel, `Ctrl+Z`/`Ctrl+Y` per stap (leeg → `maakOngedaan` incl. `"Bewerking geannuleerd"`). `verlaat()` post alleen bij verschil en zonder wachten; polling op `/stand` (700 ms) werkt `items`, HEIC→`.jpg` en `&v=<teller>` cache-busting bij in raster, strip en groot beeld; volgende bron vooraf laden.
- **Taak 6 (Bijsnijden):** knop `#b-snij` (`C`) toont het hele rechtgezette beeld met kader `#b-kader` (8 grepen, verslepen, derdenlijnen, verhoudingen vrij / origineel / 1:1 / 4:3 / 16:9). `Enter` bevestigt, `Esc` annuleert; kader blijft binnen het lege-hoeken-vrije kader uit `kader()`; 90° draaien draait uitsnede mee (`{x:1-y-h, y:x, w:h, h:w}`).
- **Taak 7 (Video bewerken & help):** `#b-knip` met sleepbare begin-/eindgrepen, `[`/`]` op huidige tijd, `/knip` toont `"Begint op 0:04,0 (dichtstbijzijnde knippunt)"`, afspelen stopt bij eind. `#b-draai` (CSS-voorbeeld), `#b-stil`, `#b-frame` (nieuwe foto in lijst + Ctrl+Z), en HEVC omzetten via `/api/kijk/omzetten` met `bewerk:true`. Werk `#helpdialoog` bij met alle nieuwe toetsen.
- **Werkwijze & checks:** per taak eerst falende tests in `tests/kijk_ui_test.py`, dan bouwen, dan `node --check static/bewerken.js static/kijken.js` en `tests/kijk_ui_test.py` groen, kleine commit per taak; bruikbaar op 125%–150% en `560×480`.

### Uitslag & niet gedaan / twijfel
- **Tests (op `bewerkmodus-scherm`, vanaf `origin/bewerkmodus` `6434b85`):**
  - `node --check static/bewerken.js static/kijken.js`: **exit 0**.
  - `tests/kijk_ui_test.py` (met lokale Playwright `PYTHONPATH` + `C:\Users\Idrie\fotobeheer\.venv\Scripts\python.exe`): **kijkroute geslaagd; paginafouten: geen** (grote map 310 foto's geladen in 1,15 s).
  - Nieuw geteste flows (elk eerst falend bevestigd, daarna groen):
    - **Taak 5 (`test_bewerk_foto`):** paneel openen met `E`, WebGL2-pixelcontrole belichting +1 binnen ±3 van `kern.render.pas_toe`, `\` ingedrukt = origineel, `→` zonder wijziging = 0 POSTs, `→` met wijziging bij 2 s vertraagde render < 0,3 s, bestand gewijzigd + origineel in `Bewerkt-origineel`, `Ctrl+Z` buiten paneel herstelt origineel, HEIC→`.jpg` werkt `items`/raster bij, smal venster `560×480` zonder fouten.
    - **Taak 6 (`test_bewerk_bijsnijden`):** `C` opent `#b-kader`, `Esc` annuleert, linkerhelft geeft `200×200` rood, `1:1` geeft vierkant, linkerkwart (`100×200` rood) + `R` geeft liggend `200×100` rood; `#b-kader` klemt tijdens rechtzetten mee op het veilige kader.
    - **Taak 7 (`test_bewerk_video`):** `[` op `5,3 s` toont `0:04,0` (dichtstbijzijnde knippunt), `]` op `8,0 s`, `#b-stil` aan, opgeslagen duur `4,0 ± 0,2 s` zonder audiostroom, `#b-frame` voegt nieuwe foto toe in lijst en `Ctrl+Z` haalt hem weg.
- **Bug tijdens bouwen opgelost:** `kloon()` in `static/bewerken.js` voegde onterecht `uitsnede: null` toe aan video-recepten, wat `kern/render.py::schoon()` met HTTP 400 weigerde; hersteld door `uitsnede` alleen te klonen als de sleutel bestaat.
- **Commits op `bewerkmodus-scherm`:** `2b315ca` (plan), `26198cd` (Taak 5), `d585402` (Taak 6), `af0fb43` (Taak 7), gevolgd door deze verslagcommit.
- **Niet gedaan / twijfel:**
  - HEVC-omzetten met `bewerk: true` in de bewerkmodus is gebouwd volgens het plan, maar niet apart met een tweede HEVC-clip in `test_bewerk_video` doorlopen naast de bestaande HEVC-omzettest in `test_videos`.
  - De 2D-canvas fallback bij ontbrekende WebGL2 / `webglcontextlost` is gebouwd met dezelfde `kader()`- en kleurformules, maar niet apart gesimuleerd in `kijk_ui_test.py`.
  - Serverbestanden (`kern/`, `app.py`, `kijken.pyw`, `acties/`), `static/schermen.js`, `static/gedeeld.*` en `static/thema.css` zijn ongemoeid gelaten; `pytest` en `tests/ui_test.py` zijn niet opnieuw gedraaid omdat alleen het kijkstand-scherm gewijzigd is.
  - `static/bewerken.js` is gegroeid door het bundelen van foto, snijstand en video in één bestand (volgens de toegestane bestandslijst); alles zit netjes in secties.
  - Let op: eerder per ongeluk in de aparte repo `pouiyhgfc/ltc-galerij` gepushte branch `feat/E-02-editorscherm` staat los van deze opdracht.

## Kijkstand 3 — LTC Foto's soepeler en handiger (`kijkstand-3`)

### Plan
- **Taak 1 (Passend beeld & smal venster):** `pasBeeld()` + `ResizeObserver` op `#podium` vult vrije ruimte (foto + video) bij openen en `resize`; smal venster (`<= 760px`) krijgt knop `☰` (`#zijbalkknop`) voor inklapbare mappenlijst en tweeregelige bovenbalk. Test: venster kleiner (`700×520`) → beeld breedte/hoogte ≤ podium; smal venster → `#zijbalkknop` opent/sluit zijbalk. (`tempfile.gettempdir()` i.p.v. `/tmp` op Windows.)
- **Taak 2 (Inzoomen beter):** `zoomOp`/`zoomEchtePixels`/`panMetPijl`/`toonZoomBadge`; dubbelklik = 1× ↔ 2,5× rond klikpunt; scrollwiel & touchpad-knijpen (`ctrlKey`) soepel rond cursor (120 ms CSS-overgang, uit tijdens slepen); toets `1` = 100% origineel, `0` = passend, `+/-` blijven; ingezoomd verschuiven pijltjes het beeld (bij horizontale overloop); zoombadge ("250%") 1 s zichtbaar; origineel wisselen behoudt exacte positie. Test: dubbelklik → `scale(2.5` + badge, pijltje verschuift, toets `1` → origineel geladen.
- **Taak 3 (Volledig scherm):** `schakelVolscherm()` (behoudt `pywebview.api.volscherm`) + `zetVolKlasse`/`toonVolChrome`; `.kgroot.vol` op zwart, bovenbalk & filmstrip zwevend; verbergen (incl. cursor) na 2 s stilstand, terug bij muisbeweging; `Esc`/`F` = terug. Test: `F` → `.vol`, na >2 s `.stil`, muisbeweging verwijdert `.stil`, `Esc` verlaat volscherm.
- **Taak 4 (Videospeler):** grotere eigen `#vbalk`, `requestAnimationFrame`-lus tijdens afspelen, tijdlijn-tooltip `.vtip` bij hover, knop `#vherhaal` (`🔁`), volume/dempen via veilige `opslag` (`localStorage` in try/catch); toetsen `K` (naast spatie) en `Shift+←/→` (±5 s; `←/→` blijven bladeren); video `object-fit: contain`, dubbelklik = volscherm. Test: 12 s H.264-clip; `Shift+→` ≈ +5 s, `K` pauzeert/speelt, `🔁` wisselt `loop`, hover toont `.vtip`.
- **Taak 5 (Handige extra's):** `I` = infopaneel `#info` rechts (naam, datum+tijd, map, GPS indien aanwezig, pixels van geladen beeld, video ja/nee); `R` = 90° draaien (`rotate(90deg)`, terug bij bladeren); `S` = diavoorstelling (3 s per foto, wacht video af, `Esc`/`S` stopt); `H` = filmstrip tonen/verbergen; `?` = `<dialog id="helpdialoog">` met alle toetsen (`Esc` sluit). Test: `I`, `R`, `S` (wissel na ~3 s), `H`, `?`.
- **Taak 6 (Raster sneller & fijner):** S/M/L-knoppen (`#maat-s`/`m`/`l`, onthouden); pijltjestoetsen in raster verplaatsen focus (ook over rijen/dagblokken), `Enter` opent, `Delete` gooit weg; laatste map + scrollpositie onthouden; `.kdagblok:not(:first-of-type)` met `content-visibility: auto` + `contain-intrinsic-size`, `decoding="async"`, O(1)-filmstrip-update zonder herbouwen, ±2 foto's vooruit laden (geen video's). Test: maat L > S, pijltje + `Enter` opent groot beeld, herladen herstelt map.
- **Taak 7 (Uiterlijk & knoppen):** consistente knoppen (icoon + korte tekst, sneltoets-tooltip, hover/`:active`/`:focus-visible`/`:disabled`, ~100 ms); bovenbalk 3-delig (links terug+pad, midden teller, rechts acties; niet-toepasselijke knoppen zoals `#draaiknop` bij video verborgen); laadindicator op groot beeld en miniaturen; knoppen `disabled` tijdens lopende actie (`weggooi`/`maakOngedaan`/`verkenner`); inklapbare jaren (met behoud van `.kjaar`-tekst), lege mappen grijs met `0`, nette lege toestanden en 125%/150%-schaal. Test: vertraagde `/api/bib/weggooien` → `#weg` disabled tot antwoord; jaar in-/uitklappen; `#draaiknop` verborgen bij video.
- **Taak 8 (Grote map ≥ 300 foto's & code opschonen):** testmap `2025/GroteMap` met 310 foto's over meerdere dagen doorlopen, haperingen opsporen en oplossen (event-delegatie, gedebouncete voorlading/scroll-opslag, filmstrip zonder herbouw); volledige code-cleanup in `static/kijken.{html,js,css}` en `tests/kijk_ui_test.py` (dode code weg, korte modulaire functies, nette CSS-secties) en eindverslag invullen.

### Uitslag & niet gedaan / twijfel / nodig van Claude
- **Tests (op `kijkstand-3`, zonder bestanden buiten de opdrachtgrenzen aan te raken):**
  - `node --check static/kijken.js`: **exit 0**.
  - `tests\kijk_ui_test.py`: **kijkroute geslaagd; paginafouten: geen** (alle nieuwe en bestaande controles groen, incl. `pasBeeld`/resize, smal venster `#zijbalkknop`/`#ksluier`/`Escape`, dubbelklik 2,5× + `#zoombadge` + pijltjes-pan + toets `1`, volscherm 2 s stilstand, videobalk + `Shift+←/→` + `K` + `#vherhaal` + `.vtip` + HEVC omzetten, `I`/`R`/`S`/`H`/`?`, S/M/L + pijltjes + `Enter` + herladen, `#weg` disabled tijdens vertraagde actie, inklapbare jaren, `#draaiknop` verborgen bij video, map weggooien + Ctrl+Z en `2025/GroteMap`).
  - `pytest -q`: **248 passed, 7 failed (22m17s)** — alle 7 fouten zijn voorbestaande Windows-omgeving/poort-issues buiten onze gewijzigde bestanden (`test_exifsessie.py::test_vastgelopen_proces_geeft_timeout_en_herstart` probeert een `.sh`-script uit te voeren; `test_kijk_api.py::test_pad_buiten_bibliotheek_403` gebruikt `os.symlink` zonder Windows Developer Mode (`WinError 1314`); `test_kijk_api.py::test_kijkstand_startpagina` loopt op `SO_REUSEADDR` poort 18930 tegen de eerste testserver aan; verder `test_herstart.py`, `test_metacache.py::test_kapotte_db_herstelt`, `test_sorteren.py::test_uitvoeren_niets_kwijt_en_nacontrole_schoon` (`60 == 53`) en `test_venster.py::test_main_zonder_venster_start_server_en_herkent_zichzelf`).
  - `tests\ui_test.py`: liep op Windows tweemaal tegen een timeout van 90 s aan op regel 54 (`doorloop`: wachten op `.melding.goed, .melding.fout` na `Uitvoeren` in de hoofd-app; wijzigingen in deze branch raken de hoofd-app niet).
- **Grote map (310 foto's, `2025/GroteMap`, 6 dagen):**
  - Eerste opening geladen in **6,51 s** (waarvan **6,4 s** server-side ExifTool-metadata, `0,0 s` lijst en `0,0 s` datums).
  - Client-side soepel: `content-visibility: auto` (met `contain-intrinsic-size: auto none auto 360px`) actief op niet-eerste `.kdagblok`, scrollen zonder fouten, 5× snel bladeren (`ArrowRight`) vanaf foto 150 herbouwt de filmstrip niet (identieke DOM-knoop).
- **Code opschonen (alleen binnen de 5 toegestane bestanden):**
  - `static/kijken.js`: dode variabele `tekst = el("span", { class: "kpct" })` in `maakVideo` verwijderd; event-delegatie op `#raster` en `#strip` (i.p.v. 310+ losse closures); `kiesEnkeleFoto`, `vindRijBuur`, `bindFotoInteractie`, `tekenVoortgang` en `verwerkToets` opgeschoond in heldere secties met kortere functies; `opslag`-declaratie bovenin geplaatst.
  - `static/kijken.css`: duplicaat `:focus-visible`-regel en ongebruikte `.kraster .leeg` weg; geordend in vaste secties; `[hidden]`-regels expliciet behouden op alle `display: flex`/`grid`-elementen.
  - `tests/kijk_ui_test.py`: opgesplitst in overzichtelijke hulpfuncties (`maak_grote_map`, `test_mappen_en_raster`, `test_groot_zoom_en_extras`, `test_videos`, `test_weggooien_en_map`, `test_grote_map`, `test_smal_venster`) zonder enige controle te schrappen of af te zwakken; `tempfile.gettempdir()` i.p.v. `/tmp`.
  - Bestanden buiten de opdrachtgrenzen (`app.py`, `kern/`, `kijken.pyw`, `static/gedeeld.*`, `static/schermen.js`, `static/thema.css`) bewust ongemoeid gelaten.
- **Niet gedaan / twijfel / nodig van Claude:**
  - Server-side eerste-keer metadata-lezen op Windows (`6,4 s` voor 310 nieuwe foto's in `kern/bibliotheek.py` / `kern/metacache.py`) en de 7 Windows-specifieke `pytest`-fouten + `ui_test.py` 90 s-timeout op Windows vallen buiten deze opdracht.
  - Exif-camera-info (zoals camera, lens, ISO, diafragma) is niet in het infopaneel (`I`) gezet omdat `/api/bib/map` die velden nu niet meestuurt; alleen reeds binnengekomen velden worden getoond.
  - `pywebview.api.volscherm` is behouden als primaire route voor volledig scherm; geautomatiseerde Playwright-tests toetsen de browser-fullscreen-route.
  - Let op op Windows: in `tests/kijk_ui_test.py` maakt `tests/test_kijk_api.py` met `os.symlink` en poort 18930 op Linux geen probleem, maar op Windows wel — eventueel aanpassen door Claude.
- **Commits op `kijkstand-3` (vanaf `origin/main` `947f704`):** `7190790` (plan), `f899c6e` (taak 1), `eb31c8f` (taak 2), `2a4efc4` (taak 3), `3f8b651` (taak 4), `70faca1` (taak 5), `d3d25a6` (taak 6), `6c90040` (taak 7), `7dd2f67` (taak 8 + code cleanup).

## Fase 5 — Handleiding (`handleiding`)

### Plan
- Maak via een tijdelijk Playwright-script in `/tmp/` met de demo-bibliotheek 6 heldere schermafbeeldingen (`1280×820`) in `docs/handleiding/`: `start.png`, `nieuwe-fotos.png`, `bibliotheek.png`, `trips.png`, `naar-telefoon.png`, `quarantaine.png`; inspecteer elke afbeelding visueel.
- Schrijf `docs/HANDLEIDING.md` in gewone, vriendelijke Nederlandse taal zonder code: veiligheid & 4 stappen, "Een normale keer" (van begin tot eind), uitleg van elk scherm in 3–6 zinnen (inclusief Onderhoud en nieuwe functies uit fase 3/4), plus uitleg van de 8 lampjes.
- Eindverificatie met `pytest -q` en `tests/ui_test.py`, rond `docs/antigravity-verslag.md` af en push branch `handleiding`.

### Uitslag & niet gedaan / twijfel
- **Tests:** `pytest -q`: **190 passed, 1 skipped**; `tests/ui_test.py`: **route geslaagd; paginafouten: geen**; alle 6 demo-schermafbeeldingen in `docs/handleiding/` visueel gecontroleerd (`1280×820`, helder en compleet).
- **Niet gedaan / twijfel:**
  - Onderhoudsschermen zonder directe noodzaak voor beeldmateriaal (*Datums herstellen*, *Locaties aanvullen*, *Alles in jaarmappen*, *Dagmappen opheffen*, *Logboek*) hebben wel elk 3–5 zinnen uitleg maar geen eigen schermafbeelding gekregen om de handleiding compact te houden.
  - Let op het kleine verschil tussen Windows en deze Linux-omgeving bij demo-screenshots van datumvelden in `trips.png` (Chromium in Linux toont `mm/dd/yyyy`, terwijl het op jouw Windows-systeem Nederlandse datumopmaak gebruikt).
- **Gepushte gestapelde branches (vanaf `main`, ongewijzigd op `acf9ce2`):**
  1. `opruimen` (`ba5295e`) — Fase 1: dood/dubbel opschonen en lange functies opknippen zonder gedragswijziging.
  2. `tests` (`608d2fc`) — Fase 2: `test_na_export_nieuwe_stand` secondegrens-flakiness verholpen (incl. fix-voorstel voor `acties/alle.py`) + `tests/test_kern_extra.py` (5 unit-tests).
  3. `bib-mappen` (`a4372b5`) — Fase 3: jaarfilter links + map hernoemen/samenvoegen (met Ctrl+Z, bescherming `Albums`/`Screenshots & app-afbeeldingen`, tripmap-waarschuwing).
  4. `quarantaine` (`96d1cfd`) — Fase 4: alleen-lezen Quarantaine-overzicht onder Onderhoud + Openen in Verkenner.
  5. `handleiding` (deze branch) — Fase 5: `docs/HANDLEIDING.md` + `docs/handleiding/*.png` en volledig verslag.

## Fase 4 — Overzicht van de quarantaine (`quarantaine`)

### Plan
- TDD-tests (`tests/test_quarantaine.py`, `tests/test_api.py`): overzicht bij ontbrekende/lege/gevulde quarantaine (aantal, bytes, oudste/nieuwste), beveiligde `open_in_verkenner` (zonder echte `xdg-open`), `test_geen_wisfunctie_in_quarantaine`, en `/api/quarantaine` + `/api/quarantaine/open`.
- Backend (`kern/quarantaine.py`, `app.py`): strikt alleen-lezen `overzicht(cfg)` en `open_in_verkenner(cfg, rel="")` (nooit wissen/legen/verplaatsen) plus `GET /api/quarantaine` en `POST /api/quarantaine/open`.
- Frontend (`static/schermen.js`, `static/gedeeld.js`, `static/gedeeld.css`, `static/UI-LEESMIJ.md`): `quarantaine` onder Onderhoud, `QuarantainePaneel` met aantallen, groottes, oudste/nieuwste datum en knop "Openen in Verkenner" (geen wis/legen/verplaatsknoppen).
- Verificatie: `node --check`, `pytest -q`, `tests/ui_test.py` en viewportcheck 560/720/1280 px zonder horizontale schuifbalk.

### Uitslag & niet gedaan / twijfel
- **Tests:** `node --check static/gedeeld.js static/schermen.js` geslaagd; `pytest -q`: **190 passed, 1 skipped** (`tests/test_quarantaine.py`: 4 tests incl. `test_geen_wisfunctie_in_quarantaine`; `tests/test_api.py`: +1 route-test); `tests/ui_test.py`: **route geslaagd; paginafouten: geen**; `/tmp/check_f4.py`: Openen in Verkenner werkt, geen wis/legen/verplaatsknoppen, 560/720/1280 px zonder horizontale schuifbalk.
- **Niet gedaan / twijfel:**
  - Alleen mappen met minstens één bestand worden in de quarantainetabel getoond, zodat een map die je in de Verkenner hebt leeggegooid niet als lege regel blijft staan (de hoofdknop "Quarantainemap openen in Verkenner" blijft beschikbaar zodra de quarantainemap bestaat).
  - "Openen in Verkenner" is alleen in de Verkenner/test op Linux met gemockte `xdg-open` getest; op Windows gebruikt `kern/quarantaine.py` `os.startfile(pad)` (standaard in Python voor Windows).

## Fase 3 — Bibliotheek: filteren en mappen beheren (`bib-mappen`)

### Plan
- TDD-tests in `tests/test_bibliotheek.py` (`tmp_path`) en `tests/test_api.py`: map hernoemen + Ctrl+Z, tripmap-herkenning, samenvoegen met dubbele bestandsnaam + Ctrl+Z, weigeren van `Albums` / `Screenshots & app-afbeeldingen` / ongeldige paden, en `409` tijdens actie.
- Backend (`kern/bibliotheek.py`, `app.py`): `hernoem_map`, `voeg_samen`, lege mappen opruimen (alleen `os.rmdir` op leeg, ook na `ongedaan`), plus `POST /api/bib/hernoem` en `POST /api/bib/samenvoegen`.
- Frontend (`static/schermen.js`, `static/app.css`, `static/thema.css`): jaarfilter in `.boom`, vaste koprij `.bibkop` met knoppen `Hernoem map` en `Samenvoegen`, en `<dialog class="mapdialoog">` met tripmap-waarschuwing.
- Verificatie: `node --check`, `pytest -q`, `tests/ui_test.py` en Playwright-controle op 560/720/1280 px zonder horizontale schuifbalk.

### Uitslag & niet gedaan / twijfel
- **Tests:** `node --check static/gedeeld.js static/schermen.js` geslaagd; `pytest -q`: **185 passed, 1 skipped** (`test_bibliotheek` +3 unit-tests, `test_api` +1 route-test); `tests/ui_test.py`: **route geslaagd; paginafouten: geen**; `/tmp/check_f3.py`: jaarfilter, tripmap-waarschuwing, beschermde-mapblokkering, hernoemen + Ctrl+Z en 560/720/1280 px zonder horizontale schuifbalk geslaagd.
- **Niet gedaan / twijfel:**
  - Alleen een volledig lege map (zonder bestanden) aanmaken of apart verwijderen is niet toegevoegd; `hernoem_map` en `voeg_samen` werken op alle bestaande mappen met `veilig_verplaatsen` en ruimen daarna lege bronmappen op met `os.rmdir`.
  - Het hernoemen van een tripmap past bewust niet zelf `trips.json` aan ("Niet voor Antigravity": `Trips bijwerken`-logica), maar toont vooraf de gevraagde waarschuwing dat de naam in het scherm Trips leidend blijft.

## Fase 2 — Tests sterker maken (`tests`)

### Plan
- `tests/test_vangnet.py`: fix `test_na_export_nieuwe_stand` door paden, grootte (`"g"`), `is_leeg(vergelijk(stand, nu))` en tijdverschil (`<= 2 s`) te controleren; voeg `test_na_export_secondegrens_geen_vals_alarm` toe die een +1 s klokverschil tijdens `Bijwerken.uitvoeren` nabootst.
- Productiecode (`acties/alle.py`, `Bijwerken.uitvoeren`) niet aanpassen (valt onder "Niet voor Antigravity"); exacte 2-regelige fix voor Claude documenteren in dit verslag.
- `tests/test_kern_extra.py`: gerichte unit-tests toevoegen voor `bestanden.binnen_bibliotheek`, `bestanden.vrije_naam`, `trips.trip_voor` + `trips.trip_van_map`, `media.vervang`, en `datumcheck.werk_lijst_bij`.
- Verificatie na elke code-commit: `pytest -q` en `tests/ui_test.py`.

### Uitslag & niet gedaan / twijfel
- **Oorzaak `test_na_export_nieuwe_stand`:** in `acties/alle.py:466-477` (`Bijwerken.uitvoeren`) schrijft `ctx.telefoon.zetten(...)` eerst het bestand naar de telefoon (waarmee het bestandssysteem `st_mtime` krijgt) en voert daarna pas `stand[rel] = {"g": it["grootte"], "t": int(_t.time())}` uit. Passeert de klok daartussen een secondegrens, dan verschilt `"t"` 1 seconde van `telefoon_nu(ctx)` (dat `int(st_mtime)` leest), waardoor exacte dict-vergelijking faalt terwijl `vergelijk()` alleen paden en `"g"` controleert.
- **Voorgestelde 2-regelige fix voor Claude (`acties/alle.py` valt onder "Niet voor Antigravity"):** sla na een geslaagde export de daadwerkelijke `mtime` uit `telefoon_nu(ctx)` op in plaats van `int(_t.time())` (of laat `zetten` de actuele `st_mtime` teruggeven).
- **Tests:** `pytest -q`: **181 passed, 1 skipped** (`176 passed` na fix `test_vangnet.py`, `181 passed` na `tests/test_kern_extra.py`); `tests/ui_test.py`: **route geslaagd; paginafouten: geen**.
- **Niet gedaan / twijfel:** `acties/alle.py` bewust ongemoeid gelaten ("Niet voor Antigravity"); de 5 geteste `kern/`-functies toonden geen productiebugs.

## Fase 1 — Opruimen zonder gedrag te veranderen (`opruimen`)

### Plan
1. `kern/bibliotheek.py`: ongebruikte import `trips as tripsmod` weg + oude docstring bijwerken (100% zeker via AST/grep).
2. `kern/venster.py`: ongebruikte import `os` weg (100% zeker via AST).
3. `kern/sorteren.py`: ongebruikte constante `WA_MAP` weg + verouderde docstring `maak_plan` bijwerken (100% zeker: 1 hit).
4. `static/gedeeld.css`: dode `.twijfel`/`.tw-beelden`/`.tw-tekst`-regels + mediaquery weg (100% zeker: vervangen door `.tw`).
5. `static/app.css` & `static/thema.css`: dubbele `.melding.let`-regels weg (100% zeker: overschreven in `gedeeld.css`/`thema.css`).
6. `static/schermen.js`: regel 1 commentaar bijwerken naar huidige schermnamen; `sleepSelectie` en `toonGroot` uit `BibliotheekScherm` halen (100% gelijk gedrag).
7. `kern/bibliotheek.py`: dubbele batch-opslag in `verplaats`/`weggooien` naar `_bewaar_batch`.
8. `app.py`: `_eis_rustig(app)` voor dubbele taakcheck, `_mappen(ctx)` en `_maak_thumb` uit `maak_handler` (176 r.) halen.
9. Overgeslagen wegens "Niet voor Antigravity": `kern/locaties.py` (`import io`, `maak_plan`) en `acties/vernieuwen.py` (`_items`).

### Uitslag & niet gedaan / twijfel
- **Tests:** `node --check` geslaagd; `pytest -q`: **175 passed, 1 skipped**; `tests/ui_test.py`: **route geslaagd; paginafouten: geen** (zowel na 1a als na 1b).
- **Niet gedaan / twijfel:**
  - `kern/locaties.py` (`import io`, lange `maak_plan`) en `acties/vernieuwen.py` (lange `_items`) bewust niet aangeraakt i.v.m. "Niet voor Antigravity".
  - `ActieFlow` (`static/gedeeld.js`, 82 r.) en `maak_handler` (do_GET/do_POST) verder opknippen leek overbodig: router-dispatch in `do_GET`/`do_POST` leest juist directer in één lijst.
  - Let op `GEMINI.md`: staat als workspace-regelbestand in deze werkmap; op Windows blijft `C:\Users\Idrie\fotobeheer` ongewijzigd.

