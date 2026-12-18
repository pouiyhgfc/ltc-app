# Opdracht voor Antigravity: scherm van de kijkstand "LTC Foto's" (18 dec 2026)

**Lees eerst:** `docs/antigravity-fasen.md` → "Vaste spelregels" (gelden hier ook), daarna het ontwerp
`docs/superpowers/specs/2026-12-18-kijkstand-design.md` en in het plan `docs/superpowers/plans/2026-12-18-kijkstand.md`
de secties "Global Constraints", "Review Focus" en **Task 4**. Task 4 is jouw opdracht; taken 1–3 (server) zijn al klaar.

## Werkwijze
- Werkmap: `C:\Users\Idrie\ltc-app-werk` (nooit `C:\Users\Idrie\fotobeheer`). Eerst `git fetch` en
  `git switch -c kijkstand-scherm origin/kijkstand`. Push alleen `kijkstand-scherm`. Nooit `main`.
- Plan (max. 15 regels) bovenaan `docs/antigravity-verslag.md` als eerste commit.
- Opus: werk eerst de taak uit in kleine stappen (bestand, functie, test) in het verslag. Gemini: voert die stappen uit.
- Testen: `<python> -m pytest -q`, `<python> tests\ui_test.py` en je nieuwe `<python> tests\kijk_ui_test.py`
  (`<python>` = `C:\Users\Idrie\fotobeheer\.venv\Scripts\python.exe`). Alles groen na elke commit.
- Kijken in het echt: `<python> kijken.pyw --demo --poort 18911` (eigen venster met de demo).
  Nooit poort 8765 of 8766 (de echte apps).

## Grenzen (extra bovenop de spelregels)
- Alleen deze bestanden: `static/kijken.html`, `static/kijken.js`, `static/kijken.css`, `tests/kijk_ui_test.py`,
  `docs/antigravity-verslag.md`. Niets anders veranderen, ook niet `app.py`, `kern/`, `gedeeld.*` of `index.html`.
  Mis je iets in de server? Niet zelf bouwen: noteer het in het verslag onder "nodig van Claude" en ga door.
- Alleen de adressen uit Task 4 gebruiken. Geen POST behalve `/api/kijk/omzetten` en `/api/kijk/verkenner`.
- Geen bibliotheken van internet (geen viewer-libraries, geen CDN). Zoomen en de filmstrip zelf bouwen in vanilla JS.

## Klaar
Testuitslag + "niet gedaan / twijfel" in het verslag, branch gepusht. Idries meldt Claude "kijkstand klaar".
