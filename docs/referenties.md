# Referenties (bronnen die de app gebruikt)

## Plaatsen en landen (19 dec 2026)
- **GeoNames** cities15000 (steden ≥ 15.000 inwoners), via het PyPI-pakket **geonamescache 3.0.2** (MIT). Data: CC BY 4.0, https://www.geonames.org. Omgezet naar `kern/steden.csv` (naam;lat;lon;land;inwoners), alleen gelezen. Gebruikt voor suggesties, tikfout-controle en "dichtstbijzijnde stad bij GPS" (max 50 km).
- Landnamen in het Nederlands: eigen lijst `kern/landen.txt` en `kern/landcodes.txt` (ISO-code → Nederlandse naam).
