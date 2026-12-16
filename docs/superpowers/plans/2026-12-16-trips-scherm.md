# Trips-scherm Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Trips-scherm waar Idries trips maakt met alleen naam + van + tot; actie "Trips bijwerken" (proef → uitvoeren) zet foto's van datum tot datum in `JJJJ/JJJJ-MM Naam` en weer terug.

**Architecture:** Puur plan/uitvoer-module `kern/tripsbijwerken.py` (zelfde vorm als `kern/dagmappen.py`), een `Actie` "trips" in `acties/alle.py`, en `TripsPaneel` (static/gedeeld.js) = lijst + `ActieFlow(c, "trips")`. `trips.json` = Idries' lijst; het oude voorstel wordt alleen nog tijdzonebron.

**Tech Stack:** Python 3.11, stdlib http-server (app.py), vanilla JS, pytest, ExifTool via `kern/media.py`.

**Spec:** `docs/superpowers/specs/2026-12-16-trips-scherm-design.md`

## Global Constraints
- Nooit wissen of overschrijven: verplaatsen alleen via `kern.bestanden.veilig_verplaatsen(src, doelmap, log)`; lege mappen alleen met `os.rmdir`.
- Niets verplaatst zonder proef + Uitvoeren. Opslaan van de lijst verplaatst niets.
- Meedoen alleen: bestanden direct in `JJJJ/` of direct in `JJJJ/JJJJ-MM …` (regex `^\d{4}-\d{2} .+`). Nooit: `Albums/…`, `Screenshots & app-afbeeldingen/…`, mappen die met `_` beginnen, submappen van tripmappen, `desktop.ini`/`thumbs.db`.
- Map van een trip: `f"{van[:4]}/{van[:7]} {naam}"`. Naam zonder `\/:*?"<>|`, niet eindigend op spatie/punt.
- Overlap: kortste trip wint (`kern.trips.trip_voor`).
- Tijdzone: `trips_voorstel_2026-12-11.json` (naast trips.json) is de enige tijdzonebron; Idries' trips tellen daarvoor niet.
- Teksten in het Nederlands, kort; half scherm (≥ 560 px) zonder horizontale schuifbalk.

## Review Focus
1. Trip over de jaargrens (2026-12-28 → 2027-01-03): map in 2026, januari-foto's uit `2027/` gaan er ook in → test in Task 2.
2. Tweede keer bijwerken zonder wijziging: 0 verplaatsingen (geen heen-en-weer) → test in Task 2.
3. Zelfde bestandsnaam bestaat al in de doelmap: niet overschrijven (veilig_verplaatsen hernoemt) → test in Task 2.
4. Trip weggehaald / hernoemd: foto's terug naar jaarmap resp. direct naar de nieuwe map, oude lege map opgeruimd → test in Task 2.
5. Foto in Albums met datum binnen een trip blijft staan → test in Task 2.

---

### Task 1: Trips-model, migratie en tijdzonebron

**Files:**
- Modify: `kern/trips.py`, `app.py` (class Ctx), `acties/alle.py` (regels met `ctx.trips()` als tijdzonebron: Sorteren `tz_trips`, Datumherstel, Locaties)
- Test: `tests/test_trips.py` (bestaat; anders aanmaken)

**Interfaces:**
- Produces: `trips.map_voor(naam: str, van: str) -> str`; `trips.naam_van(t: dict) -> str` (veld `naam`, anders uit `map` na `JJJJ-MM `); `trips.migreer(trips_pad: str) -> bool` (eenmalig: bestaat `trips_voorstel_2026-12-11.json` niet en trips.json wel → kopie maken, trips.json = `[]`; geeft True als gemigreerd); `trips.VOORSTEL = "trips_voorstel_2026-12-11.json"`; `Ctx.tijdzone_trips() -> list` (= `vul_tijdzone(laad(voorstelpad))`); `Ctx.sorteer_trips()` geeft voortaan altijd `self.trips()`.

- [ ] **Step 1: Write the failing tests**
```python
def test_map_voor_en_naam():
    assert trips.map_voor("Japan", "2026-11-14") == "2026/2026-11 Japan"
    assert trips.naam_van({"map": "2025/2025-02 Athene, Medina & Mekka"}) == "Athene, Medina & Mekka"
    assert trips.naam_van({"naam": "X", "map": "2025/2025-02 Y"}) == "X"

def test_migreer_eenmalig(tmp_path):
    p = tmp_path / "trips.json"; p.write_text('[{"van":"2024-01-27","tot":"2024-02-03","map":"2024/2024-01 Umrah","tz":"Asia/Riyadh"}]')
    assert trips.migreer(str(p)) is True
    assert trips.laad(str(p)) == [] and json.loads((tmp_path / trips.VOORSTEL).read_text())[0]["tz"] == "Asia/Riyadh"
    p.write_text('[{"van":"2026-11-14","tot":"2026-11-22","map":"2026/2026-11 Japan"}]')
    assert trips.migreer(str(p)) is False and len(trips.laad(str(p))) == 1   # tweede keer niets aanraken
```
Plus in `tests/test_api.py` of bestaande ctx-test: `ctx.tijdzone_trips()` leest het voorstel; `ctx.sorteer_trips() == ctx.trips()` ook bij `indeling: "jaar"`.

- [ ] **Step 2:** `python3 -m pytest -q tests/test_trips.py` → FAIL (functies ontbreken).
- [ ] **Step 3:** Implementeer; roep `trips.migreer(self.trips_pad)` aan in `Ctx.__init__`. Vervang in `acties/alle.py` de tijdzone-aanroepen: Sorteren `tz_trips=ctx.tijdzone_trips()`, Datumherstel `maak_plan/voer_uit/nacontrole(ctx.cfg, ctx.tijdzone_trips(), …)`, Locaties `maak_plan(ctx.cfg, ctx.tijdzone_trips(), …)`. `app.py` `/api/bib/datums`-toewijzen (regel ~161) en `bibliotheek.inhoud` blijven `ctx.trips()`.
- [ ] **Step 4:** `python3 -m pytest -q` → alles PASS (bestaande tests met trips in config: tijdzonebron valt terug op `[]` als er geen voorstel is → controleer dat `test_sorteren_zet_meteen_de_datum_erin` zijn `tz_trips` nog expliciet meegeeft).
- [ ] **Step 5:** `git commit -m "Trips: map_voor/naam_van, eenmalige migratie, voorstel als tijdzonebron"`

### Task 2: Plan en uitvoeren (`kern/tripsbijwerken.py`)

**Files:**
- Create: `kern/tripsbijwerken.py`
- Test: `tests/test_tripsbijwerken.py`

**Interfaces:**
- Consumes: `trips.trip_voor`, `trips.map_voor`, `trips.naam_van`, `media.exif`, `media.meta_van`, `media.datum(p, m, tz_trips) -> (datetime|None, bron)`, `bestanden.veilig_verplaatsen`.
- Produces: `maak_plan(cfg: dict, trips: list, tz_trips: list) -> dict` met `items` (elk `{bestand, naam, doel, van_map, naar_map, uitkomst}`; `uitkomst` ∈ `"in trip"`, `"naar jaarmap"`, `"naar andere trip"`), `blijft` (`{"geen datum": n, "in submap": n}`), `per_trip` (`{map: {"erin": n, "eruit": n, "nu": n}}`), `samenvatting`, `melding`; `voer_uit(plan, vg, stop, log) -> {"gedaan": [...], "melding": str, "mappen_over": [...]}` (ruimt lege tripmappen op met `os.rmdir`); `kandidaten(bib) -> list[str]` (meedoende bestanden, voor de vingerafdruk).

- [ ] **Step 1: Write the failing tests** (testbibliotheek met PIL-jpg's + ExifTool `DateTimeOriginal`, zoals `tests/test_sorteren.py`):
  - `test_foto_in_periode_gaat_in_trip`: `2026/a.jpg` (2026-11-15), trip Japan 2026-11-14..22 → item `naar_map == "2026/2026-11 Japan"`, `per_trip["2026/2026-11 Japan"]["erin"] == 1`.
  - `test_overlap_kortste_wint`: trips exchange 2026-08-20..2027-01-31 en Japan → foto van 2026-11-15 naar Japan, van 2026-10-01 naar exchange.
  - `test_jaargrens`: trip 2026-12-28..2027-01-03, `2027/b.jpg` (2027-01-02) → `"2026/2026-12 Winter"`.
  - `test_tweede_keer_niets`: na `voer_uit` geeft `maak_plan` 0 items.
  - `test_weghalen_en_hernoemen`: na uitvoeren met trip Japan; daarna trips `[]` → foto terug naar `2026`, map weg na `voer_uit`; en apart: naam "Japan 2" → direct `2026/2026-11 Japan` → `2026/2026-11 Japan 2` (`uitkomst == "naar andere trip"`), oude map weg.
  - `test_albums_submappen_geen_datum_blijven`: `Albums/OG/c.jpg` met datum in periode → geen item; `2026/2026-11 Japan/sub/d.jpg` → `blijft["in submap"] == 1`; `2026/x.jpg` zonder datum → `blijft["geen datum"] == 1`; `desktop.ini` nooit een item.
  - `test_nooit_overschrijven`: doelmap heeft al `a.jpg` met andere inhoud → na `voer_uit` beide bestanden bestaan, inhoud origineel ongewijzigd.
- [ ] **Step 2:** `python3 -m pytest -q tests/test_tripsbijwerken.py` → FAIL (module ontbreekt).
- [ ] **Step 3:** Implementeer. Tripmap-patroon: `re.compile(r"^\d{4}-\d{2} .+")` onder een `^\d{4}$`-jaarmap. Doel per bestand: `t = trip_voor(trips_met_map, dag)` → `map_voor(naam_van(t), t["van"])`, anders `dag[:4]`. Exif in één `media.exif`-aanroep voor alle kandidaten.
- [ ] **Step 4:** tests PASS; daarna `python3 -m pytest -q`.
- [ ] **Step 5:** `git commit -m "Trips bijwerken: plan en uitvoeren (kortste trip wint, nooit overschrijven)"`

### Task 3: Actie "trips" + API

**Files:**
- Modify: `acties/alle.py` (nieuwe `class TripsBijwerken(Actie)`, toevoegen aan `alle_acties` na `Platmaken`; `Platmaken.uitleg` + zin "Trips uit het Trips-scherm komen bij de volgende Trips bijwerken terug."), `app.py` (`GET /api/trips` en `POST /api/trips`; endpoint `/api/bib/nieuwe_trip` weg), `kern/bibliotheek.py` (`nieuwe_trip` weg), `static/schermen.js` (knop + invoer "Nieuwe trip" in Bibliotheek weg)
- Test: `tests/test_tripsbijwerken.py`, `tests/test_api.py`, `tests/test_bibliotheek.py` (`test_nieuwe_trip` weg)

**Interfaces:**
- Consumes: Task 1 en 2.
- Produces: actie `naam = "trips"`, `titel = "Trips bijwerken"`; `vingerafdruk(ctx)` = `_vingerafdruk` over `kandidaten(bib)` + inhoud trips.json; `nacontrole` → `["nog N bestanden niet op hun plek"]` als `maak_plan` opnieuw items geeft. `GET /api/trips` → `[{naam, van, tot, map, foto_s}]` (`foto_s` = aantal bestanden direct in de map, 0 als die niet bestaat). `POST /api/trips` met `[{naam, van, tot}]` → map via `map_voor`, controle dubbele map ("Twee trips met dezelfde map: …"), `tripsmod.bewaar`.

- [ ] **Step 1: Failing tests:** via `Taakbeheer` proef → uitvoeren op testbibliotheek (zoals `tests/test_taken.py`/`test_review.py`): na uitvoeren staat de foto in de tripmap en logboekregel bestaat; `POST /api/trips` met naam `"a/b"` → `_code == 400`; twee keer dezelfde naam+maand → 400; geldig → `GET /api/trips` geeft `foto_s == 0` en `map == "2026/2026-11 Japan"`.
- [ ] **Step 2:** FAIL.
- [ ] **Step 3:** Implementeer.
- [ ] **Step 4:** `python3 -m pytest -q` PASS.
- [ ] **Step 5:** `git commit -m "Actie Trips bijwerken + /api/trips met naam/van/tot; Nieuwe trip uit Bibliotheek weg"`

### Task 4: Scherm

**Files:**
- Modify: `static/gedeeld.js` (`TripsPaneel` herschrijven), `static/gedeeld.css` (`table.trips` half scherm), `tests/ui_test.py` (trips-stap)

**Interfaces:**
- Consumes: `GET/POST /api/trips`, `ActieFlow(c, "trips")`.
- Produces: kop "Trips" + uitleg (1 zin: "Vul naam, van en tot in en sla op; Proefdraaien laat zien welke foto's verhuizen."); tabel Naam (tekst, flexibel) · Van · Tot (date) · Foto's · knop "Weghalen" (haalt alleen de rij weg; pas bij Opslaan bewaard); lege rij onderaan voor een nieuwe trip; knop "Opslaan" met melding; daaronder `ActieFlow` in eigen `div`, na Opslaan opnieuw getekend.

- [ ] **Step 1:** ui_test-stap: open `#trips`, vul "Japan", "2026-11-14", "2026-11-22", Opslaan → melding "Opgeslagen."; knop "Proefdraaien" aanwezig.
- [ ] **Step 2:** draai `python3 tests/ui_test.py` → FAIL op de nieuwe stap.
- [ ] **Step 3:** Implementeer; CSS: `table.trips { width: 100%; table-layout: fixed }`, naamkolom `auto`, datumkolommen `9.5em`, Foto's `4em`, knop `6em`; onder 700 px knoptekst blijft, padding kleiner.
- [ ] **Step 4:** ui_test PASS; schermafbeeldingen demo op 1280 en 720 px bekijken (geen horizontale schuifbalk).
- [ ] **Step 5:** `git commit -m "Trips-scherm: lijst met naam/van/tot + Trips bijwerken"`

### Task 5: Naar de laptop en controle

- [ ] **Step 1:** `python3 -m pytest -q` op de kloon → alles PASS; `git push`.
- [ ] **Step 2:** bundle → laptop `data/ltc-app-sync.bundle`; daar `git fetch` + `git merge --ff-only FETCH_HEAD`; `git status -sb` = `main...origin/main`.
- [ ] **Step 3:** App herstarten (knop). Controleer: `trips_voorstel_2026-12-11.json` bestaat (24 trips), `trips.json` = `[]`; `#trips` toont lege lijst; proef van Datums herstellen nog steeds 9035 al goed (tijdzonebron intact). Niets uitvoeren: trips maakt Idries zelf.
