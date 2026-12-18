# Bibliotheek sneller laden — ontwerp + bouwplan (18 dec 2026)

**Waarom.** Idries: "een betere manier om de foto's te laden waardoor je niet 5000 tegelijk laadt en dat het laden sneller gaat".
Nu leest `bibliotheek.inhoud` bij elke keer openen álle bestanden van de map met ExifTool (2026 = 5195 bestanden, ~1 min),
en miniaturen worden pas gemaakt als je ernaartoe scrolt (grote foto's/video's: traag).
Bewezen patroon (digiKam, Immich, Windows Verkenner): metadata en miniaturen één keer maken en bewaren; alleen nieuwe of
veranderde bestanden opnieuw; het raster tekent alleen wat in beeld is. Claude's calls, Idries koos het doel.

## Global Constraints
- Alleen lezen van foto's; de cache is alleen een versnelling: weg of kapot = gewoon opnieuw opbouwen, nooit een fout voor Idries.
- Acties (sorteren, datums, metadata aanpassen) blijven ExifTool zelf gebruiken, NIET de cache.
- Spelregels `docs/antigravity-fasen.md`; geen nieuwe pakketten (sqlite3 is stdlib).

## Review Focus
1. Bestand na "Gegevens aanpassen" (grootte én mtime anders) → nieuwe datum direct zichtbaar, niet de oude uit de cache.
2. Opwarmen loopt tegelijk met het openen van een map → geen "database is locked"-fout, geen dubbele ExifTool-sessie per thread.
3. Opwarmen tijdens een lopende actie (`kern/taken.py` BEZIG) → wacht, concurreert niet.
4. Bestand waar ExifTool niets over geeft → wordt onthouden als leeg (niet elke keer opnieuw gelezen).
5. Map met 5000+ items → scherm reageert direct; selectie (klik, Shift, Ctrl+A, slepen) werkt nog over de hele map.

### Task 1: metadata-cache
- Create `kern/metacache.py`: sqlite `werkmap/metacache.sqlite`, tabel `meta(pad TEXT PRIMARY KEY, g INTEGER, m REAL, j TEXT)`.
  - `lees(cfg, paden) -> dict` met dezelfde sleutels als `media.exif` (normcase/normpath), treffer als grootte+mtime gelijk;
    missers in één `media.exif`-aanroep, daarna opslaan (ook lege `{}`). Kapotte db → weggooien (`os.replace` naar `.kapot`) en opnieuw.
  - `opwarmen(cfg, stop, wacht_als=lambda: False)`: alle media in de bibliotheek, nieuwste jaar eerst, in stukken van 500 via
    `lees`, binnen een eigen `media.sessie`; pauzeert zolang `wacht_als()` waar is; stopt bij `stop.is_set()`.
- Modify `kern/bibliotheek.py` `inhoud`: `metacache.lees` i.p.v. `media.exif`.
- Tests `tests/test_metacache.py`: tweede `inhoud` roept `media.exif` niet aan (tellen via monkeypatch); veranderd bestand wordt
  opnieuw gelezen; leeg resultaat onthouden; kapotte db herstelt; `opwarmen` vult de cache en stopt op `stop`.

### Task 2: miniaturen
- `app.py` `_maak_thumb`: maken (niet het lezen uit de cache) achter een `threading.BoundedSemaphore(3)`.
- `kern/` of `app.py`: `thumbs_opwarmen(cfg, stop, wacht_als)`: kleine miniaturen (320) voor de hele bibliotheek, nieuwste jaar
  eerst, één tegelijk, slaat bestaande over.
- App-start (`app.py`, ook demo): één achtergrond-thread (daemon) die eerst `metacache.opwarmen` en dan `thumbs_opwarmen` doet,
  met `wacht_als` = er loopt een actie. Log één regel in het app-log bij start en einde (aantal, duur).
- Tests: semafoor laat max. 3 tegelijk toe; `thumbs_opwarmen` maakt ontbrekende en slaat bestaande over.

### Task 3: raster tekent alleen wat in beeld is
- `static/schermen.js`/CSS: elke dag-sectie in Bibliotheek krijgt `content-visibility: auto; contain-intrinsic-size: auto 600px`
  (DOM blijft compleet, dus selectie-logica blijft werken). Miniaturen houden `loading="lazy"`, plus `decoding="async"`.
- Bij openen: direct "Laden… (eerste keer kan even duren)" tonen.
- UI-test blijft groen; voeg een check toe dat dag-secties de `content-visibility`-stijl hebben.
