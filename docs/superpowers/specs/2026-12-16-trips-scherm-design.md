# Trips-scherm (16 dec 2026)

## Waarom
Idries wil zijn reizen terugvinden als mappen met een eigen naam, zonder plaats, coördinaten of tijdzone in te vullen
(dat lukte niet: veel reizen hadden meerdere steden). Hij maakt de trips zelf; de app levert alleen het scherm en het
verplaatsen. De bibliotheek staat sinds 12 dec plat in jaarmappen.

## Doelen
- Eén overzicht van zijn trips: naam, van, tot, aantal foto's.
- Trip maken = naam + van + tot invullen. Foto's met een datum in die periode gaan in `JJJJ/JJJJ-MM Naam`.
- Datums aanpassen, naam wijzigen of trip weghalen: foto's schuiven mee (in/uit trip, naar nieuwe mapnaam, terug naar jaarmap).
- Werkt op half scherm.

## Niet-doelen
- Geen plaats/land/coördinaten/tijdzone invullen (tijdzone blijft vanzelf: GPS per foto, anders NL).
- Geen submappen (dagmappen, "Gedeeld via WhatsApp"); geen trips binnen trips als submap.
- Bibliotheek-scherm (losse foto's selecteren, metadata per groep) valt hier buiten; dat komt later.

## Anti-doelen (dan is het mislukt, ook als het werkt)
- Iets verplaatsen zonder proef, of zonder dat Idries op Uitvoeren drukte.
- Foto's uit Albums (OG, vogel, Nuttige foto's, Stage foto's) of `Screenshots & app-afbeeldingen` meeverhuizen.
- Iets wissen of overschrijven. Claude maakt zelf geen trips aan.

## Aanpak (gekozen: 1)
1. **Lijst + actie "Trips bijwerken" met proef** (gekozen). Opslaan bewaart alleen de lijst; Proefdraaien toont per trip
   wat erin/eruit gaat; Uitvoeren verplaatst. Zelfde werkwijze als de rest van de app.
2. Direct verplaatsen bij Opslaan - afgewezen: geen proef, één typfout zet honderden foto's verkeerd.
3. Trips alleen in de app (virtuele albums) - afgewezen: op telefoon/Verkenner geen tripmappen, terwijl dat het doel is.

## Ontwerp
**Gegevens.** `trips.json` blijft de lijst, per trip `{naam?, van, tot, map}`; `map` = `JJJJ/JJJJ-MM Naam` uit `van` en naam.
Oude velden (`locatie`, `tz`) worden gelezen maar niet meer getoond of gevraagd. Bij de eerste start van het nieuwe scherm:
huidige `trips.json` (Claude's voorstel van 11 dec) bewaren als `trips_voorstel_2026-12-11.json`, lijst begint leeg.

**Welke bestanden doen mee** (`kern/tripsbijwerken.py`, puur, testbaar):
- alleen bestanden direct in een jaarmap `JJJJ/` of direct in een tripmap `JJJJ/JJJJ-MM …` (patroon, ook als die trip niet
  meer in de lijst staat: dan is het een "oude tripmap");
- niet: Albums, Screenshots, mappen met `_`, bestanden in submappen van een tripmap (die blijven staan, wel gemeld);
- zonder datum: blijft staan (gemeld). Datum via `media.datum` (EXIF > naam > ...), zelfde als Sorteren.

**Doel per bestand:** de trip met `van <= dag <= tot`; bij overlap de **kortste** (Japan binnen Taiwan exchange -> Japan,
eigen map naast de exchange). Geen trip -> jaarmap van de datum. Verschilt het doel van de huidige map -> verplaatsen.
Hernoemen volgt hier vanzelf uit: oude map past bij geen trip meer, nieuwe wel -> direct oud -> nieuw.

**Uitvoeren:** `veilig_verplaatsen` (nooit overschrijven, logboek + `verplaatsingen.tsv`, telefoon volgt bij Naar
telefoon), daarna lege tripmappen opruimen (`os.rmdir`, alleen leeg; mag van Idries, 12 dec).
**Nacontrole:** opnieuw plannen moet 0 verplaatsingen geven.
**Vingerafdruk:** inhoud `trips.json` + lijst (pad, grootte, mtime) van de meedoende bestanden.

**Scherm "Trips"** (`TripsPaneel` herschreven, `static/gedeeld.js`):
- tabel: Naam · Van · Tot · Foto's (nu in de map) · knop Weghalen; onderaan een lege rij "Nieuwe trip".
- Opslaan: controleert (naam zonder `\/:*?"<>|`, van <= tot, geen twee trips met dezelfde map) en bewaart. Verplaatst niets.
- Daaronder de vaste stappen (`ActieFlow(c, "trips")`): Controleren · Proefdraaien · Uitvoeren · Nacontrole.
  Proef: per trip "+12 erin / -3 eruit", plus "terug naar jaarmap" en "blijft staan (geen datum / submap)".
- Half scherm: tabel krimpt (naam-kolom flexibel, datumvelden smal), geen horizontale schuifbalk.

**Tijdzone (gevonden bij de bouwerscheck):** Datums herstellen en Sorteren halen nu de tijdzone van foto's zonder GPS
(WhatsApp) uit de trips (`tz_voor`). Een lege lijst zou die foto's de Nederlandse tijd geven. Daarom: `trips_voorstel_2026-12-11.json`
blijft de **tijdzonebron** (`ctx.tijdzone_trips()`), los van het scherm; Idries' eigen trips hebben geen tijdzone en tellen
daarvoor niet mee. Gedrag van Datums herstellen verandert dus niet. (Later beter: tijdzone van de dichtstbijzijnde foto met GPS.)

**Raakvlakken:**
- Sorteren (import): `ctx.sorteer_trips()` geeft voortaan de trips uit de lijst, ook bij indeling `jaar`. Nieuwe foto's
  in een tripperiode gaan dan meteen in de tripmap. Lege lijst = zoals nu.
- Bibliotheek-scherm: knop "Nieuwe trip" (verplaatst zonder proef) verdwijnt; daarvoor is het Trips-scherm.
- "Alles in jaarmappen" blijft bestaan, maar waarschuwt in de uitleg dat trips dan bij de volgende Trips bijwerken terugkomen.

## Overgelaten aan de bouwer
Opmaak in de stijl van de bestaande schermen; exacte teksten; volgorde van items in de proef.

## Calls van Claude (Idries kan ze terugdraaien)
Overlap -> eigen map ernaast (kortste wint) · lijst begint leeg, oud voorstel bewaard · submappen van tripmappen blijven
staan · Bibliotheek-knop "Nieuwe trip" weg · Sorteren gebruikt de trips.
