# Opdracht voor Antigravity: LTC Foto's soepeler en handiger (19 dec 2026)

**Lees eerst:** `docs/antigravity-fasen.md` → "Vaste spelregels" (gelden hier ook) en
`docs/superpowers/specs/2026-12-18-kijkstand-design.md` (incl. "Wijziging 19 dec").
Het scherm staat in `static/kijken.html`, `static/kijken.js`, `static/kijken.css`; de klik-test in `tests/kijk_ui_test.py`.
Opus: werk eerst elke taak hieronder uit in kleine stappen (functie, toets, test) bovenaan `docs/antigravity-verslag.md`. Gemini: voert ze uit, één commit per taak.

## Werkwijze
- Werkmap `C:\Users\Idrie\ltc-app-werk` (nooit `C:\Users\Idrie\fotobeheer`). `git fetch` en `git switch -c kijkstand-3 origin/main`. Push alleen `kijkstand-3`, nooit `main`.
- `<python>` = `C:\Users\Idrie\fotobeheer\.venv\Scripts\python.exe`. Na elke commit groen: `<python> -m pytest -q`, `<python> tests\ui_test.py`, `<python> tests\kijk_ui_test.py`.
- In het echt bekijken: `<python> kijken.pyw --demo --poort 18911`. Nooit poort 8765/8766.

## Grenzen
- Alleen deze bestanden: `static/kijken.html`, `static/kijken.js`, `static/kijken.css`, `tests/kijk_ui_test.py`, `docs/antigravity-verslag.md`. Niet `app.py`, `kern/`, `kijken.pyw`, `gedeeld.*`, `schermen.js`.
- Alleen bestaande adressen (`/api/bib/boom`, `/api/bib/map`, `/api/thumb`, `/api/kijk/*`, POST `/api/bib/weggooien`, `/api/bib/ongedaan`, `/api/bib/map/weggooien`). Mis je iets van de server: niet zelf bouwen, schrijf het in het verslag onder "nodig van Claude".
- Geen libraries of CDN. Teksten Nederlands, kort. Bestaande toetsen en tests blijven werken; tests nooit afzwakken.
- Volledig scherm loopt via `schakelVolscherm()` (gebruikt `window.pywebview.api.volscherm` in het app-venster). Die route houden; geen `requestFullscreen` als enige weg.
- `localStorage` alleen binnen try/catch, alleen voor kleine voorkeuren.

## Taken (in deze volgorde)
1. **Beeld past altijd bij het venster.** Foto en video vullen de hele vrije ruimte (venster min bovenbalk en filmstrip), ook na het vergroten/verkleinen van het venster (`resize` → opnieuw passend). Smal venster: mappenlijst inklapbaar (knop ☰), bovenbalk mag over twee regels.
2. **Inzoomen beter.**
   - Dubbelklik = zoom 1× ↔ 2,5× rond het klikpunt (volledig scherm blijft op F en de knop ⛶).
   - Scrollwiel en touchpad-knijpen (wheel met `ctrlKey`) zoomen soepel rond de cursor; korte CSS-overgang (≈120 ms).
   - Toets **1** = 100% (echte pixels; origineel laden), **0** = passend, **+/−** blijven.
   - Ingezoomd: pijltjes verschuiven het beeld in plaats van bladeren; slepen blijft.
   - Kort zoompercentage in beeld ("250%"), verdwijnt na 1 s.
   - Bij inzoomen altijd het origineel laden (bestaat al: `img.wissel`), en het beeld blijft op dezelfde plek staan als het origineel binnenkomt.
3. **Volledig scherm verbeteren.** In volledig scherm: zwarte achtergrond, bovenbalk en filmstrip verborgen; ze komen terug bij muisbeweging en verdwijnen na 2 s stilstand (cursor ook). Esc of F = terug.
4. **Videospeler mooier en soepeler.**
   - Eigen balk (bestaat) groter en duidelijker, voortgang vloeiend (`requestAnimationFrame` tijdens afspelen).
   - Boven de tijdlijn een tooltip met de tijd waar de muis staat.
   - Shift+←/→ = 5 s terug/vooruit; ←/→ blijven bladeren. Toets **K** = afspelen/pauze (naast spatie).
   - Knop 🔁 herhalen. Volume en dempen onthouden (`localStorage`).
   - Video past in het venster (`object-fit: contain`), ook in volledig scherm; dubbelklik op video = volledig scherm.
5. **Handige extra's.**
   - **I** = infopaneel rechts: naam, datum + tijd, map, GPS (als er is), afmeting in pixels (van het geladen beeld), video ja/nee. Alleen gegevens die al binnen zijn.
   - **R** = beeld 90° draaien (alleen weergave, bestand blijft gelijk), terug bij bladeren.
   - **S** = diavoorstelling (elke 3 s volgende foto; video's speelt hij af en gaat daarna door); Esc of S stopt.
   - **H** = filmstrip verbergen/tonen.
   - **?** = overzicht van alle toetsen (klein venster, Esc sluit).
6. **Raster sneller en fijner.**
   - Schuif of knoppen S/M/L voor de grootte van de miniaturen (onthouden).
   - Pijltjestoetsen bewegen door het raster (focus), Enter opent, Delete gooit weg (bestaat).
   - Laatste map en scrollpositie onthouden bij opnieuw openen van de app.
   - `content-visibility: auto` per dag-blok; `decoding="async"` op miniaturen; filmstrip niet elke keer helemaal opnieuw bouwen bij bladeren (alleen markering verschuiven).
   - Foto's ±2 vooruit laden (groot-miniatuur), video's niet.
7. **Hele uiterlijk en de knoppen verbeteren** (vrije hand binnen de grenzen, stijl blijft passen bij de LTC-app: zelfde kleuren uit `thema.css`).
   - Elke knop reageert direct: duidelijke hover-, ingedrukt- (`:active`), focus- en uit-stand (disabled); korte overgangen (≈100 ms).
   - Eén vaste set knoppen met icoon + korte tekst, tooltip met de sneltoets ("Weggooien (Delete)").
   - Bovenbalk opnieuw indelen: links terug + mappad, midden teller, rechts acties (weggooien, info, draaien, diavoorstelling, volledig scherm, Verkenner); knoppen die niet van toepassing zijn (bv. draaien bij video) verbergen.
   - Tijdens laden altijd iets zichtbaar (kleine laadindicator op beeld of miniatuur), nooit een lege of bevroren indruk; knop uit tijdens een lopende actie zodat dubbelklikken niets dubbel doet.
   - Mappenlijst: geopende map duidelijk gemarkeerd, jaren in- en uitklapbaar, aantallen rechts uitgelijnd, lege mappen grijs met "0".
   - Lege toestanden en meldingen netjes (pictogram + één zin), toasts consistent onderaan.
   - Rustige spacing en typografie; werkt ook op 125%/150% Windows-schaal.
8. **Stroeve dingen opruimen.** Loop zelf de app door met een grote map (≥ 300 foto's: maak die in de test met kopieën) en noteer in het verslag wat hapert; los op wat binnen de grenzen kan.

## Tests (in `tests/kijk_ui_test.py`, per taak erbij)
Minimaal: knoppen hebben een disabled-stand tijdens een actie (weggooien-knop disabled tot het antwoord binnen is); venster kleiner → beeld past nog (breedte ≤ podium); dubbelklik → `transform` bevat `scale(2.5`; toets 1 → origineel geladen; I opent infopaneel met de bestandsnaam; R draait (`rotate(90deg)` in style); S wisselt na ≈3 s de teller; ? toont het overzicht; Shift+→ zet `currentTime` ≈ +5 s; rastergrootte L → miniaturen groter dan bij S; geen paginafouten. Bestaande controles blijven.

## Klaar
Testuitslag + "niet gedaan / twijfel / nodig van Claude" in het verslag, branch `kijkstand-3` gepusht. Idries meldt Claude "kijkstand-3 klaar".
