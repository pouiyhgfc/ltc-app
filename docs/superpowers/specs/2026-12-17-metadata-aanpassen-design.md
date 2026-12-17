# Metadata aanpassen in Bibliotheek — ontwerp (17 dec 2026)

**Waarom.** Sommige bestanden hebben geen of een verkeerde datum/plek (9 drone-video's uit Davao, `download.jpeg`,
WhatsApp-foto's met alleen een ontvangstdatum). Idries wil ze zelf goedzetten, in de Bibliotheek, op dezelfde
veilige manier als de rest: proef → uitvoeren → Ctrl+Z.
Idries: "gewoon gaan uitwerken en terug melden als je iets nodig hebt" — de keuzes hieronder zijn Claude's calls.

## Wat Idries ziet
- Bibliotheek, selectie maken (bestaande selectie), knop **Gegevens aanpassen**.
- Paneel met: **Datum** (leeg = niet veranderen), **Tijd** (leeg = eigen tijd houden), **Plek overnemen van**
  (lijst van foto's mét GPS in deze map; leeg = niet veranderen), **Plaats** en **Land** (tekst, optioneel).
- Knop **Proef**: tabel per bestand oud → nieuw. Knop **Uitvoeren**: schrijft, ververst het raster stil.
- **Ctrl+Z** zet de originele bestanden terug (zoals bij verplaatsen/weggooien).

## Regels (Claude's calls)
- Tijd leeg: elk bestand houdt zijn eigen kloktijd; heeft het er geen, dan 12:00 plus 1 minuut per bestand
  (op naam), zodat de volgorde in de galerij klopt. Tijd ingevuld: die tijd, plus 1 seconde per volgend bestand.
- Tijdzone: van de gekozen plek (GPS), anders van de tijdzone-trips op die dag, anders van de eigen GPS van het
  bestand, anders Nederland. Foto: lokale tijd + `OffsetTimeOriginal`; video: UTC in QuickTime + lokaal met
  offset in `Keys:CreationDate` (zelfde tags als Datums herstellen).
- Plek: GPS van de gekozen foto wordt **overschreven** (dit is een bewuste keuze van Idries, anders dan de
  automatische Locaties-actie die alleen lege plekken vult). Plaats/Land → `XMP:City` / `XMP:Country`.
- Veiligheid: vóór het schrijven gaat een kopie van het origineel naar quarantaine `Voor metadata/<zelfde mappen>`
  (nooit overschrijven: bestaat die al, dan een naam met ` (2)`). Bestandsdatum = nieuwe datum.
  Grootte veranderd sinds de proef → overslaan. Alleen bestanden binnen de bibliotheek; max. 2000 per keer.
- Ctrl+Z: de aangepaste versie gaat naar quarantaine `Ongedaan metadata/…`, de kopie terug op de oude plek.
  Er wordt niets gewist of overschreven.
- Drone-bestanden (`DJI_`): de app negeerde hun datum altijd. Nieuw: als er een `Keys:CreationDate` mét
  offset in staat (die zet alleen deze functie / Datums herstellen), geldt die als lokale tijd.

## Niet nu
- Plek kiezen op een kaart of zoeken op plaatsnaam (geen internet nodig houden; later).
- Tijdzone uit de dichtstbijzijnde GPS-foto voor de automatische acties (aparte klus).
