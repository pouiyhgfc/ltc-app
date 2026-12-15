# Testrapport proeftuin met echte Redmi — 10 dec 2026

Proeftuin: `testlab\` (27→33 kopieën), `config.test.json` (poort 8790), telefoon `Pictures/LTC_testlab(_camera)` met `.nomedia`.

## Werkt (met echte telefoon)
| Test | Uitkomst |
|---|---|
| Telefoon herkennen, tellingen Start | ✓ |
| Vangnet: Export pas na Vernieuwen | ✓ |
| Export 27 bestanden (102 MB) | ✓ byte-gelijk (md5), ook naam met 日本/تجربة; bestandstijd behouden |
| Vernieuwen: verplaatst, map hernoemd, weggegooid (.trashed), nieuw | ✓ precies overgenomen; weggegooid → quarantaine; lege map opgeruimd |
| Rondreis laptop→telefoon→laptop | ✓ byte-gelijk, zelfde bestandstijd |
| Nieuwe foto's: 4 nieuw, 2 al aanwezig overgeslagen | ✓ |
| Sorteren: naar trip Okinawa (camera-datum, video GPS-tijdzone) | ✓ |
| Dubbel met andere naam (WhatsApp-kopie) | ✓ herkend → `_Dubbel bij import` |
| Bibliotheek: selecteren, verplaatsen, ongedaan | ✓ |
| Kabel los tijdens export | ✓ nette melding, geen half bestand; opnieuw → 7/7, 813 MB in 40 s |
| Video-voorplaatjes | ✓ echt beeld + speelknop (eerste keer laden traag) |

## Fouten gevonden en opgelost (met test)
1. Export zette `.nomedia` en prullenbak (`.trashed-…`) naar `_Opruimen` → nu genegeerd (zelfde lijst als Vernieuwen).
2. Export overschreef een op de telefoon bewerkte foto → telefoonversie gaat eerst naar `_Opruimen/Vervangen door laptop/<tijd>/`.
3. (eerder) Windows: taakbestand vervangen faalde bij gelijktijdig lezen → opnieuw proberen.
4. (eerder) Scrollen Bibliotheek, video-voorplaatjes, 108 MP traag.
Tests: 104 groen.

## Open punten / verbeteringen
- Een foto die alleen op de telefoon bewerkt is heet bij Vernieuwen "botsing" en de laptop houdt zijn versie. Beter: als de laptop hem sinds de momentopname niet veranderde → telefoonversie overnemen (laptopversie naar quarantaine). Keuze Idries.
- Fix 2 alleen met nep-telefoon getest; op echte telefoon bij volgende ronde.
- Venstertests (tweede keer openen, sluiten tijdens actie) nog op het echte venster.
- UX: scherm wisselen via adres werkt niet; "Vernieuw eerst" pas na Proefdraaien zichtbaar; dubbele bij Nieuwe foto's niet getoond; voorplaatjes zonder laad-teken; onduidelijk welk zwart venster dicht mag (alleen proeftuin).
- Snapchat-tijd: bestanden in de bibliotheek zijn goed (foto: Japanse tijd + `+09:00` + GPS; video: UTC volgens standaard). Verkeerde tijd zit waarschijnlijk in de weergave (Galerij toont in tijdzone van de telefoon = Taiwan, 1 uur verschil) of in bestanden buiten de bibliotheek. Voorbeeld van Idries nodig.
