# Referenties (bronnen die de app gebruikt)

## Plaatsen en landen (19 dec 2026)
- **GeoNames** cities15000 (steden ≥ 15.000 inwoners), via het PyPI-pakket **geonamescache 3.0.2** (MIT). Data: CC BY 4.0, https://www.geonames.org. Omgezet naar `kern/steden.csv` (naam;lat;lon;land;inwoners), alleen gelezen. Gebruikt voor suggesties, tikfout-controle en "dichtstbijzijnde stad bij GPS" (max 50 km).
- Landnamen in het Nederlands: eigen lijst `kern/landen.txt` en `kern/landcodes.txt` (ISO-code → Nederlandse naam).

## Bewerkmodus — onderzochte bouwstenen (22 dec 2026)

Onderzocht voor de bewerkmodus in LTC Foto's (vanilla JS + pywebview, offline, zonder bouwstap).

### JavaScript (frontend)
- **filerobot-image-editor** (`scaleflex/filerobot-image-editor`) — **MIT**, actief onderhouden, zwaar (~900 kB minified / ~230 kB+ gzip, React/styled-components-ecosysteem). Wel bruikbaar als UX-inspiratie, te zwaar om in te bouwen in `static/kijken.*`.
- **tui.image-editor** (`nhn/tui.image-editor`) — **MIT**, inactief/legacy, ~184 kB+ minified (leunt op `fabric.js` en `tui-color-picker`). Afraden: geen actieve doorontwikkeling en onnodig zwaar.
- **Cropper.js** (`fengyuanchen/cropperjs`) — **MIT**, actief (v1 LTS t/m 2029, v2 Web Components), ~40–45 kB minified (~15 kB gzip), 0 dependencies, pure vanilla JS. **Sterke kandidaat** voor bijsnijden/rechtzetten (alternatief: eigen ~150 r. vanilla crop-overlay).
- **glfx.js** (`evanw/glfx.js`) — **MIT**, verlaten/gearchiveerd, ~25–30 kB (~10 kB gzip), oude WebGL1. Geen code overnemen; het *idee* (GPU-fragmentshader) past beter in ~40 regels eigen WebGL2-code die exact overeenkomt met de Python/NumPy-formule.

### Python & CLI (backend)
- **Pillow** (13.0.0, al geïnstalleerd) — **MIT-CMU**, actief. Basis voor laden, bijsnijden, rechtzetten en opslaan van JPEG/PNG/WebP.
- **NumPy** (2.4.6, al geïnstalleerd) — **BSD-3-Clause**, actief. Snel en zonder extra pakketten voor pixel-identieke belichtings-/kleurbewerking op 12 MP.
- **pillow-heif** (1.9.0, al geïnstalleerd) — **BSD-3-Clause**, actief, kant-en-klare Windows-wheels. Voor lezen en terugschrijven van HEIC/HEIF.
- **pyvips** (`libvips/pyvips`) — **MIT**, actief, streaming en zeer snel/geheugenzuinig, maar vereist losse `libvips` Windows-DLL's (`pyvips-binary`). Niet nodig voor v1; eventueel interessant in v2 voor veel 100–200 MP foto's.
- **OpenCV** (`opencv-python`) — **Apache 2.0** (wrapper MIT), actief, zwaar pakket (~40–60 MB, bundelt eigen FFmpeg/LGPL). Onnodig zwaar voor v1.
- **jpegtran-cffi** (`jbaiter/jpegtran-cffi`) / **libjpeg-turbo** (`jpegtran`) — **MIT** / **IJG + BSD-3**. `jpegtran-cffi` is weinig actief en lastig te bouwen/installeren op Windows (C-headers/DLL's); losse `jpegtran.exe` zou een extra binary zijn. Voor 90°-rotatie volstaat in v1 verliesvrije EXIF-`Orientation` via ExifTool.
- **ExifTool** (al geïnstalleerd) — **Perl Artistic 1.0 / GPL-1+**, actief. Gebruikt als los proces (`-tagsFromFile` via `kern.media.sessie` / `-stay_open`) om datum, tijd, GPS en XMP foutloos mee te kopiëren.
- **FFmpeg** (via **imageio-ffmpeg 0.8.2**, al geïnstalleerd) — **LGPL/GPL** (afhankelijk van build, alleen als los proces aangeroepen). Verliesvrij knippen (`-c copy`), geluid uit (`-an`), display-matrix rotatie (`-display_rotation`), frame-extractie en hercoderen.
- **LosslessCut** (`mifi/lossless-cut`) — **GPL-2.0-or-later** (losse Electron-app). **Geen code overnemen**; wel een goed UX- en FFmpeg-voorbeeld (verliesvrij knippen op keyframes, in/uit-punten, duidelijke melding bij keyframe-verschuiving).

## Nieuw ontwerp (23 dec 2026)

- **Phosphor Icons** (`phosphor-icons/core` 2.1.1), MIT, 6 diktes als losse SVG. Gekozen voor de knoppen.
- **Inter** en **Source Serif 4** (via Fontsource 5.3.2), OFL-1.1. Gekozen; lokaal in `static/`.
- **open-claude-ui** (`Caho1/open-claude-ui`), MIT volgens de repo, maar gemaakt door de Claude-desktopapp te ontleden, en vooral React/Tailwind. Niet gebruiken.

## Zoeken (23 dec 2026)

- **GeoNames** cities1000 via **geonamescache** (MIT; data CC BY 4.0) + streeknamen uit `rg_cities1000.csv` van **reverse_geocoder** 1.5.1 (pakket LGPL, alleen de GeoNames-data gebruikt, geen code). Samen `kern/plekken.csv.gz`, gemaakt met `tools/maak_plekken.py`.
- Taiwan staat er mager in (89 plaatsen), daarom `kern/plekken_eigen.txt` met o.a. Jiufen, Shifen en Kenting. Aanvullen mag.
- **Immich** (AGPL): alleen het idee en de meettabel van modellen gebruikt, geen code. https://docs.immich.app/features/searching
- Ronde 2: **SigLIP 2** (Google), snelle versie ViT-B-16: in de tabel van Immich 75,3% voor Nederlands bij 5,8 ms per opdracht; de zwaarste 80,1% bij 107,7 ms. Draaien met **onnxruntime** (MIT). Licentie van het model nog controleren bij het downloaden.
- Ronde 3: **RapidOCR** (Apache 2.0), werkt offline met onnxruntime.

## Auto in de foto-editor (26 dec 2026)
- Eigen recept (`berekenAutoVanPixels` in `static/bewerken.js`). Afgesteld op een steekproef echte foto's, getest op 266 foto's die daar niet bij zaten: goede foto's zelf 1,5 en 3 stops donkerder of 0,6 geler/blauwer gemaakt en gekeken of Auto terugkomt bij het origineel.
- Afgewezen na meting: een recept met Gray-Edge, blokdetectie en zonnestand (verslag van een AI-onderzoek). Veranderde goede foto's te veel en vond kunstmatige zwemen niet. Blokjes meten kan niet op een beeld van 256 px.
- Leerpunt: het lichtste 1% scheidt een avondfoto met lampen van een te donkere dagfoto. Een nacht zonder lichtpunten is er in pixels niet van te onderscheiden.

### Ronde 2: vlak, kleurzweem en nacht (26 dec 2026)
Een tweede AI-verslag (alle drempels waren schattingen, geen bron geopend) is nagemeten op 915 eigen foto's, met nagemaakte waas, fletsheid en zweem op 237 goede dagfoto's.
- **Contrast uit het verslag afgewezen:** flets werd beter (99%), maar een foto met waas in 85% van de gevallen slechter. Contrast draait om 0,5 en een heiige foto ligt daarboven, dus hij wordt nog lichter. Het recept ging ook aan bij 20% van de goede foto's (grens was 5%).
- **Gebouwd:** contrast samen met belichting, zodat zwart zakt en wit blijft staan. Waas: 98% beter, 1% slechter. Flink flets: 99% beter, 1% slechter. Goede foto's: 11% verandert, licht.
- **Kleurzweem afgewezen:** herkent 63 tot 69%, maar verandert 14% van de goede foto's (grens was 3%). Met een strengere drempel (3%) blijft er 8 tot 11% herkenning over. Ook een regressie op eigen foto's kwam bij 3 tot 5% vals alarm niet boven 70%. De kleur van het onderwerp en een zweem zijn vaak hetzelfde getal.
- **Nacht met het beeldmodel (nog niet gebouwd):** de drempels 0,04 en 0,05 uit het verslag gaan bij SigLIP 2 vrijwel nooit af. Wat wel werkt: "a photo taken at night" min "a photo taken during the day" > 0,01: alle 9 nachtfoto's zonder lampen, en 0 tot 1% van de te donker gemaakte dagfoto's. Het gaat om 1% van de foto's.

## Foto's sneller via de kabel (27 dec 2026)
- Gemeten in de logboeken: 1114 keer verplaatsen op de telefoon kostte 784 s zonder dat er iets over de kabel ging. Elke start van adb kost ~0,14 s, en verplaatsen deed er 5 per foto.
- Gekozen: één script per 100 verplaatsingen via `adb shell sh` (stdin), en `adb push -Z` / `adb pull -a -Z` met tot 80 foto's of 120 MB per keer via een verborgen tijdelijke map. Wat in een bundel niet lukt gaat daarna los, op de oude manier.
- **adbutils** (MIT, 2.12.0): goede tweede keus, maar niet nodig. Gewone adb kan veel bestanden per opdracht aan, en een extra pakket moet ook in de installer.
- Afgewezen: tar-stroom (geen controle per foto onderweg), meer overdrachten tegelijk (USB 2.0 zit al bijna vol), compressie (foto's zijn al gecomprimeerd; daarom `-Z`).
- De telefoon heeft USB 2.0: boven ongeveer 30 tot 40 MB/s komt adb daar niet. Een andere kabel helpt dus niet.
- Uitslag op de echte telefoon, per foto van 0,4 MB: erop 0,32 naar 0,11 s, ophalen 0,11 naar 0,04 s, verplaatsen 0,51 naar 0,07 s, verwijderen 0,18 naar 0,05 s. Grote foto's: 19 MB/s erop, 34 MB/s ophalen. De Galerij bijwerken duurt 10 s.
- Daarna: ook op de telefoon zelf kost elk los programmaatje tijd. De groottes worden nu per 100 foto's in één keer opgevraagd, vóór en na het verplaatsen. De tijden uit de kabeltest zijn ook de basis van `kern/tijdschatting.py`.
- Fout in 1.2.0: `adb.exe` op Windows zet `\r\n` achter elke regel ([adb-test van Google zelf](https://android.googlesource.com/platform/packages/modules/adb/+/c499eeba%5E%21/)). Daardoor herkende de app geen enkele grootte en stopte verplaatsen meteen, zonder iets te veranderen. Nu op één plek weggehaald (`_tekst`), en de nagemaakte adb doet het voortaan na. De workflow Uitgave test ook met de echte `adb.exe`.
- Test: `tests/test_kabel.py` gebruikt de echte adb met een nagemaakte telefoon; `kabeltest.bat` meet op de echte telefoon met wegwerpbestanden.

## Laptop en telefoon controleren elkaar (30 dec 2026)
- **ExifInterface van Android** (androidx 1.4.2, broncode gelezen en los gedraaid): leest na elke EXIF-lijst vier bytes "volgende lijst". Ontbreken die (piexif schrijft ze niet), dan springt hij naar een onzinplek en stopt, vóór de GPS. ExifTool en Pillow hebben er geen last van. Schrijf EXIF daarom alleen met ExifTool.
- **Video's:** Android (`MPEG4Extractor.cpp`) leest alleen `©xyz`. De app schrijft de plek nu in Keys én UserData (`©xyz`), zodat elke galerij hem ziet.
- **Medialijst van Android:** na `scan_volume` ziet Android 14 en 15 elk bestand (8673 van 8673, nagemeten in de workflow Telefoonproef). `kern/telefoonlijst.py` controleert dat na elke export.
- **Zelfde foto, andere grootte:** `kern/zelfde.py` vergelijkt de laatste 8 KB (video: ook de eerste 8 KB), want de laptop schrijft gegevens er alleen vóór of achter. Zo haalt Ophalen een WhatsApp-foto met een datum erin niet nog eens op.

