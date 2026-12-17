# Vaste workspace-regels LTC-app (uit `docs/antigravity-fasen.md`)

## Automatisch doorwerken
- **Eigen werkmap:** werk alleen in `/home/antigravity/ltc-app-werk` (Windows-equivalent: `C:\Users\Idrie\ltc-app-werk`). Wijzig niets in `fotobeheer` (`/home/antigravity/pouiyhgfc/ltc-app`).
- **Python:** gebruik `~/venv-ltc/bin/python` (Windows: `C:\Users\Idrie\fotobeheer\.venv\Scripts\python.exe`).
- **Gestapelde branches:** fase 1 `opruimen` vanaf `main`; daarna elk op de vorige branch (`tests` → `bib-mappen` → `quarantaine` → `handleiding`). Push elke branch. Nooit `main` aanraken.
- **Plan + verslag:** zet per fase het plan (max. 15 regels) bovenaan `docs/antigravity-verslag.md` als eerste commit van de fase; vul onderaan aan het eind testuitslag en "niet gedaan / twijfel" in.
- **Stoppen alleen als:** tests rood blijven na 2 pogingen, regel 5/6/7 gebroken zou worden, of iets uit "Niet voor Antigravity" nodig is.

## Vaste spelregels
1. **Branch per fase**, kleine commits, alleen eigen branches pushen (nooit naar `main`).
2. **Eerst plan, dan bouwen** in `docs/antigravity-verslag.md`.
3. **Tests:** vóór begin en na elke commit `pytest -q` en `tests/ui_test.py`. Alles groen. Rood = terugdraaien. Tests nooit weghalen of afzwakken. Nieuwe functie = eerst falende test, dan bouwen.
4. **Alleen de demo:** `python app.py --demo --geen-browser --poort 18900`. Nooit poort 8765 of `.bat`-bestanden.
5. **Niet aankomen:** `data*/`, `config*.json`, `trips*.json`, `.venv/`, `_archief/`, `meting/`.
6. **Veiligheid is heilig:** nooit wissen of overschrijven; verplaatsen alleen via `kern.bestanden.veilig_verplaatsen` met logboek. Acties altijd via `Controleren → Proefdraaien → Uitvoeren → Nacontrole` of bestaande batch met Ctrl+Z. Niets automatisch uitvoeren.
7. **Niet veranderen:** bestaande `/api`-adressen, bestandsnamen, testnamen uit `static/UI-LEESMIJ.md`. Tekst Nederlands, kort en gewoon.
8. **Offline:** geen nieuwe pakketten, CDN's of fonts van internet.
9. **Afsluiten van een fase:** testuitslag + "niet gedaan / twijfel" in het verslag, branch gepusht, door naar de volgende.

## Niet voor Antigravity
Tijdzones en datums schrijven (ExifTool), Locaties, de telefoon/adb, Naar telefoon, Trips bijwerken-logica (`kern/datumherstel.py`, `kern/datumcheck.py`, `kern/exifsessie.py`, `kern/locaties.py`, `kern/telefoon.py`, `kern/tripsbijwerken.py`, `acties/vernieuwen.py`, en die acties in `acties/alle.py`).
