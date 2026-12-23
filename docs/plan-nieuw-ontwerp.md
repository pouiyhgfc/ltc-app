# Plan: nieuw ontwerp LTC-app en LTC Foto's (23 dec 2026)

**Doel:** dezelfde rust en soepelheid als de Claude-app, maar met een eigen gezicht en eigen iconen. Alleen uiterlijk en gevoel; knoppen, stappen en veiligheid blijven werken zoals nu.

## Uitgangspunten
- **Niet kopiëren:** geen code, lettertypen, iconen of logo's van Claude/Anthropic. Wel dezelfde ontwerpprincipes: warme tinten, veel ruimte, dunne lijnen, weinig kleur, korte bewegingen.
- **Blijft:** warm zwart + oranje, het eigen LTC-logo, vaste zones uit `static/UI-LEESMIJ.md`, vanilla JS, volledig offline, vanaf 560 px breed.
- **Regel die verandert:** "geen webfonts" wordt "geen webfonts van internet". Lettertypen en iconen komen als lokaal bestand in `static/`, met hun licentie erbij.

## Bouwstenen
| Onderdeel | Keuze | Licentie |
|---|---|---|
| Letters gewone tekst | Inter (variabel, 1 woff2) | OFL-1.1 |
| Letters titels | Source Serif 4 (variabel, 1 woff2) | OFL-1.1 |
| Iconen knoppen | Phosphor `@phosphor-icons/core` 2.1.1: regular, fill voor "aan" | MIT |
| Eigen iconen | zelf getekend, zie fase 2 | eigen werk |
| Beweging | gewone CSS en View Transitions, geen bibliotheek | - |

Afgewezen: `Caho1/open-claude-ui`. Er staat MIT op, maar het is gemaakt door de Claude-desktopapp uit te pakken en te ontleden. Ook is het vooral React/Tailwind, wat wij niet gebruiken.

## Fase 1: voorbeeld kiezen (Claude)
Drie schermen als klikbaar voorbeeld: Start, Bibliotheek, LTC Foto's met bewerkpaneel. In twee richtingen:
- **A. Rustig warm:** dicht bij nu, meer lucht, titels met schreef, bijna geen randen.
- **B. Studio:** foto centraal, zwevende afgeronde panelen, kleinere iconenbalk.
Idries kiest; pas daarna wordt er gebouwd.

## Fase 2: eigen iconen (Claude)
Ongeveer 14 iconen op een raster van 24 x 24, lijn 1,75, afgeronde einden, één kleur (die van de tekst) met een zachte vulling van 17% in dezelfde tint; geen oranje in iconen: Start, Ophalen, Sorteren, Nakijken, Naar telefoon, Bibliotheek, Trips, Albums, Quarantaine, Back-up, Datums, Bewerken, en twee grotere tekeningen voor "map is leeg" en "alles klaar". De rest komt uit Phosphor. Ze vervangen alle emoji en losse tekens (🗑 📁 ✎ ↻ enz.).

## Fase 3: fundament (Claude)
- `static/thema.css`: alle maten op één plek: afstanden 4/8/12/16/24/32, hoeken 6/10/16, drie schaduwen, tekstmaten 12/13/15/18/24/32, tijden 80/150/240 ms en twee bewegingscurves.
- `static/iconen.svg` (één bestand) en `icoon(naam)` in `gedeeld.js`; `app.py` levert woff2 en svg met het juiste type.
- Tests: geen verzoek naar buiten; geen emoji meer in `static/`; contrast van tekst minstens 4,5:1.

## Fase 4: schermen omzetten (Antigravity of Sonnet)
Volgorde: 1. LTC Foto's, 2. zijbalk en Start, 3. Bibliotheek, 4. Trips, Datums en Nakijken, 5. stappen (Ophalen t/m Naar telefoon) en Onderhoud. Na elk scherm: tests, schermafbeeldingen op 100% en 150% en op 560 px.

**Beweging:** knop reageert binnen 80 ms (iets kleiner bij indrukken); panelen schuiven in 240 ms; foto groeit vanuit de miniatuur naar groot; lijsten faden zacht aan de rand; laden toont een rustige glans. Bladeren met pijltjes krijgt **geen** animatie, want dat moet direct blijven. "Minder beweging" in Windows zet alles uit.

## Fase 5: controle (Claude)
Hele testreeks, laden van een map met 300+ foto's niet langzamer dan nu, veiligheidsstappen (proef, bevestigen, uitvoeren) onveranderd, daarna naar de laptop.

## Extra, alleen als Idries het wil
Licht thema (crème) naast donker.

## Keuze van Idries (23 dec)
- **Start en Bibliotheek: stijl A.** **Foto bewerken: stijl B** (foto schermvullend, zwevende panelen).
- Iconen in één kleur. Wit met oranje vindt hij lelijk. Oranje alleen voor de hoofdknop en voor wat gekozen is.
- Toegevoegd door Claude: knop "Panelen verbergen" in het bewerkscherm, omdat de panelen over de foto liggen.
- Ontwerp: https://claude.ai/artifact/1Ze3EmkiBNP1SDTy64JM3x (pagina "Gekozen ontwerp").
