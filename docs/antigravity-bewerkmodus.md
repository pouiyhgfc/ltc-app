# Opdracht Antigravity: scherm van de bewerkmodus (LTC Foto's)

**Branch:** maak `bewerkmodus-scherm` vanaf `origin/bewerkmodus` in `C:\Users\Idrie\ltc-app-werk`.
**Wat:** Taak 5, 6 en 7 uit `docs/superpowers/plans/2026-12-22-bewerkmodus.md`. Lees dat plan helemaal, ook Global Constraints en Review Focus. De servercode (Taak 1 t/m 4) is af en getest.
**Werkwijze:** eerst Opus een kort stappenplan in `docs/antigravity-verslag.md`, dan Gemini bouwen. Per taak eerst de falende UI-test, dan bouwen, dan een commit.

## Alleen deze bestanden
`static/bewerken.js` (nieuw), `static/bewerken.css` (nieuw), `static/kijken.html`, `static/kijken.js`, `static/kijken.css`, `tests/kijk_ui_test.py`, `docs/antigravity-verslag.md`.
Niet aankomen: `kern/`, `app.py`, `kijken.pyw`, `acties/`, `static/schermen.js`, `static/gedeeld.*`, `static/thema.css`, `data*/`, `config*.json`, `trips*.json`, `.venv/`. Klopt iets in de server niet: opschrijven in het verslag, niet zelf aanpassen. Alleen testen met de demo of eigen gemaakte bestanden, nooit met de echte bibliotheek. Tests nooit afzwakken.

## De server (exact)
| Adres | Antwoord |
|---|---|
| `GET /api/kijk/bewerk/recept?pad=` | `{soort:"foto"/"video", recept, kan_terug, origineel_weg}`; 400 + `{fout}` als het type niet kan |
| `GET /api/kijk/bewerk/bron?pad=` | foto: JPEG van het origineel, max 1600 px, rechtop, sRGB. Video: het originele bestand |
| `GET /api/kijk/bewerk/knip?pad=&t=` | `{t}`: waar de knip echt begint |
| `GET /api/kijk/bewerk/stand` | `{wacht, klaar:[{nr,oud,pad}], fouten:[{nr,pad,fout}]}`; onthoud het hoogste `nr` dat je verwerkt hebt |
| `POST /api/kijk/bewerk/opslaan` | `{pad, recept}` -> `{ok:true}`, direct |
| `POST /api/kijk/bewerk/herstel` | `{pad}` -> `{pad}` (kan een andere naam zijn: `.jpg` wordt weer `.heic`) |
| `POST /api/kijk/bewerk/frame` | `{pad, t}` -> `{pad}` van de nieuwe foto |
| `POST /api/bib/ongedaan` | zoals nu, of `{geannuleerd: pad}` als er nog iets in de rij stond: toon "Bewerking geannuleerd" |
| `/api/kijk/video?pad=&bewerk=1` en `POST /api/kijk/omzetten {pad, bewerk:true}` | codec en omzetten van het originele bestand (HEVC in de bewerkmodus) |

**Recept foto:** `{draai:0|90|180|270, hoek:-45..45, uitsnede:null|{x,y,w,h}, belichting:-2..2, contrast, verzadiging, warmte: -1..1}`
**Recept video:** `{draai, van:null|sec, tot:null|sec, stil:bool}`; tijden gelden altijd voor het originele bestand.
Andere sleutels worden geweigerd. Een leeg recept opslaan is hetzelfde als terug naar het origineel.

**Volgorde beeld:** eerst `draai` rechtsom, dan `hoek` rechtsom rond het midden (beeldmaat blijft gelijk), dan `uitsnede` als deel van dat beeld, dan de kleuren. Bij een hoek zonder uitsnede knipt de server zelf het grootste kader zonder lege hoeken: zie `kader()` in `kern/render.py`, neem dezelfde formule over.
**Kleuren (rgb 0..1):** `rgb *= 2^belichting`; `r *= 1+0.18*warmte; b *= 1-0.18*warmte`; `rgb = (rgb-0.5)*(1+contrast)+0.5`; `lum = dot(rgb, (0.2126,0.7152,0.0722)); rgb = lum + (rgb-lum)*(1+verzadiging)`; pas helemaal aan het eind begrenzen op 0..1.

## Let op
- **Oude plaatjes in de cache.** De browser bewaart `/api/thumb` en `/api/kijk/bestand` een uur. Zet na elke bewerking, herstel of Ctrl+Z `&v=<teller>` achter de adressen van die foto, ook in raster en filmstrip.
- Een HEIC krijgt na opslaan een `.jpg`-naam: pas `items`, de selectie en de geopende foto aan via `klaar` (`oud` -> `pad`).
- Bladert Idries snel verder en meteen terug, dan geeft `recept` al het recept dat nog wacht. Toon dat, ook al is het bestand zelf nog oud.
- `R` in de gewone kijkstand blijft alleen draaien in beeld. Alleen in de bewerkmodus wordt het opgeslagen.
- De bestaande toetsen `[ ] \ E C A` waren vrij. Toetsen werken niet als een dialoog open is of als je in een invoerveld typt.
- Raakt WebGL zijn context kwijt, dan opnieuw tekenen of terugvallen op het 2D-canvas.
- Alles in de stijl van `thema.css`, eenvoudig Nederlands, bruikbaar op 125% en 150% schaal en bij een venster van 560 x 480.
- Voeg de nieuwe toetsen toe aan het helpvenster (`#helpdialoog`).

## Klaar
`node --check static/bewerken.js static/kijken.js` en `tests/kijk_ui_test.py` geslaagd, verslag bijgewerkt (gedaan, niet gedaan, twijfels), branch `bewerkmodus-scherm` gepusht. Claude controleert daarna alles en zet het pas dan op de laptop.
