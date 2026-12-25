# De LTC-app uit de broncode draaien

Voor wie aan de app werkt. Wil je hem alleen gebruiken? Download dan de installer, zie de [README](../README.md).

## Nieuwe versie uitbrengen
1. Zet je wijzigingen op `main`.
2. GitHub > **Actions** > **Uitgave** > **Run workflow**: vul een hoger versienummer in (bijvoorbeeld 1.1.0) en kort wat er nieuw is.
3. GitHub bouwt de installer, installeert en opent hem op Windows als test, en zet hem daarna online. Gaat er iets mis, dan komt er niets online.
4. Iedereen met de app krijgt binnen een dag een balkje met **Bijwerken**.

De programmamap wordt bij een update vervangen; instellingen staan in `%LOCALAPPDATA%\LTC-gegevens` en blijven. Draai je uit git, dan blijft alles naast de code staan.

## Openen
- Eenmalig: `installeer.ps1`, daarna `maak-snelkoppeling.ps1` → snelkoppeling **LTC-app** op bureaublad en in het startmenu.
- Daarna gewoon de LTC-app openen. Problemen bij het starten staan in `ltc-app.log`.

## Proberen zonder risico (demo)
1. Eenmalig: `installeer.ps1` (Python-pakketten uit `vereisten.txt`, ExifTool, adb).
2. Dubbelklik `start-demo.bat` (of `python app.py --demo`).
   - Maakt een oefenmap `data_demo` met een nepbibliotheek, een import met lastige gevallen en een neptelefoon.
   - Je echte foto's en telefoon worden niet aangeraakt.
3. De browser opent de app op de stap die nu aan de beurt is.
   - Opnieuw beginnen: `python demo.py` (oude demo wordt opzij gezet, niet gewist).

## Met je echte bestanden (pas na de demo)
- Kopieer `config.voorbeeld.json` naar `config.json` en controleer de paden.
- Zet je trips in `trips.json` (of via het scherm Trips).
- Start `python app.py`.

## Wat er in zit
- Ophalen, Sorteren (alleen tripmappen, geen dagmappen), Datums & trips controleren,
  Twijfelgevallen, Dagmappen opheffen, Bijwerken naar telefoon, Back-up, Trips, Logboek.
- Snapchat-export en Telefoon opruimen: knoppen volgen.

## Veiligheid
Er bestaat geen wis-functie. Dubbelen gaan naar quarantaine, twijfel naar `_Twijfel`.
Elke actie eerst proefdraaien; uitvoeren kan alleen met een verse proef (max. 15 minuten oud).

## Testen
`zelftest.bat` (schrijft `zelftest.log`), en `python tests/ui_test.py screenshots` en `python tests/ui_monkey.py`

## Geen persoonlijke gegevens
De repo is openbaar. Gebruik in tests, voorbeelden en schermafbeeldingen alleen verzonnen namen, reizen en plekken, nooit je eigen mappen, data of coördinaten.
