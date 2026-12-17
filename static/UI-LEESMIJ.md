# UI-LEESMIJ — zo werkt de schermindeling van de LTC-app

Voor wie (mens of AI) aan `static/` verder bouwt. Lees dit, dan hoef je de rest niet eerst door te spitten.

## Spelregels (niet onderhandelbaar)
- Alleen `static/` aanpassen (plus `tests/ui_test.py` als een test mee moet). Nooit `data*/`, `config*.json`,
  `trips*.json`, `.venv/`, `_archief/` of `*.py` buiten `tests/`.
- Geen `/api`-adressen veranderen. Geen bibliotheken, CDN's of webfonts: de app werkt offline.
- Tekst Nederlands, kort en gewoon.
- Elke actie die bestanden verandert loopt via `ActieFlow` (gedeeld.js):
  Controleren → Proefdraaien → Bevestigen → Uitvoeren → Nacontrole. Nooit zelf uitvoeren of een stap overslaan.
- Werkt vanaf 560 px breed zonder horizontale schuifbalk; de zijbalk blijft naast de inhoud.
- Testen alleen met de demo: `python app.py --demo --geen-browser --poort 18900`.
  Nooit `start-echt-meekijken.bat`, `start-fotobeheer.bat` of poort 8765 (echte bibliotheek).
- Stijl: vanilla JS, Nederlandse namen, compact, korte commentaren met datum (`// 17 dec: ...`) waar iets verandert.
  Geen extra lagen of "voor de zekerheid"-code.

## Bestanden
| Bestand | Wat |
|---|---|
| `index.html` | geraamte: zijbalk + `<main id="scherm">` |
| `gedeeld.js` | `API`, `el`, `vul`, `claim`, lampjes, bouwstenen (hieronder), `ActieFlow`, panelen (Datums, Twijfel, Trips, Logboek), `openPaneel` |
| `schermen.js` | schermen (Start, stappenschermen, Bibliotheek), navigatie `gaNaar`, App herstarten |
| `gedeeld.css` | gedeelde onderdelen + **zone-maten en zone-klassen** |
| `app.css` | indeling zijbalk/schermen, half scherm |
| `thema.css` | **alleen kleuren** (donker, accent `--accent` #e2834a) |

## Vaste zones (het idee)
Niets mag vanzelf verschuiven als je klikt of selecteert. Daarom heeft elk scherm vaste zones die er
**altijd** zijn, ook leeg; alleen de inhoud wisselt.

| Zone | Bouwsteen / klasse | Maat |
|---|---|---|
| Kop (titel + uitleg, max. 2 regels; direct in `main` blijft hij staan bij scrollen) | `Kop(titel, uitleg, ...onder)` → `header.schermkop` | — |
| Werkbalk (één regel, knoppen korten in tot een teken als het smal wordt) | klasse `.zone-werkbalk`, knoptekst met `kortbaar(tekst, teken)` + `aria-label` | `--werkbalk-h` |
| Statusregel (meldingen; vaste hoogte, nooit `hidden`) | `Statusregel(cls)` → `r.zet(soort, tekst, knop?)` | `--status-h`, `.een-regel` → `--status-h-kort` |
| Teller (breedte verandert niet met het getal) | klasse `.teller` (tabular-nums, min-width) | 16ch |
| Inhoud die laadt | geef vooraf ruimte: `min-height`, `aspect-ratio`, of `visibility:hidden` i.p.v. `hidden` | — |

Vuistregels:
- Iets tijdelijk niet tonen? `visibility: hidden` (ruimte blijft), niet `hidden`/`display:none`.
- Tekst die van lengte wisselt in een rij met knoppen: vaste `min-width` of `.teller`.
- Lettergewicht of rand verandert bij "actief"? Zet de rand altijd en verander alleen de kleur.
- Herteken alleen als er echt iets veranderde (zie de `sleutel`-check in `StappenScherm`), anders valt een klik weg.

## Zo voeg je een scherm toe
1. Schrijf in `schermen.js` een functie, bijvoorbeeld:
   ```js
   async function VoorbeeldScherm() {
     const actief = claim(main);
     const status = Statusregel();
     vul(main, Kop("Voorbeeld", "Eén zin wat je hier doet."), status, el("div", { class: "inhoud" }));
     const d = await API.get("/api/...");          // bestaand adres; geen nieuwe verzinnen zonder backend
     if (!actief()) return;                          // gebruiker zit al op een ander scherm
     status.zet("goed", "Geladen.");
   }
   ```
2. Zet het in de zijbalk + navigatie (zie "Stand van zaken": straks één regel in `SCHERMEN`).
3. Verandert het bestanden? Dan geen eigen knoppen maar `ActieFlow(container, "actienaam")`.
4. Draai `tests/ui_test.py` en controleer op 560 en 1280 px.

## Namen die tests gebruiken (niet hernoemen)
`data-scherm` = `start importeren exporteren bibliotheek trips logboek plat locaties datumherstel dagmappen`,
`data-stap` = `ophalen sorteren nakijken bijwerken backup` (+ `.stapnaam`), `data-kaart` = `nieuw naar_telefoon veranderd`,
`#herstart`, `#werk`, `.telkaart`, `.bibbalk`, `.bibbalk strong`, `.raster .foto`, `.foto.gekozen`, `.fotovak`, `.dag`,
`.bib .melding`, `.boom button`, `table.trips`, `[data-k="naam|van|tot"]`, `.trips-melding(.goed)`, `.tw-kop h2`,
`.groot`, en knoppen met de tekst Proefdraaien / Uitvoeren / Opslaan / Verplaats / Weggooien / Ongedaan maken /
Twijfelgevallen / Naar vernieuwen.
Let op: in `#werk` moet de **eerste** `.melding` de hoofdmelding van `ActieFlow` zijn (test leest "Gelukt…").

## Testen
```
python -m pytest -q
python tests/ui_test.py            # klikt de hele route door (demo), screenshots in screenshots/
```
Nodig: `pip install pytest playwright`, `python -m playwright install chromium`, en `exiftool` op het pad.

---

## Stand van zaken (branch `ui-vaste-zones`, 17 dec) — HIER VERDER
Opdracht van de gebruiker: vaste zones (geen layout shift) + nieuwe zijbalk. Plan goedgekeurd. Antwoorden op open
vragen zijn er niet gekomen; daarom deze keuzes (vraag de gebruiker gerust als je twijfelt):
Start blijft bovenaan; Vernieuwen wordt een knop in de werkbalk van "Nieuwe foto's"; Back-up blijft in "Naar telefoon".

Klaar:
- [x] Bouwstenen `Kop`, `Statusregel`, `kortbaar` (gedeeld.js) en zone-CSS + maten (gedeeld.css). Nog nergens gebruikt.

Te doen, in deze volgorde, elk als eigen commit (niet pushen, niet mergen naar main):
1. **Schermregister + zijbalk** (`schermen.js`, `index.html`, `app.css`, `thema.css`)
   - `const SCHERMEN = { naam: { label, groep: "hoofd" | "onderhoud", maak? } }`; zonder `maak` → `openPaneel(main, naam)`.
     Volgorde hoofd: Start, Nieuwe foto's (`importeren`), Bibliotheek, Trips, Naar telefoon (`exporteren`).
     Onderhoud: Datums herstellen (`datumherstel`), Locaties aanvullen (`locaties`), Alles in jaarmappen (`plat`),
     Dagmappen opheffen (`dagmappen`), Logboek (`logboek`), daarna de bestaande `#herstart`-knop.
   - `index.html`: knoppen weg; `<details class="onderhoud" id="onderhoud"><summary>Onderhoud</summary> <button id="herstart">…</details>`
     vóór `#lampen`. JS zet de hoofdknoppen vóór `#onderhoud` en de onderhoudknoppen vóór `#herstart`.
     `<details>` standaard dicht; open hem als het huidige scherm in "onderhoud" zit. De "Later / Nieuw onderdeel"-knop vervalt.
   - `gaNaar`: `SCHERMEN[naam]` gebruiken, één generieke `.catch` → "Dit scherm kon niet laden"; startscherm-check
     `SCHERMEN[hash] ? hash : "start"` (vervangt de lange `in {…}`-lijst).
   - CSS: summary als zijbalkknop met ▸/▾; half scherm: zijbalk 150 px onder 760 px; de stapel-breakpoint
     `max-width: 560px` → `559px` (eis: vanaf 560 px zijbalk ernaast).
   - `tests/ui_test.py` regel 60: `"Importeren en sorteren"` → `"Nieuwe foto's"`.
2. **Kop overal**: `el("header", {class:"schermkop"|"actie-kop"}, …)` vervangen door `Kop(...)` in Start, StappenScherm,
   Bibliotheek, ActieFlow, Datums, Trips, Logboek. CSS: `main` padding-top 0; `main > .schermkop { position: sticky; top: 0;
   z-index: 3; padding-top: 1.6rem; padding-bottom: .8rem }`; achtergrond in thema.css (`var(--achter)`), net als `.bibbalk`.
   Oude `.actie-kop`-regels opruimen.
3. **Bibliotheek** (`BibliotheekScherm`): rechterkant **één keer** opbouwen in vaste volgorde:
   `h3.bibnaam` (één regel, "Kies links een map") → `div.bibbalk.zone-werkbalk` (teller `strong.teller`, select
   `flex: 1 1 8rem; min-width: 5rem; max-width: 280px`, knoppen met `kortbaar("Verplaats","→")`, `("Weggooien","✕")`,
   `("Ongedaan maken","↶")` + `aria-label`; uit als er geen map open is) → `p.bibhulp` (één regel, ellipsis) →
   `Statusregel("een-regel")` (vervangt `.melding hidden`; blijft binnen `.bib`) → `div.fotovak` = het enige dat scrolt.
   `tekenMap(m)` vult dan alleen naam, opties van de select en de inhoud van de fotovak (`vak.replaceChildren`).
   Haal `kies`, `kiesDag`, `teken`, `zetTelling`, het slepen (mousedown op vak, één keer) en `haalWeg` uit `tekenMap`
   naar schermniveau; **logica zelf niet veranderen**. `vernieuw` bewaart/zet `vak.scrollTop` (nu `main.scrollTop`, dat
   scrolt niet). Ctrl+A/Esc gebruiken `teken()` i.p.v. `.bibbalk strong` direct. "Laden…" komt in de fotovak.
   Test eist: na Delete is `.fotovak` hetzelfde element en verschijnt er geen "Laden…".
   CSS: `.bib` onder 860 px één kolom (boom boven, `max-height: 25vh`), rechterkant `display:flex; flex-direction:column;
   min-height:0`, `.fotovak { flex:1; overflow-y:auto; min-height:0 }`; `.bibbalk` niet meer sticky.
4. **ActieFlow + Trips**:
   - `.stappen` als grid van 5 gelijke kolommen, rand altijd 2px (alleen kleur wisselt), tekst ellipsis.
   - `melding` → `Statusregel()`; `toon(soort, tekst, knop)` → `melding.zet(soort, tekst, knop ? knopNaar(knop) : null)`.
     Houd hem als eerste `.melding` in de container (vóór `let_op`).
   - `voortgang` en `knopStop`: `style.visibility` i.p.v. `hidden` (ruimte blijft). `knopProef` krijgt klasse `proef`
     met `min-width` voor "Opnieuw proefdraaien". `.getallen { min-height: 3.6rem }`, `.vereisten { min-height: 4.5em }`.
   - Trips: `msg = Statusregel("trips-melding")` in de rij naast Opslaan (`.knoppen` met msg `flex:1`); Weghalen →
     `msg.zet("info", …)`, Opslaan → `msg.zet("goed", "Opgeslagen.")` (test: exact die tekst). Datums: ook `Statusregel`.
5. **Nieuwe foto's** (`StappenScherm`): verticale stationslijn → horizontale `ol.stappenbalk` in de kop
   (`Kop(titel, uitleg, werkbalk)`), `grid-template-columns: repeat(N, minmax(0,1fr))`, per stap halte + naam + één regel
   (ellipsis, `title`). Klassen `.stap .halte .stapnaam .regel .werk .open .wacht` houden (thema.css kleurt ze).
   Stappen importeren: `ophalen` (naam "Ophalen"), `sorteren`, `nakijken`, `klaar` ("Klaar": regel "Alles staat in je
   bibliotheek" of "Nog niet klaar"; opent een paneel met knoppen naar Bibliotheek en Naar telefoon; geen actie).
   Wachtend op telefoon: regel = "wacht op telefoon" (test zoekt die tekst in `[data-stap="ophalen"]`).
   `vernieuwen` uit de stappen; wordt knop "Vernieuwen" rechts in de werkbalk (uit zonder telefoon, `aria-pressed` als
   open). `SCHERM_VAN.vernieuwen` blijft `importeren`, dus "Naar vernieuwen" en de Start-kaart blijven werken.
   TITELS: importeren → "Nieuwe foto's", exporteren → "Naar telefoon".
6. **Start**: `.telkaart` vaste `min-height`; altijd 3 kaartplekken. Zonder telefoon of zonder wijzigingen: gedimde
   plek `div.kaart.plek` **zonder** `data-kaart` (test eist 0 `[data-kaart]` zonder telefoon) met uitgeschakelde knop.
   Alleen hertekenen als `[staat, model, nieuw, naar_telefoon, telefoon_veranderd]` veranderde.
7. **Controle**: 560 / 720 / 1280 px op alle schermen zonder horizontale schuifbalk; layout shift meten met
   `PerformanceObserver({type:"layout-shift", buffered:true})` tijdens selecteren/verplaatsen in Bibliotheek (doel ≈ 0);
   `pytest -q` en `tests/ui_test.py`; deze sectie bijwerken en de gebruiker een lijst geven van wat niet gedaan is.

Nulmeting (17 dec, vóór deze branch, Linux-VM met `exiftool`): `pytest -q` 175 geslaagd, 1 overgeslagen;
`tests/ui_test.py` route geslaagd, geen paginafouten. Na de bouwstenen-commit: zelfde uitslag.
