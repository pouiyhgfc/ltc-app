# Testplan LTC-app met echte telefoon (proeftuin) — 10 dec 2026

Doel: alles van de app één keer echt laten werken met de echte Redmi, zonder risico. Claude test, Idries kijkt mee
en doet alleen wat een mens moet doen (kabel, toestemming op de telefoon). Daarna pas de echte bibliotheek.

## Veiligheid
- Proeftuin = `fotobeheer\testlab\` (kopieën van ~40 echte bestanden). De echte Fotobibliotheek wordt alleen gelezen.
- Eigen instellingen `config.test.json`, eigen poort 8790, eigen logboek/momentopname.
- Op de telefoon alleen: `Pictures/LTC_testlab` (bibliotheek-kopie) en `Pictures/LTC_testlab_camera` (nep-"nieuwe foto's"),
  beide met `.nomedia` (niet zichtbaar in Galerij/Polarsteps). Weggooien op telefoon gaat naar `_Opruimen`.
- Na afloop: testmappen naar `_Opruimen` (niets wissen; Idries gooit zelf weg).
- Claude bedient de app via de ingebouwde browser (tekst lezen, weinig screenshots) en start scripts met dubbelklik.

## Checklist
### 0. Proeftuin opzetten
- [ ] 0.1 Kopieer ~40 bestanden naar testlab: foto's, video's, WhatsApp (`-WA`), Snapchat, 108 MP, HEIC, namen met spatie/Arabisch/Chinees, een trip + dagmap
- [ ] 0.2 `config.test.json` + `start-testlab.bat`; ingebouwde browser bereikt `127.0.0.1:8790`
### 1. Basis
- [ ] 1.1 Start: telefoonstatus (verbonden / kabel los / toestaan), lampjes kloppen
- [ ] 1.2 Alle schermen openen zonder fout; video-voorplaatjes; scrollen apart
### 2. Exporteren — Naar telefoon
- [ ] 2.1 Proef → aantallen kloppen → Uitvoeren → op telefoon per bestand zelfde grootte
- [ ] 2.2 Tweede keer: "niets te doen"
- [ ] 2.3 Datum/metadata: md5 laptop = md5 telefoon; bestandstijd behouden
### 3. Vernieuwen (telefoon → laptop)
- [ ] 3.1 Eerste keer: momentopname
- [ ] 3.2 Op telefoon (script): 1 foto verplaatsen, 1 map hernoemen, 1 weggooien, 1 nieuwe → proef toont precies dit
- [ ] 3.3 Uitvoeren → laptop klopt; weggegooide in quarantaine; logboek + ongedaan
- [ ] 3.4 Vangnet: Export geweigerd zolang telefoon iets heeft wat laptop mist
- [ ] 3.5 Botsing (zelfde bestand op beide anders) → gedrag bekijken
### 4. Nieuwe foto's
- [ ] 4.1 5 nieuwe in `LTC_testlab_camera` → proef → ophalen naar import; dubbel herkend
### 5. Sorteren + Nakijken
- [ ] 5.1 Proef: trip/dag-indeling, dubbel → quarantaine, twijfel; Uitvoeren; tellingen
- [ ] 5.2 Nakijken: twijfel en datumvragen
### 6. Bibliotheek
- [ ] 6.1 Selecteren (shift), verplaatsen, nieuwe trip, ongedaan maken
### 7. Storingen
- [ ] 7.1 Kabel los tijdens export (Idries trekt) → nette melding; opnieuw → geen dubbele, geen `.part` (open punt)
- [ ] 7.2 Venster sluiten tijdens actie → vraagt eerst
- [ ] 7.3 Tweede keer app openen → venster naar voren
### 8. Metadata
- [ ] 8.1 Laptop → telefoon → laptop: EXIF-datum/GPS blijven (byte-gelijk)
- [ ] 8.2 Snapchat-kopie: UTC → plaatselijke tijd (Japan) op een kopie
### 9. Afronden
- [ ] 9.1 Rapport: werkt / fouten / verbeteringen (input voor nieuw sorteerscherm)
- [ ] 9.2 Testmappen naar `_Opruimen`

## Daarna (Idries)
Galerij fixen → meting (`meting.bat` + `meting/vergelijk.py`) → echte synchronisatie met proef → nieuw sorteerscherm.
