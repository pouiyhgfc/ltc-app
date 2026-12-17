# Opdrachten voor Antigravity, in fasen (17 dec 2026)

Lees eerst "Vaste spelregels" en "Automatisch doorwerken". Werk dan fase 1 t/m 5 achter elkaar af,
zonder tussendoor op akkoord te wachten, tenzij Idries iets anders vraagt.

## Automatisch doorwerken (17 dec)
- **Eigen werkmap, nooit de echte.** Werk NIET in `C:\Users\Idrie\fotobeheer` (daar draait de echte app).
  Eenmalig: `git clone https://github.com/pouiyhgfc/ltc-app.git C:\Users\Idrie\ltc-app-werk` en werk daar.
  Python: gebruik `C:\Users\Idrie\fotobeheer\.venv\Scripts\python.exe` (vanuit de werkmap). Wijzig niets in `fotobeheer`.
- **Gestapelde branches.** Fase 1 begint vanaf `main`; elke volgende fase begint vanaf de branch van de vorige fase
  (fase 2 vanaf `opruimen`, fase 3 vanaf `tests`, enz.). Push elke branch. Nooit `main` aanraken.
- **Plan opschrijven i.p.v. wachten.** Zet per fase je plan (max. 15 regels) bovenaan `docs/antigravity-verslag.md`
  en commit dat als eerste commit van de fase. Aan het eind van de fase: testuitslag + "niet gedaan / twijfel" erbij.
- **Stoppen (en melden) alleen als:** tests rood blijven na 2 pogingen, je regel 5/6/7 zou moeten breken,
  of iets uit "Niet voor Antigravity" nodig is. Sla dat onderdeel dan over, noteer het in het verslag en ga door
  met de volgende fase als dat kan.
- **Klaar:** na fase 5 meldt Idries aan Claude "fasen klaar"; Claude controleert alles en zet het in `main`.

## Vaste spelregels (gelden voor ELKE fase)
1. **Branch per fase** (naam staat bij de fase; zie "Gestapelde branches"). Kleine commits. Push alleen je branches.
   Nooit pushen naar of mergen in `main` (dat doet Claude na controle).
2. **Eerst plan, dan bouwen.** Plan in `docs/antigravity-verslag.md` (zie "Automatisch doorwerken").
3. **Tests zijn het vangnet.** Vóór je begint en na elke commit:
   `<python> -m pytest -q` en `<python> tests\ui_test.py` (`<python>` = `C:\Users\Idrie\fotobeheer\.venv\Scripts\python.exe`).
   Alles groen. Rood = die commit terugdraaien. Tests nooit weghalen of afzwakken.
   `test_na_export_nieuwe_stand` is soms wisselvallig: nog een keer draaien (fase 2 lost dit op).
   Nieuwe functie = nieuwe test die eerst faalt en daarna slaagt.
4. **Alleen de demo.** Testen met `<python> app.py --demo --geen-browser --poort 18900` vanuit de werkmap.
   Nooit de echte app (poort 8765) of de .bat-bestanden starten.
5. **Niet aankomen:** `data*/`, `config*.json`, `trips*.json`, `.venv/`, `_archief/`, `meting/`.
6. **Veiligheid van de foto's is heilig.** Nooit iets wissen of overschrijven: verplaatsen alleen via
   `kern.bestanden.veilig_verplaatsen` (met logboek). Elke actie die bestanden verandert gaat via de vaste stappen
   Controleren → Proefdraaien → Uitvoeren → Nacontrole (`kern/taken.py`, `acties/alle.py`), of via de bestaande
   batch met Ctrl+Z in Bibliotheek. Weggooien = naar de quarantaine. Niets automatisch uitvoeren.
7. **Niet veranderen zonder vraag:** `/api`-adressen die al bestaan, bestandsnamen, de testnamen uit
   `static/UI-LEESMIJ.md`. Teksten in de app: Nederlands, kort en gewoon.
8. **Offline.** Geen nieuwe pakketten, CDN's of fonts van internet zonder akkoord.
9. **Afsluiten van een fase:** testuitslag + "niet gedaan / twijfel" in het verslag, branch gepusht, door naar de volgende.

---

## Fase 1 — Opruimen zonder gedrag te veranderen · branch `opruimen`
Zoek: ongebruikte code (functies, CSS-klassen, imports), dubbele code die één functie kan worden,
functies langer dan ~60 regels die logisch in stukken kunnen, commentaar dat niet meer klopt.
Per punt in je plan: bestand, wat, waarom, hoe zeker je bent dat het ongebruikt is.
Verboden: gedrag, teksten of veiligheid (regel 6) veranderen.

## Fase 2 — Tests sterker · branch `tests`
- Maak `test_na_export_nieuwe_stand` (tests/test_vangnet.py) betrouwbaar. Hij faalt soms omdat een bestandstijd
  1 seconde verschilt (afronding van mtime). Zoek de oorzaak in de code (niet alleen in de test) en leg uit.
- Zoek functies in `kern/` zonder test en schrijf tests voor de 5 belangrijkste (die iets verplaatsen of beslissen).
- Geen productiecode veranderen, behalve een echte fout die een test aantoont (dan apart melden).

## Fase 3 — Bibliotheek: filteren en mappen beheren · branch `bib-mappen`
- Mappenlijst links: filter per jaar (knoppen of keuzelijst), en zoeken blijft werken.
- Map **hernoemen** en twee mappen **samenvoegen**. Alleen binnen de bibliotheek; nooit Albums of
  "Screenshots & app-afbeeldingen" als bron of doel. Per bestand `veilig_verplaatsen` (nooit overschrijven),
  als één batch zodat Ctrl+Z / Ongedaan maken het terugzet. Een tripmap hernoemen: waarschuw dat de naam in het
  Trips-scherm leidend is (anders zet "Trips bijwerken" de foto's terug).
- Tests: hernoemen, samenvoegen met dubbele bestandsnaam (beide blijven), Ctrl+Z, geweigerd buiten de bibliotheek.

## Fase 4 — Overzicht van de quarantaine · branch `quarantaine`
Nieuw scherm onder Onderhoud: per map in de quarantaine (bv. `Weggegooid`, `Voor datumherstel`, `_Dubbel …`):
aantal bestanden, totale grootte, oudste en nieuwste datum, en een knop "Openen in Verkenner".
**Alleen bekijken**: niets verplaatsen, niets wissen, geen "legen"-knop (Idries gooit zelf leeg).

## Fase 5 — Handleiding · branch `handleiding`
Schrijf `docs/HANDLEIDING.md` voor Idries: per scherm in 3–6 zinnen wat het doet en wanneer je het gebruikt,
plus "een normale keer": nieuwe foto's → sorteren → nakijken → trips → naar telefoon. Gewone taal, geen code.
Schermafbeeldingen uit de demo mogen in `docs/handleiding/`.

## Niet voor Antigravity (Claude doet dit, of eerst overleggen)
Tijdzones en datums schrijven (ExifTool), Locaties, de telefoon/adb, Naar telefoon, Trips bijwerken-logica.
