# Bibliotheek: selecteren zoals de Verkenner + verwijderen met Delete (17 dec 2026)

**Waarom.** Idries vindt selecteren onhandig (alleen klik/shift-klik) en kan geen foto's weggooien.
**Goedgekeurd door Idries (17 dec):** selecteren als Windows Verkenner; Delete -> quarantaine, terug met Ctrl+Z.

## Gedrag
- Klik = alleen deze foto. Ctrl+klik = erbij/eraf. Shift+klik = reeks vanaf de vorige klik (vervangt de selectie; met Ctrl erbij).
- Slepen in het fotovak (> 5 px) = rechthoek; alles wat hij raakt is geselecteerd (met Ctrl: erbij).
- Klik op een dagkop = die hele dag (met Ctrl: erbij). Ctrl+A = alles in de map. Esc = selectie leeg. Dubbelklik = groot.
- **Delete** = geselecteerde foto's naar `<quarantaine>/Weggegooid/<zelfde mappen als in de bibliotheek>`; geen vraag vooraf,
  wel melding "N weggegooid. Ctrl+Z zet ze terug." **Ctrl+Z** (en de knop Ongedaan maken) = laatste stap terug.
- Toetsen werken alleen op het Bibliotheek-scherm, niet in invoervelden en niet als een foto groot open staat.

## Regels
Nooit wissen of overschrijven (`veilig_verplaatsen`, logboek). Weggooien is een verplaatsing: Naar telefoon zet de
telefoonkopie daarna in `_Opruimen` (bestaand gedrag). Niet tijdens een lopende actie (bestaande 409-bewaking).

## Afgewezen
Windows-prullenbak: te grote video's slaat Windows over en wist ze direct.

## Bouw
- `kern/bibliotheek.py`: `weggooien(cfg, paden, log) -> {"gedaan": n}`; zelfde batch als `verplaats`, dus `ongedaan` werkt.
- `app.py`: `POST /api/bib/weggooien {paden}`.
- `static/schermen.js` (BibliotheekScherm): nieuw selectiemodel, rechthoek, toetsen; `static/app.css`: rechthoek + dagkop klikbaar.
- Tests: pytest (weggooien, ongedaan, buiten bibliotheek geweigerd, map in quarantaine gelijk aan bibliotheek) en ui_test
  (slepen selecteert, Delete gooit weg, Ctrl+Z zet terug, Ctrl+A, dagkop).
