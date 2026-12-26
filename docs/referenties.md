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
