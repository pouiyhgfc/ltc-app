# UI-LEESMIJ — zo werkt de schermindeling van de LTC-app

Voor wie (mens of AI) aan `static/` verder bouwt. Lees dit, dan hoef je de rest niet eerst door te spitten.

## Spelregels (niet onderhandelbaar)
- Alleen `static/` aanpassen (plus `tests/ui_test.py` als een test mee moet). Nooit `data*/`, `config*.json`,
  `trips*.json`, `.venv/`, `_archief/` of `*.py` buiten `tests/`.
- Geen `/api`-adressen veranderen. Geen bibliotheken, CDN's of letters van internet: de app werkt offline. Letters staan lokaal in `static/*.woff2`.
- Tekst Nederlands, kort en gewoon.
- Elke actie die bestanden verandert loopt via `ActieFlow` (`gedeeld.js`):
  Controleren → Proefdraaien → Bevestigen → Uitvoeren → Nacontrole. Nooit zelf uitvoeren of een stap overslaan.
- Werkt vanaf 560 px breed zonder horizontale schuifbalk; de zijbalk blijft naast de inhoud.
- Testen alleen met de demo: `python app.py --demo --geen-browser --poort 18900`.
  Nooit `start-echt-meekijken.bat`, `start-fotobeheer.bat` of poort 8765 (echte bibliotheek).
- Stijl: vanilla JS, Nederlandse namen, compact, korte commentaren met datum (`// 17 dec: ...`) waar iets verandert.
  Geen extra lagen of "voor de zekerheid"-code.

## Bestanden
| Bestand | Wat |
|---|---|
| `index.html` | geraamte: zijbalk (`#nav-hoofd`, `<details id="onderhoud">`, `#lampen`) + `<main id="scherm">` |
| `gedeeld.js` | `API`, `el`, `vul`, `claim`, lampjes, bouwstenen (`Kop`, `Statusregel`, `kortbaar`), `ActieFlow`, panelen (`DatumsPaneel`, `TwijfelPaneel`, `TripsPaneel`, `LogboekPaneel`, `QuarantainePaneel`), `openPaneel` |
| `kalender.js` | `KalenderBij(veld)` of `KalenderBij(van, tot)`: eigen kalender bij een gewoon datumveld; stip = die dag heb je foto's |
| `dubbelen.js` | scherm Dubbele foto's (`kern/dubbelen.py` zoekt op de achtergrond) |
| `schermen.js` | `SCHERMEN`-register, navigatie `gaNaar`, schermen (`StartScherm`, `StappenScherm`, `BibliotheekScherm`), App herstarten |
| `zoeken.js` | `Zoek`: zoekbalk, snelkeuzes en resultaatkop van LTC Foto's; `kijken.js` tekent het raster (`bron` = map of zoekopdracht) |
| `gedeeld.css` | gedeelde onderdelen, zone-maten (`--werkbalk-h`, `--status-h`, `--status-h-kort`) en zone-klassen |
| `app.css` | indeling zijbalk, sticky schermkop, Start, horizontale stappenbalk, Bibliotheek en smalle schermen (`<= 559px`) |
| `thema.css` | kleuren, letters en vaste maten van het ontwerp (23 dec): `--a1..6` afstanden, `--r1/--r/--r3/--r-rond` hoeken, `--t1..6` tekst, `--snel/--midden/--rustig` + `--curve` beweging, `--zweef` panelen over een foto |
| `iconen.svg` | alle iconen in één kleur; gebruik `icoon("naam", maat, label?)` uit `gedeeld.js`. Geen emoji of losse tekens als icoon |

Opnieuw tekenen zonder dat het beeld verspringt: `const plek = onthoudPlek(bak, blok, foto)` vóór het tekenen, `plek()` erna (`gedeeld.js`).

## Vaste zones (het idee)
Niets mag vanzelf verschuiven als je klikt of selecteert. Daarom heeft elk scherm vaste zones die er
**altijd** zijn, ook leeg; alleen de inhoud wisselt.

| Zone | Bouwsteen / klasse | Maat / gedrag |
|---|---|---|
| Kop | `Kop(titel, uitleg, ...onder)` → `header.schermkop` | direct in `main` blijft hij bovenaan staan bij scrollen; hoofduitleg max. 2 regels |
| Werkbalk | `.zone-werkbalk` + `kortbaar(tekst, teken)` + `aria-label` | `--werkbalk-h` (`3.2rem`), altijd 1 regel; onder `@container (max-width: 620px)` blijft alleen `teken` zichtbaar |
| Statusregel | `Statusregel(cls)` → `r.zet(soort, tekst, knop?)` | `--status-h` (`3.6rem`), met `.een-regel` → `--status-h-kort` (`2.4rem`); zonder argumenten leeg |
| Teller | `.teller` | `tabular-nums`, `min-width: 13.5ch`, duwt naastliggende knoppen niet opzij |
| Verborgen houden | `.onzichtbaar` | `visibility: hidden; pointer-events: none;` (ruimte blijft, i.p.v. `hidden`) |
| Inhoud die laadt | `min-height`, `aspect-ratio`, vaste kaartplekken (`.kaart.plek`) | geef vooraf ruimte zodat laden/pollen niets verschuift |

Vuistregels:
- Iets tijdelijk niet tonen? Gebruik `.onzichtbaar` (`visibility: hidden`), niet `hidden` of `display: none`.
- Lettergewicht of rand verandert bij "actief"? Zet altijd dezelfde randbreedte (bijv. `2px solid`) en wissel alleen de kleur.
- Herteken in polling alleen als de gegevens echt veranderden (zie de `sleutel`-check in `StappenScherm` en `StartScherm`), anders valt een klik weg.

## Zo voeg je een scherm toe
1. **Nieuw scherm met eigen interface**: schrijf een functie in `schermen.js`:
   ```js
   async function VoorbeeldScherm() {
     const actief = claim(main);
     const status = Statusregel();
     const vak = el("div", { class: "inhoud" });
     vul(main, Kop("Voorbeeld", "Eén zin wat je hier doet."), status, vak);
     const d = await API.get("/api/...");          // bestaand adres; geen nieuwe verzinnen zonder backend
     if (!actief()) return;                          // gebruiker zit al op een ander scherm
     status.zet("goed", "Geladen.");
   }
   ```
   En voeg één regel toe aan `SCHERMEN` in `schermen.js`:
   ```js
   voorbeeld: { label: "Voorbeeld", groep: "hoofd", maak: () => VoorbeeldScherm() },
   ```
   De zijbalk, geldige hash (`#voorbeeld`) en klikafhandeling werken dan vanzelf.
2. **Nieuw actiescherm** (bestanden wijzigen? Altijd via `ActieFlow`!):
   Zet alleen één regel zonder `maak` in `SCHERMEN` (`groep: "hoofd"` of `"onderhoud"`):
   ```js
   mijnactie: { label: "Mijn actie", groep: "onderhoud" },
   ```
   `gaNaar` roept dan vanzelf `openPaneel(main, "mijnactie")` → `ActieFlow(main, "mijnactie")` aan.
3. Draai daarna `tests/ui_test.py` en controleer 560 px, 720 px en 1280 px zonder horizontale schuifbalk.

## Namen die tests gebruiken (niet hernoemen)
`data-scherm` = `start importeren exporteren bibliotheek trips logboek quarantaine plat locaties datumherstel dagmappen`,
`data-stap` = `ophalen sorteren nakijken klaar bijwerken backup` (+ `.stapnaam`), `data-kaart` = `nieuw naar_telefoon veranderd`,
`#herstart`, `#werk`, `.telkaart`, `.bibbalk`, `.bibbalk strong`, `.raster .foto`, `.foto.gekozen`, `.fotovak`, `.dag`,
`.bib .melding`, `.boom button`, `table.trips`, `[data-k="naam|van|tot"]`, `.trips-melding(.goed)`, `.tw-kop h2`,
`.groot`, en knoppen met de tekst `Proefdraaien` / `Uitvoeren` / `Opslaan` / `Verplaats` / `Weggooien` / `Ongedaan maken` /
`Twijfelgevallen` / `Naar vernieuwen` / `Weghalen`.
Let op: in `#werk` moet de **eerste** `.melding` de hoofdmelding van `ActieFlow` zijn (test leest `"Gelukt…"`). En `tests/ui_test.py` zoekt exacte kop `"Nieuwe foto's"` naast `#werk h2` `"Nieuwe foto's ophalen"`.

## Ontwerpkeuzes (17 dec)
- **Start** blijft bovenaan in de zijbalk en toont altijd 3 vaste kaartplekken (`.kaart.plek` zonder `data-kaart` als er geen actie is).
- **Vernieuwen** staat als aparte knop rechts in de kop van `Nieuwe foto's`, zodat de stappenbalk strikt `1 Ophalen → 2 Sorteren → 3 Nakijken → 4 Klaar` blijft (en `#werk` / Start-kaart naar `"vernieuwen"` blijft werken).
- **Back-up** blijft tweede stap in `Naar telefoon`.
- **Meldingen** gebruiken overal de vaste `Statusregel` in het scherm zelf in plaats van een losse zwevende toast rechtsonder.

## Testen
```
python -m pytest -q
python tests/ui_test.py            # klikt de hele route door (demo), screenshots in screenshots/
```
Nodig: `pip install pytest playwright`, `python -m playwright install chromium`, en `exiftool` op het pad.

## Twee apps tegelijk (30 dec)
De LTC-app en LTC Foto's zijn twee programma's op dezelfde foto's. Houd je hieraan:
- **Iets verplaatsen, vervangen of terugzetten in de bibliotheek:** binnen `with SLOT(cfg):` (`kern/bestanden.py`). Een gewone `threading.Lock` geldt maar in één app.
- **Een nieuwe knop die foto's verandert:** eerst `_eis_rustig(app)`; die ziet ook een actie in het andere venster.
- **Welke dag is deze foto:** altijd `media.datum(..., ctx.tijdzone_trips())`. `ctx.trips()` zegt alleen in welke map hij hoort.
- **Ctrl+Z:** via `ongedaanMaken()` uit `gedeeld.js`; kijk of er een `vraag` terugkomt.
- **Een scherm dat bestanden toont:** `bijTerugkomst(ververs)`, dan klopt het als je terugkomt uit de andere app.
