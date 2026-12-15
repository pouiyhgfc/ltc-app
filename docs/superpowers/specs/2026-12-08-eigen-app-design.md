# Ontwerp: LTC-app, met Fotobeheer als eerste onderdeel

Datum: 8 december 2026 · Voor: Idries · Status: ter goedkeuring

## 1. Waarom

Idries wil zijn foto's en telefoon beheren met **één eigen programma, de LTC-app**, dat opent zoals Claude Desktop:
een eigen venster met een icoon, geen browser, geen zwart venster. Losse scripts in de terminal waren
onoverzichtelijk; het prototype in de browser werkt (getest op de laptop en met de echte telefoon), maar
voelt niet als een programma.

Het programma is **breder dan foto's**: later komen er andere onderdelen bij. Fotobeheer is het eerste
onderdeel en moet eerst helemaal goed zijn: logisch, nuttig, met de juiste opties.

## 2. Doelen, niet-doelen, anti-doelen

**Doelen**
- Eigen venster met icoon op bureaublad en in het startmenu; Idries opent het zelf.
- Zijbalk met onderdelen; nu alleen Fotobeheer, ruimte voor meer.
- Eerst de telefoonstatus; opties voor de telefoon pas als die echt werkt.
- Twee manieren van importeren: **nieuwe foto's** en **vernieuwen** (wijzigingen op de telefoon overnemen).
- Zelf foto's ordenen in een **Bibliotheek**-scherm (plaatjes bekijken, verplaatsen naar een andere trip).
- Exporteren naar de telefoon met een **vangnet**, plus back-up.

**Niet-doelen (nu niet)**
- Andere onderdelen dan Fotobeheer (alleen de plek in de zijbalk).
- Meestarten met Windows, icoon bij de klok, installatieprogramma, automatische updates.
- Snapchat-export en Telefoon opruimen (blijven "volgt").

**Anti-doelen (dan is het mislukt, ook als het technisch werkt)**
- De app wist iets, of zet iets terug waardoor een wijziging op de telefoon verloren gaat.
- Het venster bevriest tijdens een lange actie.
- Idries moet nadenken welke stap nu moet, of ziet technische termen.

## 3. Vaste regels (blijven gelden)

- Geen wis-functie. Weg = quarantaine (`_QUARANTAINE_2026-11-30`) of op de telefoon `_Opruimen`.
- Nooit overschrijven (vrije naam met " (2)"); kopiëren via `.part` met groottecontrole.
- Elke actie: eerst proef, dan uitvoeren met een verse proef (max. 15 min); alles in het logboek.
- Bibliotheek blijft lokaal; geen datummappen, alleen tripmappen.
- Prullenbak-bestanden van de telefoon (`.trashed-*`, verborgen mappen) worden nooit opgehaald.

## 4. Aanpak

| | Aanpak | Voor | Tegen |
|---|---|---|---|
| **A (gekozen)** | Huidige app in een eigen venster (WebView2, zit in Windows 11) | Al het geteste werk blijft; snel en stabiel | Map `fotobeheer` met Python blijft nodig |
| B | Installatieprogramma (Electron/Tauri) | Installer, updates | Veel extra techniek voor één gebruiker |
| C | Opnieuw bouwen met Windows-knoppen (Qt) | Volledig "Windows-eigen" | Alles opnieuw, getest werk weg |

Idries koos A ("klinkt stabiel").

## 5. Hoe het eruitziet (besloten met Idries)

Zijbalk: **Fotobeheer** → Start · Importeren en sorteren · Exporteren · Bibliotheek; daaronder *Later*
(plek voor nieuwe onderdelen) en *Beheer* (Trips, Logboek, Dagmappen opheffen).

**Start**
- Bovenaan de telefoonstatus, met wat te doen: "Sluit je telefoon aan" → "Tik op Toestaan" → "✓ Redmi Note 15 Pro 5G werkt".
- Pas als de telefoon werkt: kaarten met getallen ("405 nieuw" → Importeren, "12 nieuw" → Exporteren).
  De app telt dit vanzelf (proef op de achtergrond), Idries hoeft niets te starten.
- Elke paar seconden opnieuw kijken; geen verbindknop.

**Importeren en sorteren** (stappen onder elkaar)
1. *Nieuwe foto's* (huidig Ophalen) – wacht op telefoon.
2. *Vernieuwen* – wijzigingen in de bibliotheek-kopie op de telefoon naar de laptop – wacht op telefoon.
3. *Sorteren* – import in de juiste tripmap – werkt zonder telefoon.
4. *Nakijken* – twijfel en datumvragen – werkt zonder telefoon.

**Exporteren**
1. *Naar telefoon* (huidig Bijwerken) – met vangnet (§6.3) – wacht op telefoon.
2. *Back-up* – externe schijf – wacht op schijf.

**Bibliotheek** (nieuw)
```
2026-12 Shenzhen en Hongkong          [ Verplaats 6 naar… ▾ ]  [ Ongedaan maken ]
── do 4 dec ─────────────────────────
 [▣][▣][▢][▢][▢][▢][▢][▢]
── vr 5 dec ─────────────────────────
 [▢][▢][▣][▣][▣][▣][▢]
```
- Mappenboom links (jaren, trips, Albums), plaatjes rechts, gegroepeerd per dag (alleen weergave, geen echte map).
- Selecteren (klik, shift-klik), "Verplaats naar…" een trip/map, of "Nieuwe trip maken" met deze foto's.
- Elke verplaatsing in het logboek; **Ongedaan maken** zet de laatste verplaatsing terug.
- Klik op een plaatje = groot bekijken (pijltjes vorige/volgende).

## 6. Hoe het werkt

### 6.1 Het venster
- Opstartbestand `start.pyw` (geen zwart venster via `pythonw`) start de bestaande server in een
  achtergrondthread en opent één venster met pywebview (Windows: WebView2/Edge).
- Snelkoppeling met eigen icoon op bureaublad en in het startmenu (gemaakt door het installatiescript).
- Al open? Dan het bestaande venster naar voren halen in plaats van een tweede starten.
- Venster sluiten terwijl een actie loopt: vragen "Er loopt nog een actie. Stoppen en sluiten?"; stoppen
  gebeurt tussen twee bestanden (bestaand stopmechanisme). Een onderbroken actie wordt bij de volgende start
  gemeld (bestaat al: `_herstel_onderbroken`).
- Fouten bij het opstarten (bijv. pakket ontbreekt) in een gewoon Windows-meldvenster, plus logbestand.

### 6.2 Vernieuwen (telefoon → laptop)
- Na elke geslaagde **Exporteren** en **Vernieuwen** bewaart de app een **momentopname** van de
  bibliotheek-kopie op de telefoon: per bestand pad, grootte, tijd (`werkmap/telefoon_stand.json`, per telefoon).
- Vernieuwen vergelijkt de telefoon nu met die momentopname:
  - **Nieuw op telefoon** (binnen de kopie) → ophalen naar dezelfde plek op de laptop.
  - **Verplaatst of hernoemd** (zelfde bestand, andere plek: herkend op naam + grootte) → op de laptop ook verplaatsen.
  - **Weg of in de prullenbak** → laptop-kopie naar quarantaine (`…\Verwijderd op telefoon`).
  - **Dubbelzinnig** (bijv. twee bestanden met dezelfde naam en grootte) → naar "Nakijken", niets automatisch.
- **Botsing**: als de laptop hetzelfde bestand sinds de momentopname zelf verplaatste (staat in het logboek),
  vraagt de app welke kant wint.
- Gewoon proef → overzicht ("5 verplaatst, 2 nieuw, 1 weggegooid") → uitvoeren.

### 6.3 Vangnet bij Exporteren
- Exporteren berekent eerst dezelfde vergelijking als Vernieuwen. Is er iets veranderd in de kopie op de
  telefoon: **niet exporteren**, melding "Op je telefoon is iets veranderd. Eerst vernieuwen." met knop erheen.
- Staan er nog niet-geïmporteerde nieuwe foto's: melding "Er staan nog 12 nieuwe foto's op je telefoon.
  Eerst importeren?" met *Importeren* of *Toch exporteren* (er gaat niets verloren).
- Pas daarna de bestaande proef van Naar telefoon.

### 6.4 Eerste keer (nog geen momentopname)
- De app kan dan niet weten welke kant iets veranderde. Eerste Vernieuwen toont de verschillen tussen telefoon
  en laptop als lijst; alleen "staat alleen op de telefoon" wordt voorgesteld om op te halen, de rest laat hij
  staan. Na afloop maakt hij de eerste momentopname. *(Keuze van Claude; zie §8.)*

### 6.5 Bibliotheek-scherm
- Nieuwe API: mappenboom, inhoud van een map (met datum uit de bestaande sorteercache), verplaatsen van een
  selectie (via `veilig_verplaatsen`, logboek), ongedaan maken van de laatste batch (alleen bestanden die nog
  op de doelplek staan).
- Plaatjes via de bestaande `/api/thumb`; video's krijgen voorlopig een vlak met speelicoon (geen ffmpeg).
- Verplaatsen telt als "laptop-wijziging" voor de botsingscontrole van §6.2.

## 7. Wat er blijft, wat verandert

- **Blijft:** alle acties en hun regels, telefoonkoppeling, datumlogica, trips, tests (55).
- **Verandert:** indeling van het scherm (zijbalk + Start + drie schermen in plaats van de MRT-lijn),
  opstarten (venster i.p.v. browser), Ophalen heet *Nieuwe foto's*.
- **Nieuw:** Vernieuwen, vangnet, momentopname, Bibliotheek-scherm, opstartbestand, snelkoppeling.
- De MRT-stationsstijl van ontwerp B komt terug als de stappenlijst binnen elk scherm.

## 8. Keuzes die Claude maakte (graag even nakijken)

1. Eerste Vernieuwen zonder momentopname: alleen ophalen wat alleen op de telefoon staat, rest laten (§6.4).
2. Verplaatst-herkenning op naam + grootte; bij twijfel naar Nakijken.
3. Weggegooid op telefoon → quarantaine-submap "Verwijderd op telefoon".
4. Eén venster tegelijk; sluiten tijdens een actie vraagt eerst.
5. Back-up blijft onder Exporteren (niet op Start).
6. Naam van het programma: **"LTC-app"** (gekozen door Idries).

## 9. Testen

- Automatisch: vergelijkingslogica (nieuw, verplaatst, weg, prullenbak, dubbelzinnig, botsing) met de
  nep-telefoon; vangnet; bibliotheek verplaatsen + ongedaan maken; alle bestaande tests.
- Scherm: klikroute en willekeurig klikken (Playwright) over alle schermen.
- Op de laptop: venster opent via snelkoppeling zonder zwart venster; echte telefoon *Vernieuwen* als proef;
  vangnet proberen door op de telefoon één foto te verplaatsen.

## 10. Daarna (buiten dit ontwerp)

Echte trips-lijst uit `plan3.py` (inclusief Shenzhen/Hongkong 4–7 dec) vóór het eerste echte sorteren.
