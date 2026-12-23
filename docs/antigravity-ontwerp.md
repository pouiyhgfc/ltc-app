# Opdracht Antigravity: schermen omzetten naar het nieuwe ontwerp

**Branch:** maak `ontwerp-schermen` vanaf `origin/ontwerp` in `C:\Users\Idrie\ltc-app-werk`.
**Werkwijze:** eerst Opus een kort stappenplan in `docs/antigravity-verslag.md`, dan Gemini bouwen. Eén commit per taak, tests groen na elke taak.
**Lees eerst:** `static/UI-LEESMIJ.md` en `docs/plan-nieuw-ontwerp.md` (vooral "Keuze van Idries").

## Voorbeelden (leidend voor uiterlijk)
- Plaatjes: `docs/ontwerp/start-en-bibliotheek.png`, `docs/ontwerp/foto-en-iconen.png`.
- Exacte maten en kleuren staan inline in `docs/ontwerp/start.html`, `bibliotheek.html` en `foto-bewerken.html`. Dat zijn ontwerpbestanden: niet kopiëren naar de app (`x-dc`, `sc-for` en `_blob` werken daar niet), wel de waarden overnemen via de variabelen in `static/thema.css`.
- Teksten en aantallen in het voorbeeld zijn voorbeeldgegevens. De app toont de echte.

## De basis is al klaar
`thema.css` (kleuren, letters, maten, knoppen), `iconen.svg` met `icoon("naam", maat, label?)`, menu-iconen, `tests/test_ontwerp.py`. In HTML-bestanden: `<svg class="icoon" width="20" height="20" aria-hidden="true"><use href="/static/iconen.svg#i-naam"></use></svg>`. Namen: zie de `id`'s in `iconen.svg`. Mist er een icoon, schrijf dat in het verslag; geen emoji als noodoplossing.

## Taken
### 1. LTC Foto's: foto bekijken en bewerken (stijl B)
- Foto over het hele venster, bediening in zwevende panelen (`--zweef`, `--zweefrand`, `--schaduw2`, `--r-rond`): linksboven terug + map + teller, rechtsboven Panelen verbergen, Info, Dia, Volledig scherm, Verkenner, Help en Weggooien; onderaan de filmstrip.
- **De hele foto moet zichtbaar blijven** (`contain`, zoals nu), dus niet afsnijden zoals in het voorbeeld. Zwarte randen mogen.
- Bewerken: gereedschapsbalk boven de filmstrip (Licht en kleur, Bijsnijden, Draaien, Origineel tonen, Auto) en rechts het paneel met schuifjes en "Terug naar origineel". Bij video: de knipbalk en videoknoppen in hetzelfde paneel.
- Panelen verbergen: knop en toets **Tab**. Dan blijven alleen de foto en de knop om ze terug te halen zichtbaar. Onthouden zolang het venster open is.
- Tijdens slepen aan een schuif worden de andere panelen doorzichtiger (30%), zodat je de foto beter ziet.
- Tijdens **bijsnijden** mag geen paneel over het kader liggen: dan de foto kleiner tonen in de vrije ruimte.
- De videobalk mag niet onder de filmstrip of de gereedschapsbalk vallen.
- Kleiner dan 760 px breed: het paneel onderaan over de volle breedte, inklapbaar.

### 2. LTC Foto's: mappen en raster (stijl A)
Mappenlijst en raster zoals `bibliotheek.html`: titel met schreefletter, aantal en periode eronder, dagkoppen, foto's met hoek `--r1`. S/M/L, map weggooien en zoeken blijven. Lege map: icoon `leeg`.

### 3. LTC-app: Start en zijbalk (stijl A)
- Titel zegt wat er te doen is, bijvoorbeeld "Er staan 6 nieuwe foto's klaar"; niets te doen: "Alles staat goed" met icoon `klaar`. Zonder telefoon: "Sluit je telefoon aan" met icoon `kabel`. Alle bestaande toestanden (geen, toestaan, verbonden, fout, tellen, "veranderd") blijven bestaan.
- "Laatst bekeken": vijf miniaturen van de laatst geopende map in Bibliotheek. Map onthouden in `localStorage` (try/catch), foto's via het bestaande `/api/bib/map`. Geen map bekend of map weg: blok niet tonen.
- Lampjes: de acht blijven bereikbaar, maar ingeklapt onder Onderhoud. Alleen oranje en rood staan altijd zichtbaar onderin de zijbalk.

### 4. LTC-app: Bibliotheek (stijl A)
Indeling zoals `bibliotheek.html`. Mapnamen tonen zonder dubbel jaar en jaartal-voorvoegsel ("Filipijnen (Davao)"), gegroepeerd per jaar, submappen ingesprongen; de volledige naam in de tooltip. De gekozen-balk zweeft onderin en verschijnt alleen bij een keuze: aantal, Verplaatsen (met de bestaande maplijst), Gegevens, Weggooien, keuze wissen. Slepen, Shift+klik, Delete en Ctrl+Z werken precies als nu.

### 5. LTC-app: overige schermen
Trips, Datums, Locaties, Nakijken, Nieuwe foto's, Naar telefoon, Quarantaine en Logboek: dezelfde koppen, kaarten, knoppen, afstanden en iconen. Indeling en teksten blijven. **Aan de stappen Controleren, Proefdraaien, Bevestigen, Uitvoeren en Nacontrole verandert niets**, ook niet aan wanneer een knop aan of uit staat.

### 6. Afronden
Haal de `xfail` weg bij `test_geen_emoji` in `tests/test_ontwerp.py`: die moet nu gewoon slagen. Ongebruikte CSS weg.

## Beweging
Knoppen `--snel`; panelen en balken in- en uitschuiven `--rustig` met `--curve`; miniatuur 3% groter bij aanwijzen. Bladeren met de pijltjes krijgt **geen** animatie. `prefers-reduced-motion`: alles uit. Geen `backdrop-filter`: dat maakt video en slepen traag.

## Regels
- Oranje alleen voor de belangrijkste knop (hooguit één per scherm) en voor wat gekozen is. Iconen altijd in de tekstkleur.
- Alleen `static/`, `tests/ui_test.py`, `tests/kijk_ui_test.py`, `tests/test_ontwerp.py` (alleen de `xfail`) en `docs/antigravity-verslag.md`. Niet aankomen: `*.py` in de hoofdmap, `kern/`, `acties/`, `data*/`, `config*.json`, `trips*.json`, `.venv/`.
- Bestaande `id`'s, sneltoetsen en `/api`-adressen blijven. In `static/bewerken.js` blijven de beeldformules (shader, `kader`, `teken2D`) en het opslaan ongewijzigd.
- Tests mogen meeveranderen als een knop verhuist, maar wat ze controleren wordt niet minder. Schrijf elke testwijziging in het verslag.
- Knoppen minstens 40 px hoog, elke icoonknop een `aria-label` en tooltip met sneltoets, contrast minstens 4,5:1.
- Controleer op 560 px breed en op 125% en 150% schaal. Alleen testen met de demo.

## Klaar
`node --check` op alle js, `tests/test_ontwerp.py`, `tests/ui_test.py` en `tests/kijk_ui_test.py` geslaagd; schermafbeeldingen van elk scherm in `screenshots/` (staat niet in git) met de paden in het verslag; branch `ontwerp-schermen` gepusht. Claude controleert en zet het op de laptop.
