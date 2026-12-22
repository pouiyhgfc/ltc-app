# Onderzoek: bewerkmodus in LTC Foto's

**Datum:** 22 december 2026 · **Branch:** `onderzoek-editor`  
**Opdracht:** [docs/onderzoek-editormodus.md](onderzoek-editormodus.md) — alleen onderzoek, metingen en ontwerp (geen wijzigingen aan de app zelf).

---

## 1. Advies in 5 regels

1. **Opslagmodel — Mengvorm (d):** het bewerkingsrecept staat los in `werkmap/bewerkingen/<id>.json`. Bij de eerste opslag gaat het origineel eenmalig veilig naar `quarantaine/Bewerkt-origineel/<rel>` (nooit overschrijven) en op de originele plek komt het direct bruikbare bewerkte bestand met behoud van datum, tijd en GPS.
2. **Elke nieuwe bewerking rendert vanaf het origineel:** pas je later een schuifregelaar aan, dan gebruikt de app weer de kopie in `Bewerkt-origineel`, zodat er nooit extra kwaliteitsverlies optreedt.
3. **Bewerkingen in versie 1:** foto = bijsnijden + rechtzetten, 90° draaien, belichting, contrast, verzadiging, warmte, automatisch verbeteren; video = inkorten (begin/eind), 90° draaien, geluid uit, stilstaand beeld opslaan.
4. **Voorbeeld (live):** een kleine eigen WebGL2-shader (~40 regels, met 2D-canvas als terugval) draait direct op het 1600 px-voorbeeld in WebView2. Geen wachttijd bij slepen of bladeren (`→` wacht nooit).
5. **Opslaan (volle grootte):** op de achtergrond in een wachtrij (`kern/bewerken.py`) met **Pillow + NumPy** (exact dezelfde pixelformule als de shader) + **ExifTool in `-stay_open`-sessie** (`kern.media.sessie`) en **FFmpeg** (`-c copy` waar mogelijk). Geen nieuwe pakketten nodig.

---

## 2. Vergelijking van de opslagmodellen

| Criterium | (a) Zijbestand (JSON/XMP) | (b) Nieuwe kopie `naam (bewerkt).jpg` | (c) Vervangen + origineel in quarantaine | (d) **Mengvorm (aanbevolen)** |
| :--- | :--- | :--- | :--- | :--- |
| **Veiligheid ("nooit overschrijven")** | Goed: origineel blijft onaangeroerd. | Goed: origineel blijft naast kopie staan. | Goed: origineel gaat eerst naar `quarantaine/Bewerkt-origineel/...`. | **Best:** origineel staat veilig in `quarantaine/Bewerkt-origineel/...` en het bewerkte bestand wordt altijd atomair (`.part` → vervangen) geplaatst. |
| **Telefoon / Xiaomi- & Fossify-galerij** | **Slecht:** galerijen negeren JSON/XMP; je ziet daar steeds het onbewerkte origineel. | Matig: je ziet twee keer dezelfde foto in de galerij en moet steeds de kopie zoeken. | **Goed:** één direct bruikbaar bestand met alle bewerkingen erin. | **Goed:** één direct bruikbaar bestand met alle bewerkingen erin; geen zijbestanden in je mappen. |
| **`Naar telefoon` & `Vernieuwen`** | Ziet geen wijziging (naam en grootte blijven gelijk). | Ziet een extra nieuw bestand; oude staat er ook nog. | Ziet zelfde naam, nieuwe grootte → zet netjes de bewerkte versie over. | Ziet zelfde naam, nieuwe grootte. Omdat `Ophalen._bekend` ook `quarantaine` scant, herkent `Naar telefoon` de oude telefoonkopie als `oud_bekend` en vervangt die veilig. |
| **Dubbelenzoeken (`dHash` in `kern/sorteren.py`)** | Onveranderd (origineel staat op schijf). | Risico op valse dubbelen tussen origineel en kopie (`dHash`-afstand is bij lichte kleur-edits vaak ≤ 3 en datum is gelijk!). | Lichte kleur-edits houden `dHash` vaak ≤ 3; bijsnijden/draaien veranderen `dHash` sterk. | Idem als (c): omdat het origineel in `quarantaine` staat (en niet naast het bestand), veroorzaakt het geen dubbele foto's in de bibliotheek. |
| **Kwaliteit bij later opnieuw aanpassen** | Verliesvrij (altijd vanaf origineel). | Goed als je van het origineel vertrekt. | **Slecht:** tweede bewerking hercodeert een al gecomprimeerd bestand (generatieverlies). | **Verliesvrij:** het recept in `werkmap/bewerkingen/` bewaart je keuzes en rendert altijd opnieuw vanaf het echte origineel. |
| **Schijfruimte** | Zeer klein (alleen paar kB JSON). | Hoog: origineel + kopie permanent in bibliotheek én op telefoon. | Gemiddeld: origineel eenmalig in `Bewerkt-origineel` op laptop (niet op telefoon). | Gemiddeld: origineel eenmalig in `Bewerkt-origineel` (tot je zelf opschoont) + klein JSON-recept in `werkmap/`. |
| **Snelheid bij bladeren (`→`)** | Iets trager: app moet bij tonen steeds bewerkingen tekenen. | Snel: kant-en-klaar bestand. | Snel: kant-en-klaar bestand. | **Snel:** kant-en-klaar bestand op schijf; `→` wacht nooit en er komt geen dialoog. |
| **Ongedaan maken (ook na herstart)** | Recept aanpassen of weghalen. | Kopie weggooien naar quarantaine. | Bestaande `bibliotheek_batches.json` (`Ctrl+Z`). | **Alle drie:** per stap in de editor, "Terug naar origineel" via `Bewerkt-origineel`, én globaal via `Ctrl+Z` (batch-systeem). |

**Waarom recepten in `werkmap/bewerkingen/` in plaats van `.json`/`.xmp` in `Fotobibliotheek`?**  
Losse zijbestanden in je fotomappen vervuilen Verkenner, maken het samenvoegen/hernoemen van mappen kwetsbaarder en kunnen per ongeluk mee naar je telefoon of back-up gaan. In `werkmap/bewerkingen/` blijft `Fotobibliotheek` helemaal schoon.

---

## 3. Meetresultaten op deze laptop

Gemeten met [tools/meet_bewerken.py](../tools/meet_bewerken.py) in een tijdelijke map (zonder de echte Fotobibliotheek aan te raken).

- **Hardware:** 13th Gen Intel Core i7-13700H (14 kernen / 20 threads), Windows 11 Home (10.0.26300)
- **Software (reeds aanwezig in `.venv` / op `PATH`):** Python 3.11.9, Pillow 13.0.0, pillow-heif 1.9.0, NumPy 2.4.6, imageio-ffmpeg 0.8.2 (`ffmpeg-win-x86_64-v9.0.2`), ExifTool
- **Testbestanden (met realistische ruis/textuur):** `foto_12mp.jpg` (2,83 MB), `foto_12mp.heic` (10,06 MB), `video_h264_60s.mp4` (111,99 MB), `video_hevc_60s.mp4` (26,47 MB)

| Bewerking | Tijd (s) | Grootte uit |
| :--- | ---: | ---: |
| Foto 12 MP JPG → voorbeeld 1600 px (`draft` + NumPy) | **0,82** | 0,14 MB |
| Foto 12 MP JPG → bijsnijden + 2° + `ImageEnhance` (q=92) | 1,97 | 2,05 MB |
| Foto 12 MP JPG → bijsnijden + 2° + NumPy-shader (q=92) | **2,47** | 2,03 MB |
| ExifTool `-tagsFromFile` (losse aanroep) | 2,27 | 2,03 MB |
| ExifTool `-tagsFromFile` (`kern.media.sessie` / `-stay_open`) | **1,27** | 2,03 MB |
| JPEG 90° draaien via EXIF `Orientation` (losse aanroep) | 1,07 | 2,83 MB |
| JPEG 90° draaien via EXIF `Orientation` (`kern.media.sessie`) | **0,06** | 2,83 MB |
| Foto 12 MP HEIC → bijsnijden + 2° + NumPy → HEIC q=90 + EXIF | **10,02** | 6,60 MB |
| Foto 12 MP HEIC → bijsnijden + 2° + NumPy → JPG q=92 + EXIF | **7,24** | 2,03 MB |
| Video 60 s H.264 → inkorten 10–40 s (`-c copy`, verliesvrij) | **0,25** | 59,06 MB |
| Video 60 s HEVC → inkorten 10–40 s (`-c copy`, verliesvrij) | **0,18** | 14,02 MB |
| Video 60 s H.264 → inkorten 10–40 s (hercodeer, 2 threads) | 17,89 | 25,01 MB |
| Video 60 s H.264 → inkorten 10–40 s (hercodeer, auto threads) | 6,25 | 26,58 MB |
| Video 60 s H.264 → geluid uit (`-c:v copy -an`) | **0,55** | 111,03 MB |
| Video 60 s H.264 → 90° draaien (`-display_rotation 90 -c copy`) | **0,54** | 111,99 MB |
| Video 60 s H.264 → 90° draaien (`transpose=1`, 2 threads) | 40,25 | 47,74 MB |
| Video 60 s H.264 → stilstaand beeld (15 s) + EXIF | **1,57** | 0,12 MB |

### Metadata-controle na de bewerking
- **JPG + ExifTool `-tagsFromFile`:** `DateTimeOriginal=2026:09:27 14:30:00` ✅ · `GPS=(7.0731, 125.6128)` ✅ · **`Orientation=3` ⚠️** — *belangrijke vondst uit de meting:* `-Orientation=1` moet **ná** `-all:all` (of met `-Orientation#=1`) worden gezet zodat de bron-oriëntatie niet alsnog meekomt en de foto dubbel gedraaid wordt!
- **Video's (`h264_copy`, `hevc_copy`, `h264_re2`, `h264_rot_copy`):** `creation_time: 2026-09-27T06:30:00.000000Z` ✅ bij alle vier behouden.

### Wat leren de metingen ons?
- **ExifTool altijd via `kern.media.sessie` (`-stay_open`) gebruiken:** 90° draaien gaat van **1,07 s → 0,06 s (18× sneller)** en `-tagsFromFile` van **2,27 s → 1,27 s**.
- **Video altijd eerst verliesvrij proberen:** inkorten (`-c copy`) is in **0,18–0,25 s** klaar (72× sneller dan hercoderen op 2 threads) en draaien (`-display_rotation`) in **0,54 s** (75× sneller dan `transpose`). Geluid uit kost **0,55 s**.
- **Hercoëderen op 2 threads** (zoals `kern/kijken.py`) houdt de laptop koel maar duurt 17,9 s voor 30 s video (tegenover 6,25 s met alle threads). Voor frame-precies knippen in v2 is een duidelijke voortgangsbalk nodig.
- **HEIC:** met ruisrijke 12 MP testdata duurt terugschrijven als HEIC **10,0 s** (6,6 MB), en opslaan als JPEG **7,2 s** (2,0 MB). JPEG is ~28% sneller, 3× kleiner en direct in elke browser/galerij te lezen — maar verandert de bestandsextensie (`.heic` → `.jpg`), wat gevolgen heeft voor `Naar telefoon` (ziet dan een nieuw `.jpg`-bestand + oud `.heic`-bestand). **Zie open vraag 1.**
- **Wegbladeren tijdens opslaan:** een 12 MP JPEG kost op de achtergrond totaal **~3,7 s** (2,47 s render + 1,27 s ExifTool). Omdat dit in een achtergrond-wachtrij loopt, wacht `→` nooit. Een kleine statusindicator in de bovenbalk ("Opslaan: 2…") voorkomt verwarring en blokkeert afsluiten niet stilzwijgend.
- **Waarom geen `pyvips` of `OpenCV` in v1:** Pillow + NumPy draaien al zonder extra installatie en zijn ruim snel genoeg voor een wachtrij achter de schermen.

---

## 4. Voorstel voor het scherm (tekstschets & sneltoetsen)

### Lessen uit andere snelle editors
- **Lightroom Develop / darktable:** aparte modus met één toets (`D`), live schuifregelaars rechts, snelle voor/na-wissel (`\`).
- **Apple Foto's / Windows Foto's / Google Foto's:** voor/na zolang je een toets vasthoudt (`M` / `Ctrl+/` / klik), dubbelklik op een schuifregelaar zet hem terug op 0.
- **FastStone / XnView / ImageGlass / nomacs:** direct starten vanuit de kijker (`E`), pijltjes bladeren razendsnel, simpele toetsen voor draaien en bijsnijden (`C`).

### Tekstschets — bewerkmodus voor foto's (toets `E`)
```text
┌────────────────────────────────────────────────────────────────────────┐
│ ← Terug   2026/Davao   34 van 128   [Opslaan: 1]  [E Kijken] [\] [Ctrl+Z] │
├───────────────────────────────────────────────────┬────────────────────┤
│                                                   │  BEWERKEN          │
│                                                   │  [Auto verbeteren] │
│              ┌─────────────────────┐              │                    │
│              │                     │              │  Belichting   +0,3 │
│              │     Live beeld      │              │  ──────●─────────  │
│              │   (WebGL2 preview)  │              │  Contrast     +0,1 │
│              │                     │              │  ─────●──────────  │
│              │   optioneel:        │              │  Verzadiging  +0,2 │
│              │   uitsnijkader      │              │  ──────●─────────  │
│              └─────────────────────┘              │  Warmte        0,0 │
│                                                   │  ────●───────────  │
│                                                   │                    │
│                                                   │  Rechtzetten  0,0° │
│                                                   │  ────●───────────  │
│                                                   │  [↻ 90°] [Bijsnijd]│
│                                                   │                    │
│                                                   │  [Origineel terug] │
│                                                   │  [Annuleren] [Klaar]│
└───────────────────────────────────────────────────┴────────────────────┘
```

### Tekstschets — bewerkmodus voor video's (toets `E`)
```text
┌────────────────────────────────────────────────────────────────────────┐
│ ← Terug   2026/Davao   35 van 128   [E Kijken]  [Ctrl+Z]   [Origineel] │
├────────────────────────────────────────────────────────────────────────┤
│                                                                        │
│                         Video (object-fit: contain)                    │
│                                                                        │
├────────────────────────────────────────────────────────────────────────┤
│ [▶] 0:12 / 1:00   ╠══════[========]══════════╣   [↻ 90°] [🔇 Geluid]   │
│                  begin 0:10     eind 0:40        [📷 Frame opslaan]    │
│  Verliesvrij op keyframe (snel) · [Frame-precies (langzamer)]  [Klaar] │
└────────────────────────────────────────────────────────────────────────┘
```

### Sneltoetsen (aansluitend op de huidige kijkstand)

| Toets | In kijkstand (bestaand) | In bewerkmodus (nieuw) |
| :--- | :--- | :--- |
| `E` | Bewerkmodus openen | Terug naar kijkstand |
| `←` / `→` | Vorige / volgende foto | Vorige / volgende (slaat wachtende edit op in wachtrij) |
| `\` | — | Voor / na wisselen (zonder bewerkingen) |
| `C` | — | Bijsnijden aan/uit (`Enter` bevestigt kader) |
| `R` | 90° draaien (weergave) | 90° draaien (echt opslaan, verliesvrij) |
| `A` | — | Automatisch verbeteren |
| `Shift+R` | — | Alles terugzetten naar het origineel |
| `[` / `]` | — | Video: beginpunt (`[`) / eindpunt (`]`) zetten *(voorkomt conflict met `I` = Info)* |
| `Spatie` | Video afspelen/pauze | Video: afspelen/pauze · Foto: vasthouden = origineel bekijken |
| `Ctrl+Z` / `Ctrl+Y` | Laatste batch ongedaan | Stap terug / vooruit (buiten editor: laatste batch ongedaan) |
| `Esc` | Dia / volscherm / sluiten | Kader sluiten, anders terug naar kijkstand |

---

## 5. Technisch ontwerp

### Verliesvrij vs opnieuw coderen (v1)

| Bewerking | Hoe | Verliesvrij? | Opmerking |
| :--- | :--- | :--- | :--- |
| Foto 90° draaien | ExifTool `-Orientation#` | **Ja** | ~0,06 s in sessie; pixels blijven identiek |
| Foto bijsnijden + rechtzetten | Pillow `crop` + `rotate(BICUBIC)` | Nee | Altijd vanaf origineel in `Bewerkt-origineel` |
| Foto belichting / contrast / verzadiging / warmte / auto | NumPy `float32` + Pillow opslaan | Nee | Zelfde formule als WebGL2-previewshader |
| Video inkorten (standaard) | `ffmpeg -ss … -to … -c copy` | **Ja** | ~0,2 s; klikt naar dichtstbijzijnde keyframe |
| Video 90° draaien | `ffmpeg -display_rotation 90 -c copy` | **Ja** | ~0,5 s; werkt voor H.264 én HEVC |
| Video geluid uit | `ffmpeg -c:v copy -an` | **Ja** | ~0,5 s; laat video-stream onaangeroerd |
| Video stilstaand beeld opslaan | `ffmpeg -ss … -frames:v 1 -q:v 2` + ExifTool | Nieuw `.jpg` | Datum via `-DateTimeOriginal<CreateDate` |
| Video inkorten (frame-precies) | `libx264 -preset veryfast -crf 20` | Nee | Optioneel (v1 of v2), traag (~6–18 s/30 s) |

### Gelijkheid voorbeeld ↔ eindresultaat
CSS-filters (`brightness`, `contrast`, `saturate`) rekenen anders dan Pillow `ImageEnhance`. De oplossing is één simpele, vaste pixelformule die zowel in de **WebGL2-fragmentshader** (preview in browser) als in **NumPy `float32`** (opslaan in Python) draait:
1. Belichting: `rgb *= pow(2.0, ev)`
2. Warmte: `r *= 1.0 + 0.18 * w; b *= 1.0 - 0.18 * w`
3. Contrast: `rgb = (rgb - 0.5) * (1.0 + c) + 0.5`
4. Verzadiging (Rec.709-luminantie): `lum = dot(rgb, vec3(0.2126, 0.7152, 0.0722)); rgb = mix(vec3(lum), rgb, 1.0 + s)`
5. Clamp naar `[0, 1]`.

Bijsnijden en rechtzetten worden genormaliseerd opgeslagen (`x, y, w, h` in `0..1`, `hoek` in graden), zodat schermformaat (1600 px) en volle grootte (12 MP) exact dezelfde uitsnede opleveren.

### Bestanden en functiesignaturen
- **Nieuw: `kern/bewerken.py`**
  - `laad_recept(cfg, pad) -> dict | None`
  - `bewaar_recept(cfg, pad, recept) -> str`
  - `render_foto(bron, doel, recept, exiftool) -> tuple[bool, str]`
  - `render_video(bron, doel, recept, ffmpeg) -> tuple[bool, str]`
  - `sla_frame_op(cfg, pad, seconde, log) -> dict` *(nieuw vrij bestandsnaamje `naam (frame 0m15s).jpg` in dezelfde map)*
  - `verwerk_taak(cfg, taak, log) -> dict` *(eerst eenmalig origineel naar `quarantaine/Bewerkt-origineel/<rel>`, daarna atomair `.part` → vervangen, dan batch bewaren)*
  - `start_opslaan(cfg, pad, recept, log) -> dict` *(wachtrij met nieuwste-wint per bestand)*
  - `status(cfg, pad=None) -> dict` *(wachtrij + fouten)*
  - `herstel_origineel(cfg, pad, log) -> dict` *(origineel terug uit `Bewerkt-origineel`, bewerkte versie naar `quarantaine/Ongedaan bewerkt/<rel>`)*
  - `wachtrij_bezig() -> int`
- **Kleine aanpassing in `kern/bibliotheek.py`:**
  - In `ongedaan(cfg, log)` één extra tak `if st.get("soort") == "bewerk":` — identiek patroon als het al bestaande `soort == "meta"` voor `kern/metadata.py`.
- **Nieuwe routes in `app.py`** (onder `/api/kijk/`, zodat ze binnen de bestaande poortwachter vallen; of los toevoegen aan `KIJK_MAG`):
  - `GET /api/kijk/bewerk/recept?pad=…`
  - `GET /api/kijk/bewerk/status`
  - `POST /api/kijk/bewerk/opslaan` (`{pad, recept}`)
  - `POST /api/kijk/bewerk/herstel` (`{pad}`)
  - `POST /api/kijk/bewerk/frame` (`{pad, tijd}`)
  - *(Let op: `_kijk_post` heeft geen `KIJK_MAG`-check nodig omdat `p.startswith("/api/kijk/")` al eerder wordt afgehandeld; eventueel voor duidelijkheid alsnog vastleggen.)*
- **Frontend in `static/kijken.{html,js,css}`:** bewerkpaneel, WebGL2-voorbeeld (~40 r. met 2D-canvas fallback), crop-overlay (Cropper.js of eigen ~150 r. overlay), video-trimbalk en opslaan-badge in de bovenbalk.

### Gegevensformaat recept (`werkmap/bewerkingen/<sha1_rel>.json`)
```json
{
  "versie": 1,
  "rel": "2026/2026-09 Filipijnen (Davao)/IMG_20260927_143000.jpg",
  "origineel": "Bewerkt-origineel/2026/2026-09 Filipijnen (Davao)/IMG_20260927_143000.jpg",
  "bijgewerkt": "2026-12-22T16:45:00",
  "foto": {
    "draai": 0,
    "hoek": 1.5,
    "uitsnede": { "x": 0.05, "y": 0.05, "w": 0.90, "h": 0.90 },
    "belichting": 0.25,
    "contrast": 0.15,
    "verzadiging": 0.20,
    "warmte": 0.10
  },
  "video": null
}
```
*(Voor een video is `"foto": null` en `"video": {"van": 10.0, "tot": 40.0, "draai": 0, "stil": false, "hercodeer": false}`.)*

### Ongedaan maken (3 lagen)
1. **Per stap tijdens bewerken:** geschiedenisstack in de browser (`Ctrl+Z` / `Ctrl+Y`).
2. **Per foto "Terug naar origineel":** verplaatst de bewerkte versie naar `quarantaine/Ongedaan bewerkt/<rel>`, zet het origineel terug vanuit `quarantaine/Bewerkt-origineel/<rel>` en wist alleen het recept in `werkmap/bewerkingen/`. Werkt ook weken later na herstart.
3. **Globaal `Ctrl+Z`:** elke afgeronde bewerkingsopslag voegt `{"soort": "bewerk", "pad": ..., "kopie": ..., "oud_recept": ...}` toe aan `bibliotheek_batches.json` (zelfde systeem als weggooien en metadata aanpassen). Werkt dus ook nadat je bent weggebladerd én na herstart.

### Gevolgen voor caches en andere onderdelen
- **`metacache.sqlite` en `_MAPCACHE`/`_vergeet_map`:** bij gewijzigde grootte/mtime automatisch ongeldig. Bij verliesvrije EXIF-rotatie expliciet alle `media.NA_SCHRIJVEN`-haakjes aanroepen (zodat beide caches het bestand vergeten).
- **`thumbs/` (`app.py _thumb_pad`) en `werkmap/kijken/` (`kern/kijken.py sleutel`):** nemen beide `(pad, grootte, mtime)` mee. Bij verliesvrije EXIF-rotatie blijft `grootte` gelijk en wil je `mtime` behouden → verwijder daarom de oude cachebestanden voor dat ene pad (dit zijn uitsluitend regenerbare cachebestanden, nooit foto's).
- **`Naar telefoon` (`acties/alle.py` `Bijwerken`):** werkt zonder codewijziging! Omdat `Ophalen._bekend` ook `quarantaine` doorzoekt, wordt een eerdere versie die in `Bewerkt-origineel` staat herkend als `oud_bekend` en veilig op de telefoon vervangen. *(Enig randgeval: als `Bewerkt-origineel` al geleegd was, zet `Bijwerken` de oude telefoonkopie eerst veilig apart in `_Opruimen/Vervangen door laptop/`.)*
- **`Vernieuwen` (`acties/vernieuwen.py`):** geen wijziging nodig; de laptop houdt bij botsing zijn eigen versie.

### Bouwstenen (kort)
Uitgebreide tabel met licenties, onderhoud en groottes staat in [docs/referenties.md](referenties.md#bewerkmodus--onderzochte-bouwstenen-22-dec-2026):
- **Gebruiken:** `Pillow`, `NumPy`, `pillow-heif`, `ExifTool`, `FFmpeg` (alle 5 al aanwezig!), plus eventueel **Cropper.js** (MIT, ~15 kB gzip, vanilla JS) of een eigen crop-overlay.
- **Alleen ideeën overnemen:** `glfx.js` (verouderde WebGL1 → liever ~40 r. eigen WebGL2), `LosslessCut` (**GPL-2.0** → geen code, wel UX-inspiratie).
- **Niet gebruiken:** `filerobot-image-editor` (~900 kB, te zwaar), `tui.image-editor` (inactief), `pyvips` / `OpenCV` / `jpegtran-cffi` (onnodige extra binaries in v1).

---

## 6. Risico's voor de foto's en hoe we ze afvangen

| Risico | Maatregel |
| :--- | :--- |
| Crash of stroomuitval tijdens opslaan | Altijd schrijven naar `<naam>.ltcbewerk.part` → groottecontrole → pas op het allerlaatst `media.vervang(...)` (atomair met herhalen bij Windows-lock). |
| Verlies van datum, tijd of GPS | ExifTool `-tagsFromFile bron -all:all` in sessie; bestandsdatum (`mtime`) terugzetten met `os.utime`; na opslaan controleren of `DateTimeOriginal` nog aanwezig is. |
| **Dubbel draaien na `-tagsFromFile`** *(gevonden bij meting!)* | `-Orientation#=1` **ná** `-all:all` zetten bij opnieuw gecodeerde foto's (want pixels zijn dan al rechtop), en na opslaan `Orientation` teruglezen. |
| Generatieverlies bij herhaald bewerken | Eerste keer origineel eenmalig veilig naar `quarantaine/Bewerkt-origineel/<rel>`; elke volgende aanpassing rendert opnieuw vanaf die kopie. |
| Wegbladeren of app sluiten tijdens opslaan | Achtergrond-wachtrij met nieuwste-wint per bestand; bij afsluiten (net als bij acties) waarschuwen als `wachtrij_bezig() > 0`. |
| Windows-virusscanner houdt bestand vast | Bestaande `media.vervang()` probeert `os.replace` tot 8× met pauze; als het mislukt blijft het origineel onaangeroerd en staat `.part` veilig klaar. |
| `Bewerkt-origineel` te vroeg leeggegooid | Duidelijk aparte submap in `quarantaine` (en in het Quarantaine-scherm expliciet markeren dat je daarmee "Terug naar origineel" verliest). |
| Verliesvrij video-knippen verschuift op keyframe | Melding tonen in het scherm: *"Afgerond op dichtstbijzijnde beeld (0:09,4 – 0:40,2)"*, net als LosslessCut. |
| HEIC/HEVC-compatibiliteit op telefoon/browser | Verliesvrij video-knippen/draaien houdt HEVC intact. Voor HEIC eerst kiezen tussen terugschrijven als HEIC of JPEG (open vraag 1). |

---

## 7. Fasering

- **v1 (kleine, snelle basis):**
  - `kern/bewerken.py` (mengvorm-opslag, achtergrond-wachtrij, `Bewerkt-origineel`, batch `Ctrl+Z`, ExifTool-sessie)
  - Foto: WebGL2-preview (belichting, contrast, verzadiging, warmte), 90° draaien (verliesvrij via EXIF), bijsnijden + rechtzetten, auto-verbeteren, voor/na (`\`), terug naar origineel
  - Video: inkorten verliesvrij (`-c copy`), 90° draaien (`-display_rotation`), geluid uit (`-an`), stilstaand beeld opslaan
- **v2 (verfijning & extra gemak):**
  - Frame-precies video-knippen met voortgangsbalk (en optie "sneller met alle kernen")
  - Instellingen kopiëren / plakken naar andere foto's (batch)
  - `pyvips` overwegen als 100–200 MP telefoonfoto's merkbaar traag opslaan
- **Later (alleen als je het echt mist):**
  - Vervagen / vlekken wegwerken (retoucheren)
  - Kleurcurven / hooglichten & schaduwen apart (zwaardere shader)
  - Histogram in het zijpaneel

---

## 8. Open vragen voor Idries

1. **HEIC-foto's opslaan als HEIC of als JPEG?**  
   Gemeten op deze laptop (12 MP): terugschrijven als HEIC duurt **10,0 s** (6,6 MB), opslaan als JPEG **7,2 s** (2,0 MB) en opent overal direct — maar verandert de extensie van `.heic` naar `.jpg`. Wat heeft je voorkeur?
2. **`Bewerkt-origineel` in de gewone quarantaine of apart?**  
   In de gewone quarantaine (`quarantaine/Bewerkt-origineel/...`) kun je het zelf zien en opruimen, maar als je alles tegelijk leegt verlies je "Terug naar origineel" op eerdere bewerkingen. Wil je een eigen waarschuwing/map hiervoor?
3. **Video inkorten standaard verliesvrij (0,2 s) op keyframe?**  
   Soms scheelt dat 0,5–2 s bij het beginpunt, maar het is 70× sneller en zonder kwaliteitsverlies. Is "standaard verliesvrij + vinkje frame-precies in v2" goed?
4. **Bijsnijden: `Cropper.js` (MIT, 15 kB, battle-tested) of eigen vanilla overlay (~150 regels)?**  
   `Cropper.js` mag volgens de licentie en is bewezen stabiel, maar is één lokaal JS-bestandje extra in `static/`.
5. **Auto-verbeteren direct in v1?**  
   Een simpele automatische contrast-/witbalans-knop (histogram stretch + zachte verzadiging) is ~20 regels code. Liever meteen in v1 of pas later?

---

## 9. Besluiten en controle door Claude (22 dec 2026)

**Keuzes van Idries:**
- Opslaan: **vervangen**; het origineel gaat naar de quarantaine (`Bewerkt-origineel/`). Dat is model (d).
- HEIC: opslaan **als JPEG**.
- Video inkorten: **standaard verliesvrij** (op het sleutelbeeld). Frame-precies knippen komt later.
- **Automatisch verbeteren** zit al in v1.

**Keuzes van Claude:**
- `Bewerkt-origineel` wordt een aparte submap van de quarantaine. Het Quarantaine-scherm meldt dat je "Terug naar origineel" kwijt bent als je die submap leegt.
- Voor bijsnijden komt **Cropper.js** (MIT) als lokaal bestand in `static/`, met bronvermelding.

**Gecontroleerd en klopt:** Naar telefoon zoekt bij `oud_bekend` (`acties/alle.py`, `_bekend`) ook in de quarantaine. Daardoor wordt de oude telefoonversie veilig vervangen: eerst gaat `.ltcnieuw` erop, pas daarna gaat de oude weg. De routes onder `/api/kijk/` vallen niet onder `KIJK_MAG`.

**Gat dat in het bouwplan moet worden opgelost:**
1. **Verliesvrij draaien kan dezelfde bestandsgrootte opleveren.** Dat geldt voor de EXIF-`Orientation` en voor video met `-display_rotation -c copy`. Naar telefoon vergelijkt naam + grootte, ziet dan geen verschil en zet de gedraaide versie niet over. Oplossing: na elke opslag controleren of de grootte veranderd is. Zo niet, dan een klein XMP-veld bijschrijven (bijv. `XMP-xmp:MetadataDate`) zodat de grootte wel verandert. Hiervoor komt een test.
2. **HEIC naar JPEG verandert de naam** (`.heic` wordt `.jpg`). Het recept, de batch voor Ctrl+Z en "Terug naar origineel" moeten die naamwissel aankunnen. De nieuwe `.jpg` moet een vrije naam krijgen (`bestanden.vrije_naam`), zodat er niets wordt overschreven. Op de telefoon wordt de oude `.heic` alleen weggehaald omdat de laptop hem kent (de uitzondering van 17 dec, na proef + Uitvoeren). Dit wordt gecontroleerd met een proef met de telefoon.
3. **Wordt de mtime teruggezet, dan moeten de caches het bestand expliciet vergeten.** Het gaat om `media.NA_SCHRIJVEN`, `thumbs/` en `werkmap/kijken/`. Hiervoor komt een test met een gelijke grootte en mtime.
