# Overdracht LTC-app (stand 10 december 2026)

Lees dit eerst in een nieuwe chat. Code staat in `C:\Users\Idrie\fotobeheer` (dit is de enige kopie; git-geschiedenis in `fotobeheer.bundle`: `git clone fotobeheer.bundle`).

## Uitgaven (25 dec 2026)
- v1.0.0 staat op GitHub Releases; downloadlink in `README.md`. Nieuwe versie: zie `docs/ONTWIKKELEN.md` (Actions > Uitgave > Run workflow, nummer hoger).
- `uitgave/` = installer (Python + Inno Setup) met Windows-test; `kern/plek.py` = waar instellingen staan; `kern/nieuwe_versie.py` = Bijwerken in de app.
- Bestand `VERSIE` aanwezig = geïnstalleerd (gegevens in `%LOCALAPPDATA%\LTC-gegevens`). De laptop van Idries draait uit git: daar verandert niets en komt geen updatebalk.

## Wat het is
LTC-app: eigen Windows-programma (pywebview/WebView2, `start.pyw`) met zijbalk. Eerste onderdeel **Fotobeheer**:
Start (telefoonstatus eerst, opties pas als telefoon werkt) · Importeren en sorteren (Nieuwe foto's, Vernieuwen, Sorteren, Nakijken) ·
Exporteren (Naar telefoon met vangnet, Back-up) · Bibliotheek (per dag bekijken, verplaatsen, ongedaan maken, nieuwe trip) · Beheer (Trips, Logboek, Dagmappen).
- Ontwerp: `docs/superpowers/specs/2026-12-08-eigen-app-design.md` (goedgekeurd door Idries).
- Bouwplan: `docs/superpowers/plans/2026-12-08-ltc-app.md` (taak 1–6 klaar, taak 7 deels).

## Stand
- Taak 1–6 gebouwd, onafhankelijke eindreview gedaan, alle Critical/Important opgelost. 98 tests groen + klikroute (Playwright) groen in de cloud.
- Bestanden op de laptop gecontroleerd (md5 identiek).
- 10 dec: zelftest op laptop vond Windows-bug: `schrijf_json_atomair` faalde (WinError 5/32) als logboek/status het taakbestand tegelijk las → actie op 'fout'. Opgelost met opnieuw proberen (max ~2 s) in `kern/bestanden.py` + `tests/test_bestanden_windows.py`. Zelftest nu 101 groen. `maak-snelkoppeling.bat` toegevoegd (dubbelklik-versie van de .ps1); snelkoppeling LTC-app staat op bureaublad (OneDrive\Bureaublad) + startmenu. Let op: wijziging staat nog niet in `fotobeheer.bundle`.
- 10 dec middag: proeftuin met echte telefoon getest, zie `docs/superpowers/plans/2026-12-10-testrapport-proeftuin.md` (2 fouten opgelost, 104 tests groen). Thema zwart+oranje (`static/thema.css`), video-voorplaatjes (imageio-ffmpeg), scrollen apart. Meting klaar maar nog niet gedraaid (`meting.bat` + `meting/vergelijk.py`). Plan: galerij fixen → meting → synchronisatie → nieuw sorteerscherm (multi-select, metadata, trips, mapbeheer).
- **Nog te doen (taak 7, op de laptop met Idries):**
  1. `zelftest.bat` (installeert ook `pywebview==6.2.1`; verwacht: alles groen, venster-test niet meer overgeslagen).
  2. `maak-snelkoppeling.ps1` (rechtsklik > Uitvoeren met PowerShell) → snelkoppeling **LTC-app** op bureaublad + startmenu.
  3. LTC-app openen: geen zwart venster, titel LTC-app, tweede keer openen haalt venster naar voren, sluiten tijdens actie vraagt eerst.
  4. Echte telefoon: **Vernieuwen alleen als proef** (eerste keer) bekijken. Niets uitvoeren zonder akkoord van Idries.

## Daarna
- Echte `trips.json` maken uit `C:\Users\Idrie\telefoon\fotosorteer\plan3.py` (TRIPS), incl. **Shenzhen/Hongkong 4–7 dec 2026**; Idries controleert.
- Dan pas: 405 nieuwe bestanden van 4–8 dec importeren (proef gaf 405 / 7,7 GB) en sorteren.
- Ronde 4: Datums-proef op de echte bibliotheek.

## Vaste regels (nooit breken)
Nooit wissen (quarantaine `_QUARANTAINE_2026-11-30` of telefoon `_Opruimen`; Idries gooit zelf weg) · nooit overschrijven · altijd proef vóór uitvoeren ·
geen apps verwijderen · bibliotheek lokaal, niet in OneDrive · geen datummappen, alleen tripmappen · Snapchat Memories niet wissen vóór gecontroleerde export.

## Keuzes van Idries / rulings
- Botsing (telefoon en laptop allebei anders) → laptop houdt zijn versie (ook bij zelfde naam, andere inhoud).
- Weggegooid/prullenbak op telefoon → laptop-kopie naar quarantaine `Verwijderd op telefoon`.
- Vangnet: niet exporteren zolang de telefoon iets heeft wat de laptop niet weerspiegelt; eerst Vernieuwen (of twijfel zelf goed leggen in Bibliotheek).
- Veel tegelijk naar quarantaine (≥5 en >25% of >100) → gele waarschuwing; lege telefoonmap → weigeren.
- App opent alleen als Idries hem start (geen autostart, geen tray).

## Kleine open punten (uitgesteld)
`.part` blijft na breuk staan · tweede klik op icoon leegt `ltc-app.log` · snel dubbelklikken kan twee vensters geven ·
Bibliotheek: verdwenen map blijft op "Laden…" · Nieuwe trip niet ongedaan te maken · Vernieuwen checkt vrije ruimte niet.

## Handig
- Telefoon/adb kan Claude niet zelf: Idries start .bat/.ps1. `.ps1` = UTF-8 met BOM + CRLF, `.bat` = ASCII + CRLF.
- Starten: `start.pyw` (echte app, venster) · `start-demo.bat` (demo in browser) · `start-fotobeheer.bat` (echte bestanden in browser, oud) · `zelftest.bat` → `zelftest.log`.
- Tests in de cloud: `python -m pytest -q`, `python tests/ui_test.py <map>`, `SEED=7 python tests/ui_monkey.py`.


## Stand 12 dec 2026 (avond)
- Bibliotheek staat PLAT in jaarmappen (keuze Idries): config `"indeling": "jaar"`; trips maakt hij later zelf (trips.json blijft als voorstel). Knop "Alles in jaarmappen" (actie `plat`).
- 1902 WhatsApp-foto's gesorteerd; bibliotheek 8145. Twijfel (25) staat in Nakijken.
- Gewone app hoort bij nieuwe telefoon (`telefoon_serie`); oude telefoon: `config.oude-telefoon.json` met `telefoon_alleen_lezen` (Vernieuwen/Naar telefoon geblokkeerd, dubbel slot).
- Ophalen: herhalende namen (WhatsApp, Snapchat) alleen op naam+grootte, ook in Galerij-albums. Proeftuin/tijdtest-mappen in `telefoon_overslaan`.
- Galerij-check (`galerij-check.bat`): 8267 items, op 97 na alles op laptop (rest: vandaag + download-video's).
- Scripts opgeschoond naar `_archief/2026-12-12 opgeschoond` (niets gewist). Tests: 123 groen.
- Kinderziektes open: tweede server op dezelfde poort (Windows) -> melding bouwen; hash-cache op pad i.p.v. naam+grootte; import-hashes niet gecached; datums uit naam in bestand schrijven (449+ WhatsApp) vóór "Naar telefoon".

## Bewerkmodus LTC Foto's (22 dec 2026)
- Plan en besluiten: `docs/superpowers/plans/2026-12-22-bewerkmodus.md`. Code: `kern/render.py` (beeld), `kern/bewerken.py` (opslaan, Ctrl+Z, wachtrij), `static/bewerken.js` (scherm).
- De formule in `render.pas_toe`/`kader` en in `bewerken.js` moet gelijk blijven.
- Een foto wordt herkend aan inhoud (sha). Schrijft iets buiten `media.schrijf_tags` in een bewerkte foto, dan raakt het recept los; het origineel blijft in de quarantaine.
- Videobestanden worden per blok geopend (`_stream`), anders kan Windows een open video niet vervangen.
- Nog doen op de laptop: map met kopieën testen, daarna een proef Naar telefoon.

## Nieuw ontwerp (23 dec 2026)
- Keuzes: `docs/plan-nieuw-ontwerp.md`; maten, letters en kleuren in `static/thema.css`, iconen in `static/iconen.svg` (één kleur, geen emoji). `tests/test_ontwerp.py` bewaakt dit.
- LTC Foto's: panelen zweven over de foto; Tab verbergt ze.
- Binnen een dag staan foto's op tijdstip (was bestandsnaam). WhatsApp-foto's zonder tijd staan achteraan.
