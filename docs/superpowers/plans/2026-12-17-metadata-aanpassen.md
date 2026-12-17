# Metadata aanpassen — bouwplan

> Uitvoering volgens skill taken-verdelen: Taak 1 (EXIF, veiligheid) door Claude zelf, Taak 2 (API + scherm) door een Sonnet-subagent, eindcontrole zelf.

**Goal:** In Bibliotheek datum/tijd/plek van een selectie aanpassen met proef, uitvoeren en Ctrl+Z.
**Spec:** `docs/superpowers/specs/2026-12-17-metadata-aanpassen-design.md`
**Tech:** Python 3.11 stdlib-server, ExifTool, vanilla JS. Tests: `python3 -m pytest -q`, `python3 tests/ui_test.py`.

## Global Constraints
- Spelregels uit `docs/antigravity-fasen.md` ("Vaste spelregels") gelden; niets wissen of overschrijven.
- Quarantainemappen: `Voor metadata`, `Ongedaan metadata`. Max. 2000 bestanden per keer.
- Bestaande `/api`-adressen en UI-testnamen blijven.

## Review Focus
1. Proef en uitvoeren tussen twee bewerkingen: grootte veranderd → overslaan, niet schrijven.
2. Twee keer hetzelfde bestand aanpassen: tweede kopie mag de eerste niet overschrijven; Ctrl+Z twee keer = origineel.
3. Video zonder datum (DJI) → na aanpassen leest de app de nieuwe datum terug (zelfde dag in het raster).
4. Selectie met bestanden buiten de bibliotheek of in de quarantaine → geweigerd, niets geschreven.
5. Alleen plek, geen datum → datum blijft ongewijzigd.

### Task 1: kern/metadata.py, DJI-datum, ongedaan (Claude)
**Files:** create `kern/metadata.py`, `tests/test_metadata.py`; modify `kern/media.py` (exif leest `-Keys:CreationDate`, `datum()` voor `DJI_`), `kern/bibliotheek.py` (`ongedaan` kent `{"soort":"meta","pad","kopie"}`; `inhoud` items krijgen `"tijd": "HH:MM"|None` en `"gps": [lat, lon]|None`).
**Produces:**
- `metadata.proef(cfg, tz_trips, paden, datum=None, tijd=None, plek=None, plaats="", land="") -> {"items": [{"pad","naam","grootte","oud","nieuw","tz","plek"}], "melding": str}` — `oud`/`nieuw` als `"YYYY-MM-DD HH:MM"` of None; `plek` = `{"lat","lon"}` of None. `ValueError` bij niets te doen, foute datum/tijd, pad buiten bibliotheek, > 2000.
- `metadata.uitvoeren(cfg, plan, log) -> {"gedaan": int, "fouten": [str], "melding": str}`; bewaart één batch voor Ctrl+Z.
**Tests:** proef-uitvoer (tijd houden, 12:00+min, tijd+sec), foto en video terug te lezen, DJI-datum, kopie in quarantaine, ongedaan → origineel terug en bewerkte in `Ongedaan metadata`, twee keer aanpassen, grootte veranderd, buiten bibliotheek.

### Task 2: API en scherm (Sonnet)
**Files:** modify `app.py`, `static/schermen.js`, `static/gedeeld.css` (indien nodig), `tests/test_api.py`, `tests/ui_test.py`.
**Consumes:** Task 1.
- `POST /api/bib/metadata/proef` body `{paden, datum, tijd, plek, plaats, land}` → `metadata.proef(ctx.cfg, ctx.tijdzone_trips(), …)`; de server bewaart het laatste plan (`app.meta_plan`). `ValueError` → 400 met `{"fout"}`.
- `POST /api/bib/metadata/uitvoeren` body `{}` → `metadata.uitvoeren(ctx.cfg, app.meta_plan, ctx.log)`; zonder plan → 400; daarna `app.meta_plan = None`.
- Bibliotheek: knop **Gegevens aanpassen** (`#bibmeta`, alleen actief bij selectie) opent paneel `.metapaneel` met velden Datum (`type=date`), Tijd (`type=time`), Plek overnemen van (`<select>` met items uit de map die `gps` hebben), Plaats, Land; knop Proef → tabel naam/oud/nieuw; knop Uitvoeren → melding + stil verversen (`vernieuw()`); Annuleren/Esc sluit.
**Tests:** API proef+uitvoeren+ongedaan op tijdelijke bibliotheek; ui_test: paneel openen in demo, proef toont tabel, geen paginafouten.
