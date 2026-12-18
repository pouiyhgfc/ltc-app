# Kijkstand "LTC Foto's" Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Een aparte kijkstand "LTC Foto's" (eigen icoon, eigen venster) om door de Fotobibliotheek te kijken: raster, groot beeld, zoom, video, HEIC en HEVC werkend, zonder iets aan de gewone LTC-app te veranderen.

**Architecture:** Dezelfde server (`app.py`) start met `kijken=True`: andere startpagina (`static/kijken.html`), geen opwarmen, alleen `/api/kijk/*` als POST. Nieuwe module `kern/kijken.py` regelt de bron per bestand (origineel, HEIC→JPEG, HEVC→H.264 in de cache). Nieuwe starter `kijken.pyw` opent het venster op poort 8766.

**Tech Stack:** Python 3.11, stdlib http.server, pywebview (WebView2), Pillow + pillow_heif, ffmpeg van imageio-ffmpeg (libx264 aanwezig), vanilla JS, Playwright voor de UI-test.

**Spec:** `docs/superpowers/specs/2026-12-18-kijkstand-design.md`

**Meting 18 dec (laptop):** in de bibliotheek zijn de meeste video's HEVC (steekproef: 1642 HEVC tegen 936 H.264, o.a. alle Snapchat-memories). HEVC moet dus goed werken; omzetten alleen op verzoek.

## Wie doet wat
| Taak | Wie |
|---|---|
| 1 `kern/kijken.py` (bron, HEIC, HEVC omzetten) | Claude (raakt ffmpeg/CPU en paden) |
| 2 Server-routes + Range + kijkstand in `start()` | Claude (veiligheid: alleen bibliotheek, alleen lezen) |
| 3 `kijken.pyw` + snelkoppeling | Claude (klein) |
| 4 Scherm `static/kijken.*` + UI-test | **Antigravity** (zie `docs/antigravity-kijkstand.md`) |
| 5 Eindcontrole + test op de laptop (HEVC in WebView2) | Claude |

Volgorde: Claude bouwt 1–3 op branch `kijkstand` en pusht. Antigravity bouwt 4 op branch `kijkstand-scherm` vanaf `kijkstand`. Idries meldt "kijkstand klaar"; Claude doet 5 en zet alles in `main`.

## Global Constraints
- Niets veranderen aan de gewone LTC-app: bestaande schermen, routes, teksten en gedrag blijven gelijk; alle bestaande tests blijven ongewijzigd groen.
- Alleen kijken: niets verplaatsen, wissen of aanpassen. Originelen worden nooit geschreven.
- Alleen bestanden binnen `cfg["bibliotheek"]` (realpath + normcase); al het andere → 403.
- Cache voor omgezette bestanden: `<werkmap>/kijken/`. Mag altijd weg; wordt opnieuw gemaakt.
- In de kijkstand geen opwarmen op de achtergrond.
- ffmpeg: maximaal 2 threads, laagste prioriteit (Windows `IDLE_PRIORITY_CLASS` = 0x40), `CREATE_NO_WINDOW`; één omzetting tegelijk.
- Offline: geen nieuwe pakketten of CDN's. Teksten Nederlands, kort.
- Venstertitel en snelkoppeling: `LTC Foto's`. Poort standaard `8766`.

## Review Focus
- Pad met `..` of symlink naar buiten de bibliotheek → 403 (test in taak 2).
- Video waarvan de browser alleen geluid speelt (HEVC zonder decoder geeft `videoWidth == 0`) → behandelen als "speelt niet" en omzetten aanbieden (test in taak 4).
- Twee keer snel "omzetten" voor dezelfde video → één ffmpeg-proces (test in taak 1).
- Omzetting afgebroken (app dicht) → geen half bestand als "klaar" gezien: schrijven naar `.part.mp4`, dan `os.replace` (test in taak 1).
- Range-verzoek voorbij het einde of open (`bytes=100-`) → juiste 206 / 416 (test in taak 2).

---

### Task 1: `kern/kijken.py` — bron per bestand (Claude)

**Files:**
- Create: `kern/kijken.py`
- Test: `tests/test_kijken.py`

**Interfaces:**
- Produces:
  - `in_bib(cfg, pad) -> str` — realpath, of `ValueError("Alleen bestanden uit je bibliotheek")`.
  - `sleutel(pad) -> str` — sha1 van `normcase(realpath)|size|mtime_ns`, eerste 20 tekens.
  - `codec(pad) -> str | None` — videocodec uit `ffmpeg -i` (regex `Video: (\w+)`), bv. `"hevc"`, `"h264"`.
  - `heic_jpeg(cfg, pad) -> str` — pad van JPEG op volle grootte (kwaliteit 92, `ImageOps.exif_transpose`) in `<werkmap>/kijken/<sleutel>.jpg`; maakt hem alleen als hij nog niet bestaat.
  - `omgezet_pad(cfg, pad) -> str` — `<werkmap>/kijken/<sleutel>.mp4` (bestaat misschien niet).
  - `bron(cfg, pad) -> tuple[str, str]` — (pad om te sturen, mime). HEIC/HEIF → `heic_jpeg`, `image/jpeg`. Video met bestaand `omgezet_pad` → dat, `video/mp4`. Anders het origineel met `mimetypes`-type (`.mov` → `video/quicktime`, `.mp4` → `video/mp4`).
  - `start_omzetten(cfg, pad) -> dict` en `omzet_status(cfg, pad) -> dict` — `{"fase": "geen"|"bezig"|"klaar"|"fout", "procent": int}`. Klaar als `omgezet_pad` bestaat.
  - `omzetten(cfg, pad, voortgang=None) -> str` — synchroon; ffmpeg `-c:v libx264 -preset veryfast -crf 23 -vf scale='min(1920,iw)':-2 -pix_fmt yuv420p -c:a aac -b:a 128k -movflags +faststart -threads 2 -progress pipe:1 -nostats`, naar `<sleutel>.part.mp4`, dan `os.replace`. `voortgang(procent)` uit `out_time_us` gedeeld door de `Duration`.

- [ ] **Step 1: Tests schrijven** (`tests/test_kijken.py`, tmp-bibliotheek en tmp-werkmap via `cfg = {"bibliotheek": ..., "werkmap": ...}`; HEVC-video maken met de libx265 van imageio-ffmpeg uit `tests/sjabloon.mp4`)
  - `test_buiten_bibliotheek_geweigerd`: `in_bib(cfg, bib/../x.jpg)` → `ValueError`.
  - `test_jpg_is_origineel`: `bron(cfg, jpg) == (realpath(jpg), "image/jpeg")`.
  - `test_heic_wordt_jpeg_volle_grootte`: HEIC 1200×900 via pillow_heif → `bron` geeft `.jpg` in `werkmap/kijken`, `Image.open(...).size == (1200, 900)`; tweede aanroep maakt geen nieuw bestand (mtime gelijk); origineel ongewijzigd (zelfde bytes). `pytest.importorskip("pillow_heif")`.
  - `test_codec_hevc_en_h264`: `codec(hevc) == "hevc"`, `codec(sjabloon) == "h264"`.
  - `test_omzetten_maakt_h264_en_bron_wijst_ernaar`: `omzetten` → `codec(uit) == "h264"`, geen `.part.mp4` over, `bron(cfg, hevc)[0] == omgezet_pad(cfg, hevc)`; voortgang eindigt op 100.
  - `test_halve_omzetting_telt_niet`: leeg `<sleutel>.part.mp4` neerzetten → `omzet_status == {"fase": "geen", "procent": 0}`.
  - `test_dubbel_starten_een_proces`: `subprocess.Popen` monkeypatchen met teller en traag nepproces; twee keer `start_omzetten` → teller 1, tweede antwoord `fase == "bezig"`.
- [ ] **Step 2:** `python3 -m pytest tests/test_kijken.py -q` → FAIL (module bestaat niet).
- [ ] **Step 3:** `kern/kijken.py` bouwen volgens de interfaces. Eén `threading.Lock` voor de statusdict en een `BoundedSemaphore(1)` voor ffmpeg. Hergebruik `media.FOTO`/`media.VIDEO`.
- [ ] **Step 4:** `python3 -m pytest tests/test_kijken.py -q` → PASS; daarna hele reeks `python3 -m pytest -q` → alles groen.
- [ ] **Step 5:** `git commit -m "Kijkstand: bron per bestand, HEIC naar JPEG, HEVC omzetten op verzoek"`

### Task 2: Server — routes, Range, kijkstand in `start()` (Claude)

**Files:**
- Modify: `app.py` (alleen toevoegen; bestaande routes ongewijzigd)
- Test: `tests/test_kijk_api.py`

**Interfaces:**
- Consumes: alles uit taak 1.
- Produces:
  - `start(cfg, poort=None, browser=True, kijken=False)`; `App.kijken: bool`. Met `kijken=True`: geen opwarmen; `GET /` → `static/kijken.html`; `do_POST` alleen `/api/kijk/*`, anders 403 `{"fout": "alleen kijken"}`.
  - `GET /api/kijk/bestand?pad=` → bestand uit `kijken.bron`, met `Accept-Ranges: bytes`; `Range: bytes=a-b` / `bytes=a-` → 206 + `Content-Range`; buiten het bestand → 416. Streamt in blokken van 1 MiB (niet alles in het geheugen).
  - `GET /api/kijk/video?pad=` → `{"codec": str|None, "omzet": {"fase", "procent"}}`.
  - `POST /api/kijk/omzetten {"pad"}` → `{"omzet": {...}}`.
  - `POST /api/kijk/verkenner {"pad"}` → opent `explorer /select,"<pad>"` (alleen op Windows; elders `{"ok": false}`), `{"ok": true}`.
  - Alle `/api/kijk/*`: pad buiten bibliotheek → 403 `{"fout": "geen toegang"}`.
  - Bestaande GET's `/api/bib/boom`, `/api/bib/map`, `/api/thumb` werken ook in de kijkstand.

- [ ] **Step 1: Tests** (server via `appmod.start(cfg, poort=0-achtig, browser=False, kijken=True)` op demo-cfg, zoals `tests/ui_test.py:server`)
  - `test_kijkstand_startpagina`: `GET /` bevat `LTC Foto's`; gewone `start()` geeft nog steeds `index.html`.
  - `test_kijkstand_weigert_acties`: `POST /api/uitvoeren` → 403.
  - `test_range_206_en_416`: `Range: bytes=0-9` → 206, 10 bytes, `Content-Range: bytes 0-9/<n>`; `bytes=5-` → 206, n-5 bytes; `bytes=<n>-` → 416; zonder Range → 200, n bytes.
  - `test_pad_buiten_bibliotheek_403`: `pad=<bib>/../config.json` en een symlink naar buiten → 403.
  - `test_heic_als_jpeg`: `Content-Type: image/jpeg`.
  - `test_geen_opwarmen_in_kijkstand`: monkeypatch `_opwarmen` met teller, env `LTC_GEEN_OPWARMEN` weg → `start(kijken=True)` start hem niet.
- [ ] **Step 2:** `python3 -m pytest tests/test_kijk_api.py -q` → FAIL.
- [ ] **Step 3:** Bouwen in `app.py`: `_stream(pad, ctype)` naast `_bestand`; routes bovenaan `do_GET`/`do_POST`; `kijken`-vlag in `App` en `start()`.
- [ ] **Step 4:** Test → PASS; `python3 -m pytest -q` en `python3 tests/ui_test.py` → groen.
- [ ] **Step 5:** `git commit -m "Kijkstand: alleen-lezen routes met Range, eigen startpagina, geen opwarmen"`

### Task 3: Starter en snelkoppeling (Claude)

**Files:**
- Create: `kijken.pyw`, `maak-snelkoppeling-fotos.ps1`, `static/kijken.html` (tijdelijk: alleen `<title>LTC Foto's</title>` en een kop; taak 4 vult hem)
- Modify: `kern/venster.py` — `eigen_taakbalk_id(app_id=TAAKBALK_ID)` (standaard ongewijzigd)
- Test: `tests/test_venster.py` (toevoegen)

**Interfaces:**
- `kijken.pyw main(argv) ` met `--demo`, `--demo-map`, `--config`, `--poort` (standaard 8766), `--geen-venster`; titel `LTC Foto's`; AppUserModelID `LTC.Fotos`; draait de kijkstand al: `breng_naar_voren("LTC Foto's")`. Venster 1280×820, `min_size=(560, 480)`, sluiten zonder vragen.
- Snelkoppeling: `pythonw.exe kijken.pyw`, naam `LTC Foto's.lnk` op bureaublad en startmenu, icoon `static\ltc.ico`.

- [ ] **Step 1: Test** `test_kijken_start_zonder_venster`: `kijken.main(["--demo", "--demo-map", tmp, "--geen-venster", "--poort", "18910"])` → url; `GET url` bevat `LTC Foto's`. `test_taakbalk_id_standaard_ongewijzigd`.
- [ ] **Step 2:** → FAIL. **Step 3:** bouwen (kopie van de opbouw van `start.pyw`, zonder actie-checks). **Step 4:** → PASS + hele reeks groen.
- [ ] **Step 5:** `git commit -m "Kijkstand: starter kijken.pyw en snelkoppeling LTC Foto's"`; branch `kijkstand` pushen.

### Task 4: Scherm van de kijkstand (Antigravity)

Volledige opdracht staat in `docs/antigravity-kijkstand.md`. Samengevat:

**Files:** Modify `static/kijken.html`; Create `static/kijken.js`, `static/kijken.css`, `tests/kijk_ui_test.py`. Mag `gedeeld.js`, `gedeeld.css`, `thema.css` gebruiken, niet veranderen.

**Gedrag:**
- Links mappen uit `/api/bib/boom`, gegroepeerd per jaar (bovenste mapnaam), nieuwste jaar boven; zoekveld filtert. Klik → raster.
- Raster: `/api/bib/map?rel=`, per dag een kop, miniaturen `/api/thumb?pad=` (`loading="lazy"`, `thumbOpnieuw` uit gedeeld.js). Video's met ▶-teken.
- Groot beeld (`#groot`): foto `/api/kijk/bestand?pad=`; filmstrip onder (`#strip`, huidige gemarkeerd, scrollt mee); bovenin mappad + `x van n` + knop "Toon in Verkenner" (`POST /api/kijk/verkenner`).
- Toetsen: ←/→ vorige/volgende (over dagen heen), Esc terug naar raster, F volledig scherm, spatie play/pauze, scroll/dubbelklik = zoom (1–8×, slepen = verschuiven, zoom terug naar 1 bij bladeren).
- Video: `<video controls>` met `/api/kijk/bestand?pad=`. Speelt niet = `error`-event óf na `loadedmetadata` `videoWidth === 0`. Dan tekst "Deze video kan dit venster niet direct afspelen." + knop "Omzetten (eenmalig)" → `POST /api/kijk/omzetten`, elke seconde `GET /api/kijk/video` → balk met procent; bij `klaar` src opnieuw laden met `&v=<tijd>`. Fase `fout` → "Omzetten lukte niet." 
- Volgende/vorige foto vooraf laden (alleen ±1).

**Tests (`tests/kijk_ui_test.py`, Playwright, demo + in de test zelf een HEVC-video en een HEIC in de demobibliotheek zetten):** map openen → raster; foto klikken → `#groot` zichtbaar; → verandert `x van n`; Esc → raster; HEIC toont `img` met `naturalWidth > 0`; HEVC in headless Chromium → omzetknop verschijnt, na omzetten speelt `video.videoWidth > 0`; geen paginafouten.

### Task 5: Eindcontrole en laptop (Claude)
- [ ] Diff `kijkstand-scherm` lezen; `python3 -m pytest -q`, `python3 tests/ui_test.py`, `python3 tests/kijk_ui_test.py` groen; geen bestaande test of route gewijzigd (`git diff main --stat` alleen nieuwe bestanden + `app.py` toevoegingen + `venster.py` parameter).
- [ ] Naar de laptop (bundle), Idries draait `maak-snelkoppeling-fotos.ps1`.
- [ ] Op de laptop: een Snapchat-HEVC openen. Speelt WebView2 hem direct? Noteren in `OVERDRACHT.md`. Zo nee: omzetten testen en tijd meten.
- [ ] `main` + push.
