# Synchroniseren met vast ritme — ontwerp (17 dec 2026)

**Idries' ritme** (meestal na een trip, niet elke week): nieuwe foto's telefoon → laptop (Ophalen), sorteren of
gewoon in jaarmappen, daarna laptop → telefoon (Naar telefoon) zodat de telefoon gesorteerd staat.

**Wat hij wil**
- Laptop is de baas; Naar telefoon gaat één kant op. Geen verplichte "Vernieuwen" (telefoon → laptop) meer.
- Wat op de telefoonkopie niet meer op de laptop staat: **echt verwijderen** (Idries' keuze, 17 dec), na proef en Uitvoeren.
- Een logboek van elke synchronisatie (wanneer, hoeveel).
- Een waarschuwing waarop hij eerst "Toch doorgaan" moet kiezen: Naar telefoon terwijl er nog niet-opgehaalde foto's of
  telefoonwijzigingen zijn; en andersom Ophalen terwijl de laptop wijzigingen heeft die nog niet op de telefoon staan.
- Alleen verschillen overzetten, nooit alles opnieuw (bestond al: Ophalen op naam+grootte, Naar telefoon op pad+grootte).

**Claude's calls (veiligheid)**
- Verwijderen op de telefoon alleen als de laptop het bestand kent (naam+grootte in bibliotheek, import, twijfel,
  quarantaine of de lijst van ooit opgehaalde bestanden). Onbekend = "alleen op telefoon": blijft staan, staat in de proef.
- Gewijzigde versie: nieuwe versie eerst naast de oude zetten (`.ltcnieuw`), dan oude weg en nieuwe op zijn plek.
  Kent de laptop de oude telefoonversie niet (bv. op de telefoon bewerkt), dan gaat die zoals vroeger naar
  `_Opruimen/Vervangen door laptop`.
- Bevestigen wordt op de server gecontroleerd (`/api/uitvoeren` met `bevestigd`), niet alleen in het scherm.
- Logboek: `werkmap/synclog.json`, laatste 100 regels.
