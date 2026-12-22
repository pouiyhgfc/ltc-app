# Bewerkmodus LTC Foto's Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** In LTC Foto's met toets E foto's en video's snel bewerken, waarbij → nooit wacht en alles terug te draaien is.

**Architecture:** De browser tekent het voorbeeld (WebGL2) en stuurt alleen een recept (getallen). `kern/bewerken.py` rendert op de achtergrond altijd vanaf het origineel en vervangt het bestand pas als de vorige versie als gecontroleerde kopie in de quarantaine staat. Een versielijst per foto koppelt de inhoud (grootte + sha256) aan het recept, dus verplaatsen, hernoemen en Ctrl+Z blijven kloppen.

**Tech Stack:** Python 3.11, Pillow, NumPy, pillow-heif, ExifTool, ffmpeg (imageio-ffmpeg), vanilla JS, WebGL2. Tests: pytest, Playwright.

**Spec:** `docs/onderzoek-editormodus-verslag.md`, vooral hoofdstuk 9 (keuzes van Idries). Waar dit plan afwijkt, staat dat onder "Afwijkingen".

## Global Constraints
- Nooit wissen, nooit overschrijven: eerst `veilig_kopieren` van de huidige versie naar de quarantaine, dan pas vervangen (`<naam>.ltcbewerk.part` -> `media.vervang`). Alleen eigen tijdelijke bestanden in `<werkmap>/bewerkingen/tmp` mogen weg.
- Quarantainemappen: `Bewerkt-origineel/<rel>`, `Bewerkt-tussenversie/<rel>`, `Ongedaan bewerkt/<rel>`.
- Datum, tijd, GPS en mtime blijven gelijk. JPEG quality 92. HEIC/HEIF wordt `.jpg`.
- Elke nieuwe versie heeft een grootte die verschilt van alle eerdere versies (Naar telefoon kijkt naar naam + grootte).
- Bewerkbaar: `.jpg .jpeg .png .webp .heic .heif` en `.mp4 .mov`. Andere media: melding "Dit type kun je niet bewerken".
- Geen wijzigingen aan `acties/`. Tests alleen met eigen bestanden, nooit `data*/`, `config*.json`, `trips*.json` of de echte bibliotheek.
- Teksten op het scherm in eenvoudig Nederlands. Tests nooit afzwakken.

## Afwijkingen van het verslag
1. **Video rechtsom draaien is `-display_rotation -90`** (nagemeten); het verslag had `90`, dat draait linksom. Bestaande draaiing erbij optellen.
2. **Versielijst in plaats van recept per pad.** Met een recept per pad krijgt een andere foto die later op die plek komt het verkeerde origineel.
3. **Eigen bijsnijdkader in plaats van Cropper.js.** Cropper werkt op een `<img>` en niet op ons WebGL-beeld.
4. **De vorige versie wordt gekopieerd, niet verplaatst.** Zo is er geen moment waarop de foto ontbreekt.

## Review Focus
- Foto verplaatst of via Gegevens aanpassen gewijzigd na een bewerking: recept en origineel blijven gekoppeld, de nieuwe datum blijft bij opnieuw bewerken (Taak 1, 3).
- Foto weggegooid of verplaatst terwijl opslaan loopt: het bestand komt niet terug op de oude plek (Taak 3).
- Display P3-foto, EXIF-gespiegelde foto, PNG met transparantie: kleuren en stand kloppen (Taak 2).
- Quarantaine geleegd: bewerken kan nog, "Terug naar origineel" staat uit met uitleg (Taak 3, 5).
- Venster gesloten vlak na een bewerking: de wachtrij wordt afgemaakt (Taak 4).

---

### Task 1: Versielijst (door Claude zelf)

**Files:** Create `kern/bewerken.py`, `tests/test_bewerken.py`; Modify `kern/media.py` (`schrijf_tags`)

**Interfaces — Produces:**
- `NEUTRAAL_FOTO = {"draai":0,"hoek":0.0,"uitsnede":None,"belichting":0.0,"contrast":0.0,"verzadiging":0.0,"warmte":0.0}`; `NEUTRAAL_VIDEO = {"draai":0,"van":None,"tot":None,"stil":False}`
- `schoon(recept: dict, video: bool) -> dict`: vult aan en begrenst; onbekende sleutel of niet-getal geeft `ValueError`. Grenzen: draai 0/90/180/270, hoek -45..45, belichting -2..2, overige -1..1, uitsnede `{x,y,w,h}` binnen 0..1 met w,h >= 0.02, van < tot.
- `registreer(cfg) -> None`: onthoudt de werkmap voor de haak.
- `zoek(cfg, pad) -> dict | None`: `{"id","recept","origineel": pad|None,"meta": bool,"groottes": [int]}`. Eerst op grootte, dan bevestigen met `media.sha`.
- `voeg_versie_toe(cfg, id, pad, recept, meta=False) -> None`; `nieuw(cfg, origineel_kopie, bron_pad) -> id`
- `media.VOOR_SCHRIJVEN: list`: `haak(pad) -> callable | None`; `schrijf_tags` roept de callable aan na geslaagd schrijven.

**Formaat** `<werkmap>/bewerkingen/<id>.json`: `{"id","origineel":"Bewerkt-origineel/<rel>","sha","versies":[{"grootte","sha","recept","meta"}]}`; versie 0 is het origineel met recept `null`.

- [ ] **Step 1: Falende tests**
  - `test_schoon_begrenst`: `schoon({"belichting":9},False)["belichting"] == 2`; `schoon({"x":1},False)` geeft ValueError.
  - `test_zoek_volgt_verplaatste_foto`: versie toevoegen, bestand naar andere map en naam, `zoek(...)["recept"]` gelijk.
  - `test_ander_bestand_op_zelfde_plek`: andere foto op hetzelfde pad -> `zoek(...) is None`.
  - `test_metadata_schrijven_houdt_recept`: `media.schrijf_metadata(..., datum=...)` -> `zoek` geeft hetzelfde recept en `meta is True`.
  - `test_origineel_weg`: kopie weg -> `zoek(...)["origineel"] is None`.
- [ ] **Step 2:** `python3 -m pytest tests/test_bewerken.py -q` -> FAIL (module ontbreekt)
- [ ] **Step 3:** Implementeren; index `grootte -> [(id, versienummer)]` opnieuw lezen als de map-mtime wijzigt; alles onder één `RLock`.
- [ ] **Step 4:** Zelfde commando -> PASS; `python3 -m pytest tests/test_metadata.py -q` -> PASS
- [ ] **Step 5:** Commit `Bewerkmodus: versielijst per foto`

### Task 2: Renderen (door Claude zelf)

**Files:** Modify `kern/bewerken.py`, `vereisten.txt` (+`numpy`); Test `tests/test_bewerken.py`

**Interfaces — Produces:**
- `pas_toe(arr: np.ndarray, r: dict) -> np.ndarray` (uint8 RGB in en uit), in deze volgorde: `rgb*=2**belichting`; `r*=1+0.18w; b*=1-0.18w`; `(rgb-0.5)*(1+c)+0.5`; `mix(lum, rgb, 1+s)` met lum 0.2126/0.7152/0.0722; pas aan het eind clamp en `round`. In stroken van 512 rijen, zodat 200 MP past.
- `kader(b, h, r) -> (x, y, w, h)`: pixels in het gedraaide beeld. Zonder uitsnede en met hoek a: het gecentreerde kader met schaal `1/(cos|a| + max(b/h, h/b)*sin|a|)`.
- `render_foto(bron, doel, r) -> None`: exif_transpose -> naar sRGB (ImageCms) -> draai rechtsom -> hoek (BICUBIC, beeldmaat gelijk, positief = rechtsom) -> kader -> `pas_toe` -> opslaan. PNG en WebP houden hun type en alfakanaal.
- `knippunt(pad, sec) -> float`: `ffmpeg -ss S -copyts -i pad -map 0:v:0 -c copy -frames:v 1 -f framecrc -`; derde kolom (pts) x `#tb`.
- `render_video(bron, doel, r) -> None`: `-c copy`, `-map 0:v:0 -map 0:a?` (stil: zonder audio), `-avoid_negative_ts make_zero`, `-map_metadata 0`, bij HEVC `-tag:v hvc1`, draaiing = bestaande rotatie - draai.
- `werk_af(cfg, doel, huidig, r, groottes) -> None`: ExifTool `-tagsFromFile huidig -all:all`, daarna pas Orientation; bij gerenderde foto's weg: EXIF-miniatuur, `XMP-GCamera`, `XMP-GContainer`, `XMP-hdrgm`. Video ook `QuickTime:CreateDate`, `Keys:CreationDate`, `Keys:GPSCoordinates`, `UserData:GPSCoordinates`. Grootte al gebruikt: `-XMP-dc:Source=ltc` + n keer `x` tot hij uniek is. Tot slot `os.utime` van huidig.

**Alleen draaien bij JPEG** = kopie van het origineel met Orientation in stappen van 90 graden: `1>6>3>8>1` en `2>7>4>5>2`.

- [ ] **Step 1: Falende tests**
  - `test_pixelformule`: grijs 100 met belichting 1 -> 200; alles neutraal -> identiek.
  - `test_jpeg_draaien_verliesvrij`: pixels vóór exif_transpose identiek; na transpose staat linksboven rechtsboven; ook met beginstand 5 (gespiegeld).
  - `test_draaien_geeft_andere_grootte`: vier keer draaien -> vier verschillende groottes, ook anders dan het origineel.
  - `test_datum_gps_mtime_blijven` voor jpg, heic->jpg, png en mp4 (via `media.exif`).
  - `test_niet_dubbel_gedraaid`: bron Orientation 6 + belichting -> Orientation 1 en juiste maat.
  - `test_p3_naar_srgb`: P3-rood wijkt na render hoogstens 3 af van de ImageCms-omzetting.
  - `test_png_houdt_alfa`; `test_rechtzetten_geen_zwarte_hoeken`: wit vlak met hoek 10 -> hoekpixels wit.
  - `test_video_rechtsom`: links rood, rechts blauw, draai 90 -> bovenkant rood; daarna vanaf een bron die al 90 staat -> totaal 180.
  - `test_knippunt`: sleutelbeeld elke 2 s -> `knippunt(p, 5.3) == 4.0`; `test_video_stil`: geen audiostroom.
- [ ] **Step 2:** `python3 -m pytest tests/test_bewerken.py -q` -> FAIL
- [ ] **Step 3:** Implementeren; ffmpeg via `kijken._exe` en `kijken._vlaggen`
- [ ] **Step 4:** Zelfde commando -> PASS
- [ ] **Step 5:** Commit `Bewerkmodus: renderen van foto en video`

### Task 3: Veilig opslaan en terugzetten (door Claude zelf)

**Files:** Modify `kern/bewerken.py`, `kern/bibliotheek.py` (`ongedaan`, slot rond batches), `kern/quarantaine.py` (opmerking bij `Bewerkt-origineel`); Test `tests/test_bewerken.py`, `tests/test_vangnet.py`

**Interfaces — Produces:**
- `opslaan(cfg, pad, recept, log) -> {"pad": nieuw_pad}`; neutraal recept = `herstel`
- `herstel(cfg, pad, log) -> {"pad"}`: de bytes van het origineel; is `meta` waar, dan de datum en GPS van nu erin.
- `frame(cfg, pad, sec, log) -> {"pad"}`: `<naam> (beeld 0m15s).jpg` met datum van de video + sec en GPS. Batch `{"van": <q>/Ongedaan bewerkt/<rel>/naam, "naar": pad}`, zodat de gewone Ctrl+Z hem weghaalt.
- `zet_terug(cfg, st, log) -> bool`: voor batchregel `{"soort":"bewerk","pad","kopie","terug"}`; `pad` naar `Ongedaan bewerkt`, kopie van `kopie` op `terug`. Doet niets als `pad` of `kopie` ontbreekt of `terug` door een ander bestand bezet is.
- `bibliotheek.SLOT: RLock`, rond `_bewaar_batch`, `ongedaan`, `weggooien`, `verplaats`

**Volgorde in `opslaan`:** vingerafdruk van het bestand -> renderen in tmp -> `werk_af` -> SLOT pakken -> vingerafdruk nog gelijk, anders stoppen met "Foto is ondertussen veranderd of verplaatst" -> huidige versie kopiëren naar de quarantaine -> `.ltcbewerk.part` naast de foto, grootte controleren -> `media.vervang` -> versie + batch bewaren -> `NA_SCHRIJVEN`. Bij HEIC: de `.jpg` op een `vrije_naam` zetten, daarna de `.heic` met `veilig_verplaatsen` naar de quarantaine.

- [ ] **Step 1: Falende tests**
  - `test_opslaan_en_ctrl_z`: sha na `ongedaan` gelijk aan het origineel, `zoek(...)["recept"]` leeg.
  - `test_twee_keer_bewerken_vanaf_origineel`: belichting +1, daarna 0.0 met contrast 0.1 -> gelijk aan een render direct vanaf het origineel; één Ctrl+Z geeft versie 1 met recept 1.
  - `test_herstel_na_datumwijziging`: pixels van het origineel, nieuwe datum blijft.
  - `test_heic_wordt_jpg_en_terug`: bestaande `a.jpg` onaangeroerd, resultaat `a (2).jpg`, Ctrl+Z geeft `a.heic` met dezelfde sha.
  - `test_weggegooid_tijdens_opslaan`: `werk_af` gemonkeypatcht om de foto weg te gooien -> foutmelding, oude plek leeg.
  - `test_vervangen_mislukt`: `media.vervang` -> False -> origineel ongewijzigd, geen versie en geen batch erbij.
  - `test_frame_en_ctrl_z`; `test_quarantaine_geleegd`: `opslaan` lukt vanaf de huidige versie.
  - In `test_vangnet.py`, `test_naar_telefoon_na_bewerken`: `Bijwerken`-proef met de nep-adb -> na draaien `gewijzigd` met `oud_bekend is True`; na HEIC->JPG `.jpg` nieuw en `.heic` verwijderen op telefoon.
- [ ] **Step 2:** `python3 -m pytest tests/test_bewerken.py tests/test_vangnet.py -q` -> FAIL
- [ ] **Step 3:** Implementeren
- [ ] **Step 4:** `python3 -m pytest -q` -> alles PASS
- [ ] **Step 5:** Commit `Bewerkmodus: veilig opslaan, Ctrl+Z en terug naar origineel`

### Task 4: Wachtrij en routes (door Claude zelf)

**Files:** Modify `kern/bewerken.py`, `app.py`, `kijken.pyw`; Test `tests/test_kijk_api.py`, `tests/test_venster.py`

**Interfaces — Produces (gebruikt door Taak 5 t/m 7):**
- Python: `zet_in_rij(cfg, pad, recept, log)`, `annuleer(pad)`, `stand() -> dict`, `wacht_klaar(sec) -> bool`. Eén werkthread met `media.sessie`; per foto telt alleen het nieuwste recept.
- `GET /api/kijk/bewerk/recept?pad=` -> `{"soort":"foto"|"video","recept","kan_terug":bool}`; niet-bewerkbaar -> 400 met `{"fout"}`
- `GET /api/kijk/bewerk/bron?pad=` -> JPEG, max 1600 px, sRGB, vanaf het origineel, rechtop; cache in `<werkmap>/kijken/`. Video: het originele bestand via `_stream`.
- `GET /api/kijk/bewerk/knip?pad=&t=` -> `{"t": float}`
- `GET /api/kijk/bewerk/stand` -> `{"wacht": int, "klaar": [{"nr","oud","pad"}], "fouten": [{"nr","pad","fout"}]}` (laatste 50, oplopend `nr`); vraagt geen `pad`
- `POST /api/kijk/bewerk/opslaan {pad, recept}` -> `{"ok":true}` direct; `POST .../herstel {pad}` en `POST .../frame {pad, t}` -> `{"pad"}`
- `/api/bib/ongedaan`: staat er iets in de rij, dan vervalt het nieuwste wachtende item en is het antwoord `{"teruggezet":0,"overgeslagen":0,"geannuleerd":pad}`; loopt er een, dan eerst afwachten. `/api/bib/weggooien` en `map/weggooien` annuleren eerst wat voor die foto's wacht.
- `kijken.pyw`: na `webview.start` eerst `bewerken.wacht_klaar(300)`, dan `srv.shutdown()`.

- [ ] **Step 1: Falende tests:** `test_opslaan_antwoordt_direct` (render vertraagd met 1 s, antwoord < 0.3 s), `test_nieuwste_wint` (3 recepten snel achter elkaar -> hoogstens 2 renders, eindstand = laatste), `test_ongedaan_annuleert_wachtende`, `test_weggooien_annuleert`, `test_bewerk_buiten_bibliotheek_403`, `test_bron_vanaf_origineel` (na belichting +1 is de bron nog origineel), `test_sluiten_maakt_rij_af`
- [ ] **Step 2:** `python3 -m pytest tests/test_kijk_api.py tests/test_venster.py -q` -> FAIL
- [ ] **Step 3:** Implementeren; `bewerken.registreer(cfg)` in `app.start`, dus ook voor de LTC-app
- [ ] **Step 4:** `python3 -m pytest -q` -> alles PASS
- [ ] **Step 5:** Commit `Bewerkmodus: wachtrij en routes`

### Task 5: Foto bewerken, het scherm (Sonnet of Antigravity)

**Files:** Create `static/bewerken.js`, `static/bewerken.css`; Modify `static/kijken.html`, `static/kijken.js`; Test `tests/kijk_ui_test.py`

**Interfaces — Consumes:** routes uit Taak 4. **Produces:** `Bewerk.open(it)`, `Bewerk.sluit()`, `Bewerk.verlaat() -> void` (bewaart als er iets veranderd is), `Bewerk.toets(e) -> bool`, `Bewerk.actief`, `Bewerk.recept`.

**Gedrag:**
- Knop `#bewerkknop` en toets E. Paneel `#bewerkpaneel` rechts met `#b-belichting`, `#b-contrast`, `#b-verzadiging`, `#b-warmte`, `#b-hoek` (elk met getal; dubbelklik = 0) en knoppen `#b-auto`, `#b-draai`, `#b-origineel`. Bovenin `#b-stand` ("Opslaan: 2").
- `#b-doek` is WebGL2 met exact de formule uit Taak 2; zonder WebGL2 dezelfde formule op een 2D-canvas. Tot de bron er is staat de gewone miniatuur er. Bron van de volgende foto vooraf laden.
- →, ←, E, Esc en Terug roepen `verlaat()` aan: alleen een POST bij een echt verschil met het geladen recept, zonder op het antwoord te wachten en zonder dialoog.
- Toetsen: `\` ingedrukt = origineel, `A` auto, `R` draai, `Shift+R` origineel, `Ctrl+Z`/`Ctrl+Y` per stap; zijn er geen stappen meer, dan de bestaande `maakOngedaan`.
- Auto zet alleen de schuifjes, uit het histogram van de bron: contrast en belichting uit de 1%- en 99%-punten, warmte uit de verhouding rood/blauw, elk begrensd op 0.5.
- `stand` elke 700 ms opvragen zolang `wacht > 0`; `klaar` werkt `items` (pad, miniatuur) bij, `fouten` geeft een toast. `kan_terug` false: knop uit met tooltip "Het origineel staat niet meer in de quarantaine".

- [ ] **Step 1: Falende UI-tests:** E opent paneel; belichting +1 -> middelste pixel van het doek binnen 3 van de `pas_toe`-waarde; → zonder wijziging geeft 0 POSTs; → met wijziging toont de volgende foto < 300 ms terwijl opslaan 2 s vertraagd is; na `wacht==0` is het bestand gewijzigd en staat het origineel in `Bewerkt-origineel`; Ctrl+Z buiten het paneel zet terug; HEIC krijgt het nieuwe `.jpg`-pad in `items`.
- [ ] **Step 2:** `python3 tests/kijk_ui_test.py` -> FAIL
- [ ] **Step 3:** Bouwen in de stijl van `thema.css`; bij 125–150% schaal scrolt het paneel zelf
- [ ] **Step 4:** Zelfde commando -> "kijkroute geslaagd; paginafouten: geen"
- [ ] **Step 5:** Commit `Bewerkmodus: scherm voor foto's`

### Task 6: Bijsnijden (Sonnet of Antigravity)

**Files:** Modify `static/bewerken.js`, `static/bewerken.css`, `static/kijken.html`; Test `tests/kijk_ui_test.py`

**Gedrag:** knop `#b-snij` en toets C tonen het hele beeld met kader `#b-kader`: 8 grepen, verslepen, derdenlijnen, verhouding vrij / origineel / 1:1 / 4:3 / 16:9. Enter bevestigt, Esc annuleert. Het kader blijft binnen het rechtgezette beeld (geen lege hoeken). De uitsnede is genormaliseerd op het beeld ná draaien; 90 graden draaien draait het kader mee: `{x:1-y-h, y:x, w:h, h:w}`.

- [ ] **Step 1: Falende UI-tests:** linkerhelft kiezen -> opgeslagen breedte is de helft (±2 px); 1:1 geeft een vierkant; Esc laat het recept gelijk; draaien na uitsnede houdt hetzelfde beelddeel.
- [ ] **Step 2:** `python3 tests/kijk_ui_test.py` -> FAIL
- [ ] **Step 3:** Bouwen
- [ ] **Step 4:** Zelfde commando -> geslaagd
- [ ] **Step 5:** Commit `Bewerkmodus: bijsnijden`

### Task 7: Video bewerken (Sonnet of Antigravity)

**Files:** Modify `static/bewerken.js`, `static/bewerken.css`, `static/kijken.html`; Test `tests/kijk_ui_test.py`

**Gedrag:** knipbalk `#b-knip` met grepen; `[` en `]` zetten begin en eind op de huidige tijd; knoppen `#b-draai`, `#b-stil`, `#b-frame`. Na het zetten van het begin `/knip` opvragen en tonen: "Begint op 0:04,0 (dichtstbijzijnde knippunt)"; afspelen stopt bij het eind. Draaien in het voorbeeld met CSS. HEVC zonder afspeelbare versie: de bestaande omzet-knop, knippen gebeurt op het origineel.

- [ ] **Step 1: Falende UI-tests:** begin 5,3 en eind 8 -> tekst "0:04,0", opgeslagen duur 4 s (±0,2); stil -> geen audiostroom; frame -> nieuwe foto in de lijst; Ctrl+Z haalt hem weg.
- [ ] **Step 2:** `python3 tests/kijk_ui_test.py` -> FAIL
- [ ] **Step 3:** Bouwen
- [ ] **Step 4:** Zelfde commando -> geslaagd
- [ ] **Step 5:** Commit `Bewerkmodus: video inkorten, draaien, stil en beeld opslaan`

### Task 8: Eindcontrole en naar de laptop (door Claude zelf)

**Files:** Modify `static/kijken.html` (helpvenster), `docs/HANDLEIDING.md`, `OVERDRACHT.md`

- [ ] **Step 1:** Nieuwe toetsen in het helpvenster; handleiding en overdracht bijwerken
- [ ] **Step 2:** `python3 -m pytest -q`, `python3 tests/ui_test.py /tmp/shots`, `python3 tests/kijk_ui_test.py` -> alles geslaagd
- [ ] **Step 3:** Hele branch nalezen op de Global Constraints; elke plek met `os.remove`, `unlink`, `rmtree` of `os.replace` langs
- [ ] **Step 4:** Merge naar main, push, bundle naar de laptop; controleren dat `numpy` in de `.venv` zit
- [ ] **Step 5:** Idries test eerst op een map met kopieën van een paar foto's en video's, daarna een **proef** Naar telefoon zonder uitvoeren

## Stand en besluiten tijdens het bouwen (22 dec)
Taak 1 t/m 4 klaar op branch `bewerkmodus`; pytest 296 geslaagd, 1 overgeslagen.
- Renderen staat in een eigen bestand `kern/render.py`; `kern/bewerken.py` doet recepten, opslaan en de wachtrij.
- `recept` geeft ook `origineel_weg` (quarantaine geleegd). `kan_terug` is alleen waar als de foto bewerkt is.
- De versie wordt onthouden vóór het vervangen. Mislukt het vervangen, dan blijft er hoogstens een ongebruikte regel over.
- Bij de eerste HEIC-bewerking staat het origineel twee keer in de quarantaine (kopie + verplaatst). Kost wat ruimte, geen risico.
- Een nieuw beginpunt voorbij het einde van de video wordt geweigerd; ffmpeg gaf anders stil het laatste stukje.
