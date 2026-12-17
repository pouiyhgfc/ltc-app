# Antigravity-verslag (fasen 1 t/m 5)

## Fase 1 — Opruimen zonder gedrag te veranderen (`opruimen`)

### Plan
1. `kern/bibliotheek.py`: ongebruikte import `trips as tripsmod` weg + oude docstring bijwerken (100% zeker via AST/grep).
2. `kern/venster.py`: ongebruikte import `os` weg (100% zeker via AST).
3. `kern/sorteren.py`: ongebruikte constante `WA_MAP` weg + verouderde docstring `maak_plan` bijwerken (100% zeker: 1 hit).
4. `static/gedeeld.css`: dode `.twijfel`/`.tw-beelden`/`.tw-tekst`-regels + mediaquery weg (100% zeker: vervangen door `.tw`).
5. `static/app.css` & `static/thema.css`: dubbele `.melding.let`-regels weg (100% zeker: overschreven in `gedeeld.css`/`thema.css`).
6. `static/schermen.js`: regel 1 commentaar bijwerken naar huidige schermnamen; `sleepSelectie` en `toonGroot` uit `BibliotheekScherm` halen (100% gelijk gedrag).
7. `kern/bibliotheek.py`: dubbele batch-opslag in `verplaats`/`weggooien` naar `_bewaar_batch`.
8. `app.py`: `_eis_rustig(app)` voor dubbele taakcheck, `_mappen(ctx)` en `_maak_thumb` uit `maak_handler` (176 r.) halen.
9. Overgeslagen wegens "Niet voor Antigravity": `kern/locaties.py` (`import io`, `maak_plan`) en `acties/vernieuwen.py` (`_items`).
