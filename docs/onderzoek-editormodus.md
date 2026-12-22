# Onderzoeksopdracht: bewerkmodus in LTC Foto's

**Voor:** Antigravity (Opus: onderzoek en verslag). **Branch:** `onderzoek-editor` in `C:\Users\Idrie\ltc-app-werk`.
**Resultaat:** alleen een verslag `docs/onderzoek-editormodus-verslag.md`, plus eventueel een meetscript in `tools/meet_bewerken.py`. **Geen** wijzigingen aan de app zelf.

## Wat Idries wil (in zijn woorden samengevat)
LTC Foto's (`kijken.pyw`, poort 8766, `static/kijken.*`) krijgt naast de kijkstand een **bewerkmodus**. Daarin gaat het niet om rustig kijken maar om snel foto's en video's bewerken. Het moet net zo vlot blijven als nu:
- Wie niets bewerkt, drukt op → en staat meteen bij de volgende foto. Er is geen wachttijd en er verschijnt geen dialoog.
- Elke bewerking is **ongedaan te maken**: per foto (stap terug, of terug naar het origineel) en ook later nog met Ctrl+Z, zoals weggooien nu werkt.
- Alles werkt met het toetsenbord (pijltjes, sneltoetsen) en reageert direct.

## Harde grenzen (niet onderhandelbaar)
Uit `OVERDRACHT.md` en de skill `foto-en-telefoonbeheer`:
- **Nooit overschrijven en nooit wissen.** Een origineel mag nooit verloren gaan. Wat weg moet, gaat naar de quarantaine (`quarantaine/Weggegooid/...`, zoals `kern/bibliotheek.py` → `weggooien`).
- De bibliotheek blijft lokaal. Er komen geen datummappen bij, alleen de bestaande mapstructuur.
- Datum, tijd en GPS (EXIF/XMP, video `creation_time`) moeten na het bewerken **gelijk blijven**. De hele app sorteert daarop.
- Naar telefoon herkent bestanden aan **naam + grootte**. Het dubbelenzoeken gebruikt dHash. Leg uit wat een bewerkt bestand daarmee doet.
- Antwoord in het verslag in eenvoudig Nederlands.

## Onderzoeksvragen
1. **Opslagmodel (de belangrijkste vraag).** Vergelijk minstens deze vier:
   - (a) **niet-destructief**: een bewerkingslijst in een zijbestand (JSON of XMP), en het beeld wordt bij het tonen opnieuw opgebouwd. Zo werken Lightroom, darktable en digiKam-versies;
   - (b) een **nieuwe kopie** `naam (bewerkt).jpg` naast het origineel;
   - (c) **vervangen**, waarbij het origineel eerst naar de quarantaine gaat (`Bewerkt-origineel/...`) en Ctrl+Z het terugzet;
   - (d) een mengvorm, bijvoorbeeld (a) tijdens het werk en bij "klaar" (c).

   Geef per model: veiligheid (past het bij "nooit overschrijven"?), wat de telefoon en de Xiaomi- of Fossify-galerij ervan zien, dubbelen, schijfruimte, snelheid, en hoe ongedaan maken werkt. Geef een duidelijk advies.
2. **Welke bewerkingen zijn het waard voor versie 1?**
   - Foto: bijsnijden en rechtzetten, draaien, belichting, contrast, verzadiging, warmte, automatisch verbeteren, en misschien vervagen of retoucheren.
   - Video: inkorten (begin en eind), draaien, geluid uit, een stilstaand beeld opslaan.

   Wat is **verliesvrij** mogelijk? Denk aan JPEG draaien of bijsnijden met jpegtran of de EXIF-orientation, en video knippen met `ffmpeg -c copy` op keyframes. Wat vraagt opnieuw coderen? Wat doe je met **HEIC** (terugschrijven als HEIC met pillow-heif, of als JPEG) en met **HEVC**-video?
3. **Snelheid.**
   - Hoe toon je een bewerking direct? Opties: CSS-filters of WebGL/canvas op het schermformaat in WebView2, of de server rendert een voorbeeld op schermformaat.
   - Hoe zorg je dat **het voorbeeld en het eindresultaat gelijk zijn**? CSS-filterwiskunde is iets anders dan Pillow `ImageEnhance`.
   - Waar render je op volle grootte? Kijk naar Pillow, pyvips (libvips) en OpenCV, op de achtergrond in een wachtrij zodat → nooit wacht.
   - Wat gebeurt er als je wegbladert terwijl een bewerking nog wordt opgeslagen?
   - **Meet** op de laptop van Idries (HP, Windows 11, 2–4 kernen, ExifTool en ffmpeg al aanwezig). Gebruik de testbestanden uit de demo of eigen gegenereerde bestanden, nooit de echte bibliotheek. Meet de tijd voor het opslaan van een 12 MP JPEG, een 12 MP HEIC en het inkorten van een video van 1 minuut, zowel verliesvrij als opnieuw gecodeerd.
4. **Ongedaan maken.** Hoe ziet de bewerkingsgeschiedenis eruit: per foto, per sessie, en met de bestaande batch-Ctrl+Z (`kern/bibliotheek.py` → `ongedaan`, `_bewaar_batch`)? Wat gebeurt er na het herstarten van de app?
5. **Werkwijze en scherm.** Kijk hoe snelle editors met het toetsenbord werken:
   - Lightroom Develop, Google Foto's, Apple Foto's, Windows Foto's;
   - darktable, digiKam;
   - FastStone, XnView, ImageGlass, nomacs.

   Stel een indeling voor (schuifregelaars, voor/na met een toets, sneltoetsen). Licht ook het wisselen tussen kijken en bewerken toe: toets `E` of een knop.
6. **Bestaande bouwstenen (zie skill `referenties-eerst`).** Zoek JS-editors en bibliotheken (bijv. filerobot-image-editor, tui.image-editor, Cropper.js, glfx.js) en Python-bibliotheken (Pillow, pyvips, pillow-heif, jpegtran/`jpegtran-cffi`, ExifTool `-tagsFromFile`). Kijk ook naar LosslessCut als voorbeeld voor video.

   Noteer per kandidaat: licentie (MIT/BSD/Apache is bruikbaar, van GPL alleen ideeën), onderhoud, grootte en of het past bij vanilla JS en pywebview zonder bouwstap. Zet de bevindingen ook in `docs/referenties.md`.
7. **Inpassen in de bestaande code.**
   - Welke nieuwe routes zijn nodig?
   - De kijkstand blokkeert POST-routes, behalve wat in `KIJK_MAG` staat in `app.py`. Welke routes moeten daarbij?
   - Wat komt in `kern/` (bijvoorbeeld `kern/bewerken.py`)?
   - Hoe raakt het `metacache`, `_MAPCACHE`/`_vergeet_map` en miniaturen in de cache?
   - Wat verandert er in Naar telefoon of Vernieuwen?

## Opbouw van het verslag
1. Advies in 5 regels: welk opslagmodel, welke bewerkingen in v1, welke techniek voor het voorbeeld en voor het opslaan.
2. Vergelijkingstabel van de opslagmodellen.
3. Meetresultaten met de tijden.
4. Voorstel voor het scherm, als tekstschets, met sneltoetsen.
5. Technisch ontwerp: bestanden, functies met signaturen, routes, gegevensformaat van de bewerkingslijst, en het pad voor ongedaan maken.
6. Risico's voor de foto's en hoe je ze afvangt.
7. Fasering: v1 / v2 / later.
8. Open vragen voor Idries (maximaal 5).

## Grenzen voor deze opdracht
- Alleen `docs/onderzoek-editormodus-verslag.md`, `docs/referenties.md` en eventueel `tools/meet_bewerken.py` toevoegen of wijzigen.
- Niet aankomen: `data*/`, `config*.json`, `trips*.json`, `.venv/`, `_archief/` en de echte Fotobibliotheek. Meten doe je in een tijdelijke map.
- Push de branch `onderzoek-editor`. Claude controleert het verslag en schrijft daarna het bouwplan.
