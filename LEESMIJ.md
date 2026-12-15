# LTC-app (met Fotobeheer)

Eigen programma voor Idries' laptop. Eerste onderdeel: Fotobeheer (telefoon ↔ laptop, sorteren, bibliotheek ordenen).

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

## Met je echte bestanden (pas na de demo, samen met Claude)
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

## Testen (voor Claude)
`zelftest.bat` (schrijft `zelftest.log`), en in de cloud ook `python tests/ui_test.py screenshots` en `python tests/ui_monkey.py`
