# Opdrachten voor Antigravity, in fasen (17 dec 2026)

Lees eerst "Vaste spelregels". Doe daarna precies één fase per keer, in de volgorde hieronder,
tenzij Idries een andere fase noemt. Na elke fase: stoppen en melden.

## Vaste spelregels (gelden voor ELKE fase)
1. **Branch per fase.** `git switch main && git pull` en dan `git switch -c <branchnaam uit de fase>`.
   Kleine commits. Push ALLEEN die branch. Nooit pushen naar of mergen in `main` (dat doet Claude na controle).
2. **Eerst plan, dan bouwen.** Begin met een korte lijst (max. 15 regels): wat je gaat doen, welke bestanden,
   en hoe je het test. Wacht op akkoord van Idries.
3. **Tests zijn het vangnet.** Vóór je begint en na elke commit:
   `.venv\Scripts\python.exe -m pytest -q` en `.venv\Scripts\python.exe tests\ui_test.py`.
   Alles groen. Rood = die commit terugdraaien. Tests nooit weghalen of afzwakken.
   `test_na_export_nieuwe_stand` is soms wisselvallig: nog een keer draaien (fase 2 lost dit op).
   Nieuwe functie = nieuwe test die eerst faalt en daarna slaagt.
4. **Alleen de demo.** Testen met `.venv\Scripts\python.exe app.py --demo --geen-browser --poort 18900`.
   Nooit de echte app (poort 8765) of de .bat-bestanden starten.
5. **Niet aankomen:** `data*/`, `config*.json`, `trips*.json`, `.venv/`, `_archief/`, `meting/`.
6. **Veiligheid van de foto's is heilig.** Nooit iets wissen of overschrijven: verplaatsen alleen via
   `kern.bestanden.veilig_verplaatsen` (met logboek). Elke actie die bestanden verandert gaat via de vaste stappen
   Controleren → Proefdraaien → Uitvoeren → Nacontrole (`kern/taken.py`, `acties/alle.py`), of via de bestaande
   batch met Ctrl+Z in Bibliotheek. Weggooien = naar de quarantaine. Niets automatisch uitvoeren.
7. **Niet veranderen zonder vraag:** `/api`-adressen die al bestaan, bestandsnamen, de testnamen uit
   `static/UI-LEESMIJ.md`. Teksten in de app: Nederlands, kort en gewoon.
8. **Offline.** Geen nieuwe pakketten, CDN's of fonts van internet zonder akkoord.
9. **Afsluiten van een fase:** testuitslag + lijstje "niet gedaan / twijfel" + "branch <naam> gepusht".
   Idries meldt dan aan Claude: "fase N klaar".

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
