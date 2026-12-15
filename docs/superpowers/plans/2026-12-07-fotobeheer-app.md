# Fotobeheer-app Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Lokale web-app (Windows-laptop, alleen 127.0.0.1) met lampjes en knoppen die ophalen, sorteren, datum/trip-controle, twijfelgevallen, bijwerken naar telefoon, back-up en trips aanstuurt, in drie UI-ontwerpen om uit te kiezen.

**Architecture:** Python-stdlib webserver (`app.py`) + één taakbeheerder (één actie tegelijk) + acties met vast patroon vereisten/proef/uitvoeren/nacontrole. Alle adb-aanroepen via `kern/telefoon.py`, alle bestandsverplaatsingen via `kern/bestanden.py` (geen wis-functie). Drie HTML-ontwerpen delen `static/gedeeld.js` en dezelfde API.

**Tech Stack:** Python 3.11+ stdlib, Pillow, pillow-heif, timezonefinder, ExifTool, adb; plain HTML/CSS/JS; pytest; Playwright (alleen tests).

**Spec:** https://claude.ai/artifact/X8kuG2HzBX9xYmz9JRopPA + wijzigingen 2026-12-07: geen dagmappen in trips; datum/trip-correctie (automatisch / voorstel / handmatig); drie UI-ontwerpen.

## Global Constraints

- Er bestaat geen functie die bestanden wist; lege mappen opruimen na verplaatsen mag (os.rmdir, alleen leeg).
- Nooit overschrijven: naamconflict → " (2)", " (3)" …
- Kopiëren via `.part` + groottecontrole + hernoemen.
- Uitvoeren alleen met een plan-id van een proef die < 15 min oud is en waarvan de vingerafdruk nog klopt.
- Eén actie tegelijk; stopknop stopt tussen twee bestanden.
- Server bindt alleen 127.0.0.1, poort 8765 (volgende vrije als bezet).
- Teksten in de UI in het Nederlands, gewone taal.
- Sorteren maakt geen dagmappen; `Gedeeld via WhatsApp` blijft een submap van de trip.
- Geschatte trip-locatie (GPS) alleen bij trips met `locatie`, gemarkeerd ±10 km.

## Review Focus

1. Kabel eruit tijdens ophalen → geen half bestand in import, opnieuw starten maakt het af.
2. Twee toestellen / "toestaan" niet ingedrukt → knoppen uit met reden, geen crash.
3. Import gewijzigd tussen proef en uitvoeren → uitvoeren geweigerd.
4. App herstart tijdens actie → taak "onderbroken", niets kwijt.
5. Pad-truc in miniatuur-URL (`../`) → geweigerd.

---

### Task 1: Kern (config, bestanden, telefoon, nep-adb)
Files: `kern/config.py`, `kern/bestanden.py`, `kern/telefoon.py`, `tests/nep_adb.py`, `tests/test_kern.py`
- Produces: `laad_config(pad)->dict`; `veilig_verplaatsen(src, doelmap, log)->str`; `veilig_kopieren(src, dst)->str`; `schrijf_json_atomair(pad, data)`; `Telefoon(cfg).toestel()->dict{staat, serial, model}`, `.lijst(mappen)->list[(pad,grootte,mtime)]`, `.ophalen(src, dst)`, `.zetten(src, dst)`, `.grootte(pad)`, `.vrij()`.
- Tests: staten none/unauthorized/device/offline/twee; conflict-naam; .part na afgebroken kopie verdwijnt niet als echt bestand.

### Task 2: Taken + acties-framework
Files: `kern/taken.py`, `acties/__init__.py`, `tests/test_taken.py`
- Produces: `Taakbeheer.start_proef(actie)`, `.start_uitvoeren(plan_id)`, `.stop()`, `.status()`; Actie-basisklasse met `vereisten/proef/uitvoeren/nacontrole`.
- Tests: tweede start tijdens lopende taak geweigerd; verouderd plan geweigerd; herstart → onderbroken.

### Task 3: Sorteren zonder dagmappen + trips.json + dagmappen opheffen
Files: `kern/sorteren.py` (uit geteste sorteer.py), `kern/trips.py`, `acties/sorteren.py`, `acties/dagmappen.py`, `tests/test_sorteren.py`
- Tests: mini-bibliotheek (Test 6) zonder dagmap-verwachting; dagmappen platslaan met conflict.

### Task 4: Datum- en tripcontrole
Files: `kern/datumcheck.py`, `acties/datums.py`, `tests/test_datumcheck.py`
- Categorieën: `klopt`, `auto` (zekere datum, verkeerde map; of EXIF ontbreekt maar naam heeft tijd), `voorstel` (WhatsApp binnen trip + 14 dagen; Snapchat-bestandsdatum), `handmatig` (geen datum, onmogelijke datum, conflict).
- Toewijzen: verplaatsen naar trip (WhatsApp → `Gedeeld via WhatsApp`) + datum schrijven (ontvangstdatum als binnen trip, anders laatste tripdag).

### Task 5: Ophalen, bijwerken, back-up, twijfel
Files: `acties/ophalen.py`, `acties/bijwerken.py`, `acties/backup.py`, `kern/twijfel.py`, `tests/test_acties_telefoon.py`

### Task 6: Server + sensoren
Files: `app.py`, `kern/sensoren.py`, `tests/test_api.py`

### Task 7: Drie UI-ontwerpen + Playwright
Files: `static/gedeeld.js`, `static/gedeeld.css`, `static/a.html` (zijbalk), `static/b.html` (stappenplan), `static/c.html` (tegels), `static/index.html` (kiezer), `tests/ui_test.py`
- Test: elk ontwerp laadt, lampjes zichtbaar, Sorteren proef → uitvoeren → groen; screenshots.
