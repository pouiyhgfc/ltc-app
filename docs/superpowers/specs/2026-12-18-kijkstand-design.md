# Kijkstand "LTC Foto's" — ontwerp (kort)

Datum: 18 december 2026 · Status: voorstel, wacht op akkoord Idries

## Waarom
Verkenner is gemaakt voor bestanden, niet om door foto's heen te kijken. Idries wil een simpele, snelle viewer die zijn mappenstructuur volgt.

## Doelen
- Apart icoon "LTC Foto's" dat dezelfde app start met `--kijken`, direct in de kijkstand.
- Mappen volgen zoals ze op schijf staan (jaar → trip → dag). Geen eigen database of ordening.
- Raster per map, grote weergave met filmstrip, ←/→ bladeren, zoomen op de foto in volle kwaliteit, video's afspelen.
- "Toon in Verkenner" bij elke foto.

## Niet-doelen / anti-doelen
- **Niets veranderen aan de huidige LTC-app.** Bestaande schermen, knoppen en gedrag blijven gelijk; de huidige tests blijven ongewijzigd groen.
- Alleen kijken: niet verplaatsen, niet wissen, geen metadata aanpassen.
- In de kijkstand geen opwarmen op de achtergrond (anders draait het twee keer). Miniaturen alleen op verzoek, uit dezelfde cache.

## Aanpak (gekozen: A)
A. Kijkstand in de LTC-app met een eigen snelkoppeling (gekozen: hergebruikt cache, miniaturen en mapkennis).
B. Losse tweede app: afgewezen, dubbele miniaturen of gedeelde code.
C. Bestaande viewer (ImageGlass, XnView MP): afgewezen, kent geen trips/dagen.

## Hoe
- `app.py --kijken [pad]`: eigen venstertitel "LTC Foto's", eigen poort als de gewone app al draait, laadt `static/kijken.html`.
- Alleen nieuwe bestanden voor het scherm: `static/kijken.html`, `kijken.js`, `kijken.css`.
- Server: alleen lees-routes erbij. Bestaande `/api/bib/map` en `/api/thumb` hergebruiken; nieuw `/api/bestand` (origineel, met Range voor video's, alleen binnen de bibliotheek) en `/api/kijk/verkenner` (opent `explorer /select`).
- HEIC/HEIF: de server zet het bestand bij openen om naar een JPEG op volle grootte (hoge kwaliteit) en bewaart die in de cache. Zoomen werkt dan op volle kwaliteit. Het origineel blijft onaangeroerd.
- HEVC-video: eerst direct afspelen proberen (WebView2 kan HEVC als de laptop het in hardware ondersteunt). Lukt dat niet, dan zet de server die ene video één keer om naar H.264 in de cache (ffmpeg, max 2 kernen, lage prioriteit, voortgang zichtbaar). Daarna speelt hij altijd direct. Eerst op de laptop meten hoeveel video's HEVC zijn.
- Toetsen: ←/→, spatie (video), scroll/dubbelklik (zoom), F (volledig scherm), Esc (terug naar raster).

## Aan de bouwer
Opmaak van raster en filmstrip, zoomgedrag, precieze poortkeuze.

## Wijziging 19 dec (op verzoek van Idries)
- Weggooien mag in de kijkstand: Delete → quarantaine (`/api/bib/weggooien`), Ctrl+Z → terug (`/api/bib/ongedaan`), zelfde batch als Bibliotheek. Andere acties blijven geblokkeerd (`KIJK_MAG` in `app.py`).
- Volledig scherm-knop, eigen videobalk, sneller laden (eerst miniatuur 1600 px, origineel bij zoomen of na korte pauze; cache-headers).
