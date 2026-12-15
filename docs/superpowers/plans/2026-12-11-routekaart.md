# Routekaart LTC-app — 11 dec 2026

**Doel:** telefoon en laptop altijd betrouwbaar gelijk, en zelf snel kunnen sorteren. Idries sorteert zelf; de app maakt het
veilig (proef, logboek, ongedaan, nooit wissen/overschrijven). Claude: Snapchat-metadata, bouwen, twijfelgevallen.
**Werkwijze:** vóór elk nieuw onderdeel eerst referenties zoeken (open source, bestaande patronen) — skill `referenties-eerst`.

## A. Basis betrouwbaar (eerst)
- [x] A1 (gebouwd; getest nep- én echte telefoon 11 dec) Vernieuwen: alleen op telefoon bewerkt (laptop onveranderd sinds momentopname) → telefoonversie wint, laptopversie naar quarantaine (akkoord Idries 11 dec)
- [x] A2 (gebouwd; getest nep- én echte telefoon 11 dec: 6 verplaatst, lege mappen opgeruimd) "Telefoon is leidend" voor de eerste synchronisatie (zelfde foto, andere plek → laptop verplaatst mee)
- [x] A3 (echte telefoon 11 dec: telefoonversie in _Opruimen/Vervangen door laptop/<tijd>/) Fix "telefoonversie bewaren vóór overschrijven" testen op echte telefoon (proeftuin)
- [ ] A4 Venstertests echte app (2e keer openen, sluiten tijdens actie)

## B. Echte bibliotheek synchroniseren
- [ ] B1 Idries: galerij fixen (niet meer slepen via Verkenner)
- [ ] B2 Meting (`meting.bat` + `meting/vergelijk.py`) → cijfers bespreken
- [ ] B3 Synchroniseren met proef + akkoord; daarna 405 nieuwe foto's (4–8 dec)

## Stand 12 dec
- Echte synchronisatie gedaan: Vernieuwen eerste keer (527 naar quarantaine, 260 elders op telefoon, 112 Dubai opgehaald), Hongkong 392 + 3 gesorteerd (bibliotheek 6263).
- WhatsApp optie A gebouwd (alleen wat de Galerij toont; Documents met metadata; oude namenlijst telt niet voor WhatsApp): 1902 opgehaald, staan in import.
- WhatsApp buiten trip -> `<jaar>/WhatsApp` (keuze B, wachtkamer tot datumherstel).
- Volgorde (Idries): 1) app functioneel + nieuwe telefoon compleet (Galerij-check), 2) oude telefoon (Redmi Note 14, 3100 foto's) ALLEEN LEZEN: config met Exporteren/Vernieuwen geblokkeerd, importeren kwijtgeraakte foto's, D3 datums herstellen, daarna export naar nieuwe telefoon, 3) sorteerscherm + handleiding.

## C. Sorteerscherm (eerst samen ontwerpen)
Wensen: filteren per jaar/maand; selecteren van datum tot datum → in tripmap; veel foto's tegelijk selecteren;
metadata in groep (datum, tijdzone, plaats/land); mappen hernoemen, samenvoegen, in andere map zetten; trip-, dag- en
gewone mappen duidelijk verschillend. Elke mapwijziging = verplaatsing (ook naar telefoon, niet opnieuw pushen) + `trips.json`.
Referenties onderzoeken: digiKam (tijdlijn, datum-bereik, geo), Immich (tijdlijn + selecteren in web-UI),
PhotoPrism, Shotwell; selectie-patronen van Google/Apple Foto's.

## D. Metadata
- [ ] D1 Snapchat: `memories_history.json` → datum/GPS in bestand, UTC → plaatselijke tijd via GPS (voorbeeld van Idries nodig)
- [ ] D3 Datums herstellen vanaf oude telefoon (Redmi Note 14): zelfde foto (inhoud) met goede datum daar → datum overnemen in bibliotheek, met proef (idee Idries 11 dec)
- [ ] D2 WhatsApp/zonder datum: groep aanpassen (datum, tijdvak, plaats, trip) via ExifTool, met proef en ongedaan
Referenties: bestaande open-source Snapchat-memories-scripts (GitHub), ExifTool `-AllDates` verschuiven, `-geotag`.

- [x] Foto's die elders op de telefoon staan (Galerij-albums Pictures/Gallery/owner/…, _Opruimen/3) gaan nooit naar quarantaine en worden niet dubbel geëxporteerd (11 dec; albums davao/OG/vogel)

## E. Meerdere telefoons (voorstel)
- Eén bibliotheek. Alleen de huidige telefoon krijgt de gesynchroniseerde kopie.
- Oude/andere telefoon = alleen importbron via "Nieuwe foto's": dubbelen herkend op inhoud, herkomst ("bron: oude telefoon")
  vastgelegd als gegeven en filter — geen aparte mappen per telefoon in de bibliotheek (anders dubbel/versnipperd).
- Momentopnames zijn al per toestel (serienummer). Import tijdelijk in `_Import telefoon/<toestel>/`.

## F. Terugvinden en vangnet
- [ ] F1 Register: elk bestand ooit gezien (inhoud-vingerafdruk, pad, bron, historie) → "waar is deze foto gebleven?"
- [ ] F2 Back-up naar externe schijf instellen
Referenties: dupeGuru / Czkawka (dubbelen-UX), digiKam-database, restic (back-up-ideeën).

## Tijden (besluit 11 dec)
Tijdtest op Redmi: Xiaomi Galerij toont foto's met de kloktijd zoals geschreven (negeert tijdzone), video's altijd in de
tijdzone waar de telefoon nu is (ook met Keys:CreationDate+tz). Japan: 1271 goed, 10× +08:00, 9× +01:00, 12 zonder datum.
Besluit Idries: nu niets aan foto's veranderen; tijden goed tonen (ook video's, via GPS-tijdzone) wordt een eis voor de eigen
galerij-app. Testmap `Pictures/LTC_tijdtest` op telefoon nog naar `_Opruimen`.

## G. Galerij-app (later, niet nu)
Eerst open source vergelijken voordat er iets gebouwd wordt: Immich, Fossify Gallery, Aves, LibrePhotos, PhotoPrism.
Vraag: is een eigen app nodig, of volstaat een bestaande (eventueel aangepast)?

## Open onderzoeksvragen
1. Welke sorteer-/selectiepatronen werken het best voor duizenden foto's (tijdlijn, datum-bereik, sleep-selectie)?
2. Hoe slaan digiKam/Immich trips/albums op zonder bestanden te dupliceren — past dat bij "mappen = trips"?
3. Welke open-source Snapchat-scripts zijn betrouwbaar (tijdzone, video's) en mogen we hergebruiken (licentie)?
4. Hoe tonen galerij-apps de tijd (telefoon-tijdzone vs. opname-tijdzone) — oorzaak "verkeerde" tijd Japan?
