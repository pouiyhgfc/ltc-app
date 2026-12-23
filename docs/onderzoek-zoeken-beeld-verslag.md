## 1. Advies (maximaal 10 regels)

1. **Beeldmodel:** Het eerste idee (**SigLIP 2 ViT-B/16** via ONNX Runtime) is sterk en blijft de beste keuze; kies specifiek **`siglip2-base-patch16-256`** (Apache 2.0) met **INT8** op CPU of **FP16** op GPU.
2. **Belangrijke nuance op SigLIP 2:** Door de meertalige Gemma-vocabulaire (256k tokens) is de tekst-encoder (~289M params) ruim 3× groter dan de beeld-encoder (~86M params); laad ze daarom gescheiden (alleen beeld tijdens indexeren, alleen tekst tijdens zoeken).
3. **OCR:** **RapidOCR** (Apache 2.0, ONNX) is de juiste basis, maar één enkel model dekt geen 5 talen goed; gebruik één lichte tekstdetector als snelle filter-gate plus taalspecifieke herkenners (**PP-OCRv5** voor CJK+EN+cijfers, plus **Latin** en **Arabic** op basis van GPS of fallback).
4. **Geen objectdetector in fase 1:** Een apart YOLO-model kost extra onderhoud en lost betrouwbaar tellen ("2 honden") bij afdekking toch niet volledig op; pas later toevoegen als kleine achtergrondobjecten echt gemist worden.
5. **Opslag & vectoren:** Géén vectordatabase. Een genormaliseerde `float16` **NumPy-matrix** (~26 MB in RAM voor ~16.750 frames) zoekt in 2–5 ms op CPU; OCR en voortgang gaan in een losse **SQLite**-database (FTS5 `trigram` + `unicode61` + genormaliseerde cijferkolom).
6. **Zoekbalk-combinatie:** Gebruik **Gated Hybrid Fusion**: herkende metadata filtert eerst, `"rest"` gaat parallel naar OCR en SigLIP 2 met harde afkapgrenzen (z-score + absolute drempel), gecombineerd met gewogen **Reciprocal Rank Fusion (RRF)**.
7. **Volgorde van bouwen:** (1) OCR + SQLite-index → (2) SigLIP 2 beeld-index (eerst foto's, daarna videoframes) → (3) Hybride query-router + getalregels + badges → (4) Achtergrondwerker met pauzeren/hervatten en CPU-begrenzing.
8. **Hardware-aanpak:** Start met standaard **`onnxruntime` op CPU** (meest stabiel, 4–6 threads, lage procesprioriteit); voeg later optioneel **`onnxruntime-directml`** (FP16) toe als de laptop een Intel- of NVIDIA-GPU blijkt te hebben.

---

## 2. Vergelijkingstabellen en modelkeuze (Onderzoek A, B en C)

### 2.1 Onderzoek A — Beeld begrijpen

| Model | Kwaliteit NL | Downloadgrootte (FP32 / gekwantificeerd) | RAM bij gebruik | Snelheid laptop-CPU (i7-13700H, per beeld) | Licentie | Kant-en-klare ONNX |
| --- | --- | --- | --- | --- | --- | --- |
| **SigLIP 2 Base ViT-B/16-256** (`google/siglip2-base-patch16-256`) | **Zeer goed** (meertalig WebLI + Gemma-tokenizer) | ~1,5 GB (FP32) / ~400–450 MB (INT8) *(mijn schatting o.b.v. ~375M params)* | Beeld: ~350–750 MB; Tekst: ~500 MB (INT8) – 1,4 GB (FP32) *(mijn schatting)* | ~60–120 ms (INT8) / ~120–220 ms (FP32) *(mijn schatting)* | Apache 2.0 | Ja (`onnx-community`) |
| **SigLIP 2 SO400M ViT-SO400M/14-384** | **Uitstekend** | ~4,5 GB (FP32) / ~1,2 GB (INT8) *(mijn schatting o.b.v. ~1,1B params)* | ~1,5–3,5 GB *(mijn schatting)* | ~450–900 ms (CPU) *(mijn schatting; te traag zonder GPU)* | Apache 2.0 | Ja (`onnx-community`) |
| **MobileCLIP 2 (S2 / B)** (`apple/ml-mobileclip`) | **Matig–zwak** (vooral Engels getraind) | ~140–600 MB (FP32/FP16) *(mijn schatting)* | ~300–700 MB *(mijn schatting)* | ~15–50 ms *(mijn schatting; ontworpen voor mobiel/CPU)* | Apple Sample Code License (check voorwaarden) | Beperkt / zelf exporteren |
| **OpenCLIP XLM-R Base ViT-B/32** (`laion/CLIP-ViT-B-32-xlm-roberta-base-laion5B`) | **Redelijk–goed** (verouderde 32×32 patches) | ~1,4 GB (FP32) / ~370 MB (INT8) *(mijn schatting)* | ~600 MB – 1,5 GB *(mijn schatting)* | ~40–90 ms *(mijn schatting)* | MIT | Ja (o.a. Immich / community) |
| **Jina CLIP v2** (`jinaai/jina-clip-v2`, 512×512) | **Zeer goed** (89 talen, hoge resolutie) | ~3,4 GB (FP32) / ~1,7 GB (FP16) *(gemeten door Jina: ~865M params, dec 2024)* | ~1,5–2,8 GB *(mijn schatting)* | ~350–700 ms *(mijn schatting; 512px is zwaar op CPU)* | CC-BY-NC 4.0 (privé OK) | Ja (officiële HF-repo) |
| **NLLB-CLIP-SigLIP Base** (`visheratin/nllb-clip-base-siglip`) | **Goed** (200 talen) | ~1,6–2,0 GB (FP32) *(mijn schatting)* | ~1–2 GB *(mijn schatting)* | ~100–200 ms *(mijn schatting)* | CC-BY-NC 4.0 | Beperkt / zelf exporteren |
| **OpenAI CLIP ViT-B/32** | **Zwak** (vrijwel alleen Engels) | ~600 MB (FP32) / ~150 MB (INT8) *(gemeten door OpenAI: ~151M params, 2021)* | ~300–600 MB *(mijn schatting)* | ~25–60 ms *(mijn schatting)* | MIT | Ja (veel bronnen) |

*Bronnen voor modelkenmerken: SigLIP 2 paper (Tschannen et al., arXiv:2502.14786, feb 2025), MobileCLIP 2 (Apple, `[github.com/apple/ml-mobileclip](https://github.com/apple/ml-mobileclip)`, 2024–2025), Jina CLIP v2 (`huggingface.co/jinaai/jina-clip-v2`, dec 2024), OpenCLIP (`[github.com/mlfoundations/open_clip](https://github.com/mlfoundations/open_clip)`, 2022–2025).*

**Kritische controle van het eerste idee (SigLIP 2 ViT-B/16):**
Het eerste idee is inhoudelijk raak: SigLIP 2 verslaat oudere meertalige CLIP-modellen op zowel korte termen als fijnere visuele details (16×16 patches in plaats van 32×32) en gebruikt een **sigmoïd-loss** (Tschannen et al., feb 2025), waardoor het meerdere onafhankelijke concepten in één foto beter kan herkennen dan softmax-CLIP. Twee aandachtspunten:

1. Kies **`patch16-256`** (of `224`), niet `naflex` in fase 1. `NaFlex` behoudt beeldverhoudingen (fijn voor lange bonnen), maar dynamische patch-afmetingen zijn lastiger te optimaliseren in ONNX Runtime op CPU.
2. Houd rekening met de **asymmetrische modelgrootte**: de beeld-encoder is klein (~86M parameters), maar de tekst-encoder (~289M parameters) is groot door de 256.000-token Gemma-vocabulaire. Laad tijdens achtergrond-indexeren uitsluitend `vision_model` en tijdens het zoeken uitsluitend `text_model`.

**Effect van kleinere versies (`fp16`, `int8`, `q4`):**

* **FP16 op CPU (i7-13700H):** De Intel i7-13700H (Raptor Lake) ondersteunt AVX2 en AVX-VNNI, maar **geen** AVX-512 FP16. Op een laptop-CPU is een FP16-model daardoor vaak **niet sneller** (en soms iets trager) dan FP32, omdat ONNX Runtime gewichten intern moet terugrekenen naar FP32. FP16 is wel de beste keuze voor **DirectML / NVIDIA-GPU** (halve schijfruimte en VRAM, verwaarloosbaar kwaliteitsverlies).
* **INT8 (dynamisch/statisch) op CPU:** Profiteert op de i7-13700H van VNNI-instructies. Verwachte winst: **~1,5× tot 2,5× sneller** en **~3,5× tot 4× kleiner** op schijf/RAM *(mijn schatting o.b.v. ONNX Runtime CPU-kwantificatiepatronen)*, bij typisch minder dan 1–2% verlies op retrieval-recall.
* **4-bit (`q4` / `q4f16`):** Kleinst op schijf, maar bij vision-transformers kan de rangschikking merkbaar instabieler worden. Praktisch advies: `vision_model` in **INT8** (CPU) of **FP16** (GPU), en `text_model` in **INT8** (voor laag RAM) — tekst-encoding draait maar één keer per zoekopdracht (<40 ms).

**Korte zoekwoorden vs. zinnen & vertalen naar Engels:**

* In de officiële SigLIP 2-documentatie (feb 2025) worden teksten in **kleine letters** (lowercase) en met vaste padding (`max_length=64`) gecodeerd.
* Kale zelfstandige naamwoorden ("strand") werken al behoorlijk in SigLIP 2, maar een lichte prompt-template geeft vaak iets hogere en stabielere marges tegenover achtergrondruis. In het Nederlands werkt een neutrale template zoals **`"een foto van {query}"`** het best voor losse zelfstandige naamwoorden (1–2 woorden). Voor volledige beschrijvingen (3+ woorden, zoals `"rode auto op brug"`) is de kale query of het **gemiddelde van 2 embeddings** (`norm(emb(query) + emb("een foto van " + query))`) het robuustst — kost slechts ~30 ms extra.
* **Vertalen naar Engels?** Voor alledaags Nederlands ("strand", "eten", "rode auto", "zonsondergang") is vertalen niet nodig; SigLIP 2 begrijpt dit direct. Voor niche-objecten of Engelse leenwoorden ("boardingpass") scoort Engels soms iets beter omdat Engels het grootste aandeel in WebLI vormt. Een aparte vertaal-AI toevoegen verhoogt de complexiteit onnodig; een simpel lokaal synoniemenlijstje voor 20–30 veelgebruikte termen (of pas als uit de testset blijkt dat NL tekortschiet) volstaat.

**Betrouwbaar stoppen (afkapgrens tegen onzinresultaten):**
Een beeld-tekstmodel geeft altijd een score aan alle 8.952 bestanden. Eén vaste cosinusdrempel (zoals `> 0.15`) faalt omdat de scoreverdeling per woord sterk verschilt ("strand" heeft gemiddeld hogere ruwe scores dan "2580" of "bordspel"). Gebruik een **drietraps-cutoff**:

1. **Z-score binnen de eigen bibliotheek (relatieve uitbijter):** Bereken voor de query over alle foto-embeddings het gemiddelde $\mu$ en de standaarddeviatie $\sigma$, en zet elke score om naar $z_i = (s_i - \mu) / \sigma$. Echte matches liggen doorgaans op **$z \ge 2{,}5$** (sterk vanaf $z \ge 3{,}2$) *(mijn schatting; te kalibreren op de testlijst in sectie 6)*. Als zelfs de #1 foto onder $z = 2{,}2$ blijft, is de hele query waarschijnlijk geen visueel concept in de bibliotheek (bijv. een willekeurig getal) → toon **0 beeldresultaten**.
2. **Absolute ondergrens op sigmoïd-kans / cosinus:** Combineer de z-score met een conservatieve absolute vloer (met de eigen `logit_scale` en `logit_bias` van SigLIP 2, of ruwe cosinus $> \tau_{\text{abs}}$, typisch rond $0{,}08\text{–}0{,}10$ voor SigLIP 2 *(mijn schatting — direct meten op een set onzinwoorden zoals "paarse giraf op ski's")*).
3. **Relatieve val vanaf #1:** Stop met tonen zodra de score onder `max(absolute_vloer, 0.72 * score_top1)` zakt (of maximaal 120 resultaten met een knop "Toon minder zekere resultaten").

---

### 2.2 Onderzoek B — Dingen herkennen en tellen

* **Voegt een apart objectdetectiemodel iets toe boven SigLIP 2?**
Alleen in specifieke gevallen. Omdat SigLIP 2 foto's verkleint naar 256×256 px, vallen kleine voorwerpen op de achtergrond (een klein verkeersbord, een kat in de verte) weg. Een detector als **YOLO11** (AGPL-3.0) of **RT-DETR** (Apache 2.0) ziet zulke objecten op hogere resolutie, maar kent standaard slechts de 80 COCO-klassen (dus wel "hond" en "auto", maar geen "boardingpass", "menukaart", "ramen" of "moskee"). Open-vocabulary detectors (zoals Grounding DINO / YOLO-World) zijn te traag voor 16.750 frames op een laptop-CPU. Voor één beheerder weegt de extra complexiteit in fase 1 niet op tegen de winst.
* **Kan "2 honden" of "5 personen" betrouwbaar?**
**Nee.** Contrastieve modellen zoals CLIP en SigLIP 2 zijn structureel onbetrouwbaar bij tellen: ze begrijpen "honden" en "meerdere", maar geven bij `"2 honden"` net zo makkelijk foto's met 1 of 4 honden terug (bekend uit o.a. de Winoground- en SugarCrepe-benchmarks). Zelfs met een apart detectiemodel (YOLO/RT-DETR op de klassen `dog` en `person`) blijft tellen foutgevoelig bij gedeeltelijk verscholen personen op groepsfoto's, spiegels, foto's op tv-schermen en omstanders ver op de achtergrond. De eerlijkste oplossing is in de zoekbalk duidelijk te tonen dat het om een **beeldmatch op het onderwerp** gaat, zonder exacte telling te beloven.

---

### 2.3 Onderzoek C — Tekst en getallen in foto's

| OCR-oplossing | Echte foto's (borden, menu's, bonnen) | Getallen (prijzen, codes, datums) | Talen (NL, EN, TC, JA, AR) | Snelheid CPU (1600 px, 4–6 threads) | Licentie | Integratie in Python Win11 |
| --- | --- | --- | --- | --- | --- | --- |
| **RapidOCR (PP-OCRv4 / v5 via ONNX)** | **Zeer goed** (sterk op scheve borden, neon, gekleurde achtergronden) | **Goed–zeer goed** (let op `0/O`, `1/l`, komma/punt) | **Alle 5**, via 1 detector + 2–3 losse rec-modellen (PP-OCRv5 bundelt CJK+EN) | Detectie: ~150–300 ms; Herkenning: ~150–400 ms *(mijn schatting)* | Apache 2.0 | **Uitstekend** (`pip install rapidocr`, geen PaddlePaddle nodig) |
| **PaddleOCR direct** | **Zeer goed** (zelfde modellen als RapidOCR) | **Goed–zeer goed** | **Alle 5** | Vergelijkbaar / iets zwaarder geheugen *(mijn schatting)* | Apache 2.0 | **Matig** (grote PaddlePaddle-afhankelijkheid, zwaarder onderhoud) |
| **Windows OCR (`Windows.Media.Ocr`)** | **Matig** (goed op schone bonnen/screenshots, zwak op scheve/donkere borden) | **Redelijk** op schone bonnen, mist vaker losse cijfers op borden | **Alle 5** (mits Windows-taalpakketten geïnstalleerd; 1 taal per aanroep) | ~50–150 ms per taal *(mijn schatting)* | Ingebouwd in Windows 11 | **Redelijk** (`winrt`-packages; afhankelijk van Windows-taalinstellingen) |
| **Tesseract 5** | **Zwak** op foto's in het wild (ontworpen voor vlakke scans) | **Matig** op foto's, goed op schone scans | **Alle 5** (>100 talen) | ~300–800 ms *(mijn schatting)* | Apache 2.0 | **Redelijk** (losse binary + `pytesseract`) |
| **EasyOCR** | **Redelijk–goed** | **Redelijk** | **Alle 5** (>80 talen) | ~1,5–4,0 s op CPU *(mijn schatting)* | Apache 2.0 | **Zwaar** (vereist volledige PyTorch-installatie) |
| **Surya OCR / VLM-OCR (bv. Florence-2, Qwen2.5-VL)** | **Goed tot uitstekend** (Surya vooral voor documenten; VLM ook voor foto's) | **Zeer goed** (VLM) | **Alle 5** | ~3–25 s per foto op CPU *(mijn schatting; te traag)* | Surya: GPL-3.0 + beperkte model-licentie; VLM wisselend | **Zwaar** (PyTorch/Transformers, te groot voor 1-persoons CPU-app) |

*Bronnen: PaddleOCR / PP-OCRv4 (2023) & PP-OCRv5 release (mei 2025, `[github.com/PaddlePaddle/PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR)`), RapidOCR (`[github.com/RapidAI/RapidOCR](https://github.com/RapidAI/RapidOCR)`), Microsoft Docs `Windows.Media.Ocr`, Tesseract (`[github.com/tesseract-ocr/tesseract](https://github.com/tesseract-ocr/tesseract)`), EasyOCR (`[github.com/JaidedAI/EasyOCR](https://github.com/JaidedAI/EasyOCR)`).*

**Vijf talen lezen zonder elke foto 5× te scannen:**
OCR bestaat uit twee losse stappen: **detectie** (waar staan tekstregels? — taalonafhankelijk) en **herkenning** (welke tekens staan in elk uitgesneden vakje? — taalafhankelijk).

1. **Snelle "geen tekst"-gate (stap 1):** Draai één keer het lichte detectiemodel (`PP-OCRv4_det` of `PP-OCRv5_mobile_det`, ~4–5 MB) op elke foto. Vindt de detector 0 tekstvakjes (of alleen vakjes kleiner dan ~12 px met confidence $< 0{,}5$), dan is de foto direct klaar. Bij een bibliotheek met veel natuur-, reis- en WhatsApp-foto's en weinig screenshots slaat dit naar verwachting **55–70%** van de foto's over voor de herkenningsstap *(mijn schatting)*.
2. **Taalroutering op de uitgesneden tekstvakjes (stap 2):**
* **PP-OCRv5** (mei 2025) herkent Traditioneel Chinees, Vereenvoudigd Chinees, Japans, Engels en cijfers in **één** herkenningsmodel. Daarmee zijn 3 van de 5 talen (Traditioneel Chinees, Japans, Engels) plus cijfers in één gang afgedekt.
* Voor **Nederlands** (diakritische tekens als `é`, `ë`, `ï`) en **Arabisch** (rechts-naar-links) blijven de aparte herkenners `latin` en `arabic` nodig.
* **Gebruik de bestaande metadata!**
* Land = Nederland/België/Europa → draai `latin` (1 pass).
* Land = Taiwan/Japan/China → draai `PP-OCRv5` (of resp. `chinese_cht` / `japan`) (1 pass).
* Land = Marokko / Saoedi-Arabië / Midden-Oosten → draai `arabic` + `latin` (2 passes, *alleen op de kleine tekstcrops*, dat kost milliseconden).
* **Geen GPS** (WhatsApp/Snapchat verwijderen EXIF): draai eerst `PP-OCRv5` (of `latin`); alleen voor crops met lage herkenningszekerheid ($< 0{,}70$) draai je de andere herkenner (`latin` of `arabic`) en bewaar je per crop het resultaat met de hoogste gemiddelde confidence. Zo wordt geen enkele foto 5× gescand.





**Benodigde beeldgrootte voor OCR:**

* **320 px miniaturen:** Ongeschikt; bonnen, menukaarten en straatborden worden onleesbaar.
* **1600 px lange zijde (al aanwezig in de app!):** De ideale balans voor echte foto's. Prijzen op bonnen, treinnummers en menukaarten blijven scherp genoeg, terwijl de detectietijd op CPU beheersbaar blijft. Gebruik geen compressie onder 1280 px voor OCR; bij extreem lange verticale kassabonnen (hoogte > 2× breedte) kun je optioneel tot 2048 px gaan.

**Slim zoeken in foute OCR & geschiktheid van SQLite FTS5 `trigram`:**
Bewaar per foto naast de ruwe OCR-tekst (voor weergave) een **genormaliseerde zoekkolom** en een **cijferkolom**:

* **Unicode-normalisatie (NFKC):** Zet full-width Japanse/Chinese cijfers (`２５８０` → `2580`) en volledige breedte-letters om naar standaard tekens. Zet optioneel Arabisch-Indische cijfers (`٠١٢٣٤٥٦٧٨٩` → `0123456789`) om zodat zoeken op `2580` ook een Arabisch bord met `٢٥٨٠` vindt.
* **Arabische normalisatie:** Verwijder harakat (klinkertekens) en normaliseer alef-varianten (`أ إ آ → ا`), `ى → ي` en `ة → ه` (zowel bij indexeren als bij de zoekopdracht).
* **Cijfer- en confusable-normalisatie:**
* Verwijder spaties tussen cijfers rond komma's/punten (`12, 50` → `12.50` én `1250`; `06 - 1234 5678` → `0612345678`).
* Maak voor tokens die voor ≥50% uit cijfers bestaan een "herstelde" kopie waarin typische OCR-verwarringen zijn gecorrigeerd: `O/o → 0`, `I/l/| → 1`, `S → 5`, `B → 8` (dus `258O` wordt ook geïndexeerd als `2580`).


* **Is SQLite FTS5 met `trigram` geschikt voor NL, EN, Chinees, Japans en Arabisch?**
* **Gedeeltelijk — met één cruciale uitzondering!**
* `trigram` (ingebouwd sinds SQLite 3.34; standaard aanwezig in Python 3.11) werkt **uitstekend** voor deelstrings (`580` in `2580`), spatieloze talen (Chinees, Japans) en Arabisch, én vangt losse OCR-tikfouten op (een fout teken op positie 1 laat de rest van de trigrammen intact).
* **De valkuil:** Een trigram-index werkt **alleen bij zoektermen van 3 of meer tekens**. Queries van 2 tekens zoals **`台北`** (2 Chinese tekens!), **`15`** of **`NL`** leveren met FTS5 `trigram` **0 resultaten** op!
* **De oplossing (eenvoudig en razendsnel):** Combineer in SQLite:
1. `ocr_fts_trigram` (`tokenize='trigram'`) voor alle zoektermen van **$\ge 3$ tekens** (deelstrings, CJK ≥3 tekens, fout-tolerantie).
2. `ocr_fts_word` (`tokenize='unicode61 remove_diacritics 2'`) voor exacte woordmatches in Latijns/Arabisch (ook korte woorden zoals `ok`, `15`).
3. Voor queries van **1–2 tekens** (zoals `台北` of `15`): een directe `WHERE ocr_norm LIKE '%台北%'` (voor CJK) of een exacte token-lookup in de tabel `ocr_numbers` (voor `15`). Bij 8.952 rijen (waarvan ~2.500–3.500 met tekst) duurt dat in SQLite **< 3 ms**.





---

## 3. Ontwerp van de zoekbalk (Onderzoek D)

### 3.1 Combineren van metadata, OCR en beeld

**Vergelijking van combinatiemethoden:**

1. **Gewogen lineaire scorecombinatie:** Tel genormaliseerde scores op ($w_1 S_{\text{meta}} + w_2 S_{\text{ocr}} + w_3 S_{\text{beeld}}$). *Nadeel:* De schalen zijn ongelijksoortig (SQLite BM25 is onbegrensd, metadata is binair 0/1, SigLIP-cosinus ligt tussen 0,05 en 0,25). Een kleine schaalfout laat het ene kanaal alles overheersen.
2. **Puur Reciprocal Rank Fusion (RRF):** $\text{RRF}(d) = \sum_{c} \frac{w_c}{K + \text{rank}_c(d)}$ (standaard $K = 60$). *Voordeel:* Volledig schaalonafhankelijk, simpel en bewezen robuust. *Nadeel:* Zonder drempels krijgt ook de beste *onzinmatch* rang 1 en duwt echte resultaten weg; daarnaast horen duidelijke metadata-filters (zoals `japan` of `november`) de zoekruimte te *beperken*, niet slechts een bonuspunt te geven.
3. **Gated Hybrid Fusion (Gekozen ontwerp):**
* **Stap 1 — Query-ontleding (bestaande parser uitbreiden):** De bestaande parser splitst de invoer in `metadata_filters` (plaats, land, datum, media, app, map), `getal_tokens`, `negatie_termen` (na `"zonder"` / `"geen"` / `"without"`) en `rest`.
* **Stap 2 — Harde filter op eenduidige metadata:** Als `metadata_filters` niet leeg is (bijv. `land=Japan`, `maand=november`), beperk je eerst de kandidatenset $C$ tot die foto's. *(Uitzondering: als een filter tot 0 resultaten leidt, val zacht terug met een melding "Geen foto's gevonden met filter X; zoekresultaten zonder filter:").*
* **Stap 3 — Parallel zoeken binnen $C$ op OCR en Beeld (met afkapgrens!):**
* **OCR-kanaal:** Zoek op `rest` (+ eventuele getallen) in `ocr_fts_trigram`, `ocr_fts_word` en `ocr_numbers`. Alleen echte hits komen in de OCR-ranglijst $R_{\text{ocr}}$.
* **Beeldkanaal (SigLIP 2):** Bereken de query-embedding en neem het matrixproduct over $C$. Filter streng met de drietraps-cutoff (sectie 2.1: $z \ge 2{,}5$ én boven absolute vloer). Alleen kwalificerende hits komen in $R_{\text{beeld}}$.


* **Stap 4 — Gewogen RRF over de gekwalificeerde lijsten:**

$$\text{Score}(d) = \frac{w_{\text{ocr}}}{K + \text{rank}_{\text{ocr}}(d)} + \frac{w_{\text{beeld}}}{K + \text{rank}_{\text{beeld}}(d)} + \text{bonus}_{\text{bestandsnaam}}(d)$$



Met $K = 40$ en intentie-afhankelijke gewichten:
* **Standaard woord/zin** ("strand", "menukaart"): $w_{\text{beeld}} = 1{,}0$, $w_{\text{ocr}} = 0{,}8$ (dubbele match — bijv. een foto die én op een menukaart lijkt én het woord "menukaart" bevat — stijgt direct naar #1).
* **Getal / code / buitenlands schrift zonder bekende vertaling** ("2580", "台北"): $w_{\text{ocr}} = 2{,}0$, $w_{\text{beeld}} = 0{,}4$ (of beeld uit bij pure cijfers).





### 3.2 Regels voor dubbelzinnige getallen en uitlegbaarheid

**Duidelijke regels voor getallen in de zoekbalk:**

| Type getal | Voorbeeld | Primaire behandeling | Secundaire behandeling / UI voor de gebruiker |
| --- | --- | --- | --- |
| **4 cijfers in jaartalbereik (1990–2030)** zonder context | `"2025"` | **Hard datumfilter:** alle foto's uit jaar `2025` (gesorteerd op datum, nieuwste eerst). | Toon direct onder de zoekbalk een klikbare chip: **`Jaar: 2025 (1.840)`** · **`Zoek "2025" in tekst/bestandsnaam (19)`**. |
| **4 cijfers in jaartalbereik mét een ander woord** | `"strand 2025"` of `"bon 2025"` | Datumfilter `jaar=2025` + `"strand"` naar beeld/OCR. | Zelfde klikbare wissel-chip als iemand toch tekst `"2025"` bedoelde. |
| **1–2 cijfers (1–31) mét maandnaam** | `"15 november"` | **Hard datumfilter:** `dag=15` én `maand=11`. | Geen dubbelzinnigheid. |
| **1–2 cijfers (1–31) zónder maandnaam** | `"15"` | **Geen** datumfilter! Zoek als exact cijfertoken in **OCR** (prijzen, huisnummers, perronnummers, rugnummers) en **bestandsnaam**. Beeld-AI uit. | Toon bovenaan een optionele chip: **`Of filter op dag 15 van elke maand (294)`**. |
| **Overige getallen (3+ cijfers buiten 1990–2030, bedragen, codes)** | `"2580"`, `"12,50"`, `"0612"` | Direct naar **OCR-cijferindex** (exacte match vóór deelstring) + **bestandsnaam**. Beeld-AI uit (SigLIP 2 kan willekeurige getallen niet betrouwbaar lezen). | Toon optioneel aantal bestandsnaam-matches apart of met duidelijke badge. |

**Uitlegbaarheid — hoe laat je zien waaróm een foto gevonden is?**
Elke treffer krijgt tijdens het samenvoegen een lijstje `match_reasons` (maximaal 2 compacte pil-badges zichtbaar op de miniatuurkaart of bij hover):

* **Metadata:** `📍 Kyoto` · `📅 nov 2026`
* **OCR-tekst:** `📝 Tekst: "...2580..."` (korte snippet van 20–30 tekens met het gevonden woord vetgedrukt; bij hover eventueel een dun gekleurd kadertje op de foto rond de opgeslagen OCR-boundingbox!).
* **Beeld-AI:** `🖼️ In beeld: strand (sterk)` — vertaal de z-score naar een menselijk label (`sterk` bij $z \ge 3{,}5$, `waarschijnlijk` bij $z \ge 2{,}5$), geen onbegrijpelijke kommagetallen zoals `0.184`.
* **Video:** `🎬 Video 0:14 · In beeld: strand` — klikken opent de video direct op seconde 14.

### 3.3 Alle 13 voorbeelden stap voor stap uitgewerkt

1. **`"strand"`**
* *Ontleding:* Metadata = leeg; `rest` = `["strand"]`.
* *Kanalen:* Beeld (SigLIP 2 met prompt `"een foto van een strand"` + `"strand"`) én OCR (`ocr_fts_word` voor "strand" op borden).
* *Fusie:* Gewogen RRF ($w_{\text{beeld}}=1{,}0, w_{\text{ocr}}=0{,}8$). Foto's die én strand tonen én een strandbord bevatten komen bovenaan, gevolgd door alle sterke strandfoto's (en videoframes) tot aan de afkapgrens.
* *Gebruiker ziet:* Ranglijst met badges zoals `🖼️ In beeld: strand (sterk)` en `🎬 0:08 · In beeld: strand`.


2. **`"strand japan"`**
* *Ontleding:* Bestaande parser herkent `land=Japan` → `metadata_filters = {country: "Japan"}`; `rest` = `["strand"]`.
* *Kanalen:* Filtert de 8.952 bestanden eerst naar alle foto's/video's in Japan (bijv. 900 bestanden). Binnen die 900 zoekt SigLIP 2 (plus OCR) op `"strand"`. *Belangrijk:* Gebruik voor de z-score-cutoff het gemiddelde/$\sigma$ over de *hele* bibliotheek (niet alleen over de 900 Japan-foto's), zodat als er geen strandfoto in Japan is, niet alsnog de "meest strand-achtige tempel" wordt getoond!
* *Gebruiker ziet:* Filterchip `[Land: Japan ×]` onder de balk; resultaten met `📍 Japan` + `🖼️ In beeld: strand`.


3. **`"eten kyoto november"`**
* *Ontleding:* `metadata_filters = {city: "Kyoto", month: 11}`; `rest` = `["eten"]`.
* *Kanalen:* Harde filter op Kyoto + november; binnen die selectie SigLIP 2 op `"eten"` / `"een foto van eten"` (en OCR).
* *Gebruiker ziet:* Chips `[Plaats: Kyoto ×] [Maand: november ×]`; resultaten met gerechten, ramen, restaurants en badges `📍 Kyoto · nov` + `🖼️ In beeld: eten`.


4. **`"2580"`**
* *Ontleding:* 4-cijferig getal buiten 1990–2030 → `type=NUM_CODE`. Metadata = leeg.
* *Kanalen:* **Beeld-AI overgeslagen** (voorkomt ruis). Zoek in `ocr_numbers` (exact `"2580"`, daarna deelstring via `trigram` zoals `"12580"` of `"25,80"` en confusable-variant `"258O"`) én bestandsnaam (`IMG_2580.JPG`).
* *Fusie:* Exacte OCR-matches bovenaan, daarna deelstring-OCR en bestandsnaam-matches.
* *Gebruiker ziet:* Badges `📝 Tekst: "¥2580"` of `📄 Bestand: IMG_2580.JPG`.


5. **`"2025"`**
* *Ontleding:* 4-cijferig getal binnen 1990–2030 → `type=AMBIGUOUS_YEAR`.
* *Kanalen:* Primaire weergave = metadata-filter `year=2025`. Tegelijk draait een lichte tel-query op OCR + bestandsnaam voor `"2025"` (<5 ms).
* *Gebruiker ziet:* Alle foto's uit 2025 (chronologisch), met direct boven het raster twee chips: **`[📅 Jaar 2025 (actief)]`** en **`[📝 Als tekst/bestandsnaam: 14 resultaten]`**. Eén klik schakelt over.


6. **`"15"`**
* *Ontleding:* 2-cijferig getal zonder maand → `type=AMBIGUOUS_SHORT_NUM`. Géén automatische datumfilter.
* *Kanalen:* Zoek exact cijfertoken `"15"` (en prijzen `"15.00"`, `"€15"`, `"15,"`) in `ocr_numbers` + bestandsnaam. Beeld-AI uit. Tel parallel hoeveel foto's op dag 15 zijn gemaakt.
* *Gebruiker ziet:* Foto's van borden, perrons, prijzen of huisnummers met `15` (`📝 Tekst: "Spoor 15"`), plus bovenaan een klikbare suggestie: **`[📅 Filter op dag 15 van de maand]`**.


7. **`"rode auto"`**
* *Ontleding:* Metadata = leeg; `rest` = `["rode auto"]` (visueel attribuut + object).
* *Kanalen:* SigLIP 2 (prompt-ensemble `"rode auto"` + `"een foto van een rode auto"`). SigLIP 2 bindt kleur + object beduidend beter dan oudere CLIP ViT-B/32-modellen. OCR draait mee maar zal weinig hits geven.
* *Gebruiker ziet:* Foto's met rode auto's, badge `🖼️ In beeld: rode auto (sterk)`.


8. **`"menukaart"`**
* *Ontleding:* Metadata = leeg; `rest` = `["menukaart"]`.
* *Kanalen:* Zowel SigLIP 2 (herkent het uiterlijk van een menukaart, ook in Japan/Taiwan!) als OCR (vindt het letterlijke woord "menukaart" of "menu").
* *Extra slimheid:* Een menukaart bevat bijna altijd veel OCR-tekst; bij dubbele match (beeld + OCR) schiet hij naar boven, maar ook een Japanse menukaart zonder het Nederlandse woord "menukaart" wordt via SigLIP 2 gevonden.
* *Gebruiker ziet:* `🖼️ In beeld: menukaart` (en eventueel `📝 Tekst: "Menukaart"`).


9. **`"boardingpass"`**
* *Ontleding:* Metadata = leeg; `rest` = `["boardingpass"]`.
* *Kanalen:* SigLIP 2 (herkent vliegtickets/QR-codes/gate-lay-out) én OCR (let op spatie-varianten: normaliseer `"boarding pass"` en `"boardingpass"`, of match via trigram op `"boarding"`).
* *Gebruiker ziet:* Vliegtickets en screenshots van instapkaarten met `🖼️ In beeld: boardingpass` en/of `📝 Tekst: "BOARDING PASS"`.


10. **`"台北"`**
* *Ontleding:* 2 Traditioneel Chinese tekens. Check eerst of de bestaande plaats-mapping alias `"台北" → Taipei` kent!
* *Kanalen:*
* **OCR:** Omdat het 2 tekens zijn, slaat de router FTS5 `trigram` over en gebruikt direct `WHERE ocr_norm LIKE '%台北%'` (vindt straatnaamborden, treintickets, metro-uithangborden met `台北`).
* **Metadata (als alias aanwezig):** Foto's met GPS in Taipei.
* **Beeld (SigLIP 2):** SigLIP 2 begrijpt Traditioneel Chinees en herkent bekende Taipei-landmarks (zoals Taipei 101).


* *Fusie:* OCR-matches met exact `台北` bovenaan ($w_{\text{ocr}}=2{,}0$), aangevuld met sterke beeldmatches en een chip `[📍 Plaats: Taipei (X)]` als metadata-optie.
* *Gebruiker ziet:* `📝 Tekst: "台北車站"` en `🖼️ In beeld: 台北`.


11. **`"مطعم"`** (Arabisch voor "restaurant")
* *Ontleding:* 4 Arabische tekens → Arabische normalisatie toepassen.
* *Kanalen:*
* **OCR:** Zowel `ocr_fts_word` als `ocr_fts_trigram` op genormaliseerde Arabische OCR-tekst (vindt gevels en bonnen met `مطعم`).
* **Beeld (SigLIP 2):** SigLIP 2 is getraind op Arabisch en koppelt `مطعم` ook semantisch aan foto's van restaurants.


* *Fusie:* Gewogen RRF ($w_{\text{ocr}}=1{,}8, w_{\text{beeld}}=1{,}0$): foto's met het woord `مطعم` op de gevel bovenaan, gevolgd door restaurantfoto's.
* *Gebruiker ziet:* `📝 Tekst: "مطعم ..."` en `🖼️ In beeld: مطعم`.


12. **`"2 honden"`**
* *Ontleding:* Router herkent patroon `<klein getal 1–9> + <zelfstandig naamwoord>` → `aantal=2`, `onderwerp="honden"`.
* *Kanalen:* **Geen** datumfilter en geen harde belofte van exact tellen. SigLIP 2 zoekt op `"2 honden"` / `"twee honden"` (geeft foto's met honden, met lichte voorkeur voor meerdere honden, maar niet waterdicht).
* *Gebruiker ziet:* Hondenfoto's met een eerlijke subtiele melding boven het raster: *"Let op: exact tellen is bij beeldzoeken niet altijd nauwkeurig — toont foto's met honden."*


13. **`"zonsondergang zonder mensen"`**
* *Ontleding:* Router herkent het negatiewoord **`zonder`** (ook `geen`, `without`, `no`) en splitst in `pos = "zonsondergang"` en `neg = "mensen"`. *(Zonder splitsing straft een CLIP/SigLIP-model het woord "mensen" niet af, maar haalt juist foto's mét mensen op!)*
* *Kanalen:* Bereken in SigLIP 2 twee tekst-embeddings: $v_{\text{pos}}$ (`"een foto van een zonsondergang"`) en $v_{\text{neg}}$ (`"een foto met mensen"`).
* *Scoreformule:* Filter eerst op geldige zonsondergang-matches ($z_{\text{pos}} \ge 2{,}5$), en pas daarna een negatieve aftrek toe op foto's waar mensen sterk aanwezig zijn:

$$S_{\text{eind}}(i) = z_{\text{pos}}(i) - 0{,}8 \cdot \max(0,\; z_{\text{neg}}(i) - 1{,}0)$$


* *Gebruiker ziet:* Zonsondergangen zonder (of met nauwelijks) mensen bovenaan, en chip `[− zonder: mensen]`.



---

## 4. Schatting van tijd, geheugen en schijfruimte (+ E, F, G en H)

### 4.1 Video's (Onderzoek E)

* **Hoeveel beelden en hoe kiezen?**
WhatsApp- en Snapchat-video's zijn meestal kort (5 tot 30 seconden). Gebruik een eenvoudige, deterministische regel op basis van de videoduur $T$ (al bekend uit metadata of `ffprobe`):
* $T \le 5\text{ s}$: **1 frame** (op 50%).
* $5 < T \le 20\text{ s}$: **3 frames** (op 20%, 50%, 80%).
* $T > 20\text{ s}$: **1 frame per 8–10 seconden**, met een harde bovengrens van **8 frames** per video (voorkomt dat een enkele lange opname de index domineert).
* **Snelle extractie:** Roep `ffmpeg` aan met `-ss <tijd>` **vóór** `-i <video>` (fast keyframe-seek; decodeert niet de hele video) en schaal direct naar 256 px voor SigLIP 2. Gooi vrijwel zwarte frames weg (gemiddelde helderheid $< 8$ of standaarddeviatie $< 5$ in NumPy).
* **OCR op video's?** In fase 1 **uitzetten** of beperken tot **1 middelste frame** per video; tekst lezen in video's is zelden de kernvraag en kost extra tijd.


* **Extra kosten voor 2.600 video's:**
Bij een geschat gemiddelde van **4 frames per video** levert dit $2.600 \times 4 = \mathbf{10.400}$ extra beelden op (totaal $6.352 + 10.400 = \mathbf{16.752}$ vectoren).

### 4.2 Techniek op Windows (Onderzoek G)

* **ONNX Runtime: CPU vs. DirectML vs. OpenVINO (en NVIDIA CUDA):**
* **`onnxruntime` (standaard CPU) — aanbevolen basis:** Eén klein pip-pakket, vrijwel geen driverproblemen, volledig stabiel voor zowel SigLIP 2 (INT8) als RapidOCR (dynamische vormen). Makkelijk koel en stil te houden via `SessionOptions`: zet `intra_op_num_threads = 4` (of `6`), `inter_op_num_threads = 1`, en start het achtergrondproces in Windows met `BELOW_NORMAL_PRIORITY_CLASS` (of `IDLE_PRIORITY_CLASS`).
* **`onnxruntime-openvino` (Intel CPU + Intel iGPU):** Specifiek geoptimaliseerd voor Intel Core-processors zoals de i7-13700H en Intel Iris Xe iGPU. Kan SigLIP 2 **1,5× tot 3× versnellen** *(mijn schatting)*, maar de installatie is groter en dynamische invoerformaten (zoals OCR-crops) geven vaker compatibiliteitsgedoe. Alleen zinvol als CPU-indexeren te lang duurt en er geen NVIDIA-GPU is.
* **`onnxruntime-directml` (elke DirectX 12 GPU: Intel Iris Xe én NVIDIA):** Grootste voordeel is dat het geen gigabytes aan CUDA-toolkits vereist. Gebruik bij DirectML een **FP16**-versie van SigLIP 2 (INT8 wordt matig versneld in DirectML). Houd RapidOCR gewoon op CPU, omdat variabele tekstcrop-formaten op DirectML trager of instabieler kunnen zijn.
* **`onnxruntime-gpu` (NVIDIA CUDA):** Snelste optie als er een NVIDIA-GPU aanwezig is (**5× tot 15× sneller** voor SigLIP 2), maar vereist juiste CUDA/cuDNN-DLL's — meer onderhoud voor één persoon. DirectML met FP16 is voor 16.752 frames bijna altijd eenvoudig genoeg.


* **Verschil tussen alleen CPU, Intel-GPU en NVIDIA-GPU:**
* *Alleen CPU:* Eenmalig inlezen duurt ca. 1–2 uur op de achtergrond; zoeken duurt ~30–60 ms (ruim binnen de 0,5 s eis). Volledig bruikbaar.
* *Intel iGPU (Iris Xe via DirectML/OpenVINO):* SigLIP 2-indexering ~2× sneller; weinig merkbaar verschil tijdens het zoeken zelf.
* *NVIDIA GPU (DirectML FP16 of CUDA):* SigLIP 2-indexering zakt van ~25–45 min naar ~2–6 min; maakt ook een zwaarder model (`siglip2-so400m` of `patch16-384`) of video-OCR comfortabel haalbaar.


* **Vectordatabase of NumPy?**
**NumPy is de beste keuze — een vectordatabase is overbodig.**
* Berekening: $16.752 \text{ vectoren} \times 768 \text{ dimensies} \times 2 \text{ bytes (float16)} = \mathbf{25{,}7\text{ MB}}$ in RAM.
* Een volledige cosinus-vergelijking (`scores = embeddings @ query_vec`, met vooraf L2-genormaliseerde vectoren) kost met NumPy/OpenBLAS op een i7-13700H slechts **~2 tot 5 milliseconden** *(mijn schatting)*. Zelfs als de bibliotheek vertienvoudigt naar 160.000 frames blijft brute-force NumPy onder ~40 ms, zonder extra server, zonder benaderingsfouten (exacte top-k) en met één simpel `.npy`-bestand.



### 4.3 Doorrekening: tijd, geheugen en schijfruimte (6.352 foto's + 2.600 video's)

Alle tijd- en RAM-getallen hieronder zijn **mijn schatting** voor een Intel i7-13700H (gedempt op 4–6 threads voor rustige achtergrondwerking; geen koeler-herrie). Schijfmaten voor embeddings zijn exact berekend.

| Onderdeel | Berekening | CPU-only (stil, 4–6 threads) | Met Intel iGPU (DirectML/OV) | Met NVIDIA GPU (DirectML/CUDA) |
| --- | --- | --- | --- | --- |
| **FFmpeg videoframes** | 2.600 video's × 4 fast-seeks (~0,2 s/video) | ~9 min (6–13 min) | ~9 min | ~9 min |
| **SigLIP 2 beeld-index** | 16.752 frames (6.352 foto's + 10.400 videoframes) | **~25 min** (INT8, ~90 ms/f) / ~47 min (FP32) | ~10–15 min (FP16) | ~2–6 min (FP16) |
| **RapidOCR detectie-gate** | 6.352 foto's op max 1600 px (~220 ms/foto) | **~23 min** (16–32 min) | ~20–23 min (CPU blijft veiliger) | ~20–23 min (of ~5 min op CUDA) |
| **RapidOCR herkenning** | ~35% bevat tekst ≈ 2.220 foto's (~300 ms/foto incl. taalrouting) | **~11 min** (7–16 min) | ~11 min | ~11 min |
| **Totaal eenmalig inlezen** | *(zonder video-OCR)* | **~1,1 – 1,8 uur** | **~50 – 75 min** | **~40 – 55 min** |
| *Optioneel: video-OCR (1 frame/video)* | 2.600 frames (~35% tekst) | *+12 – 18 min* | *+12 – 18 min* | *+12 – 18 min* |
| **Zoektijd per query** | 1× `text_model` (~30–50 ms) + NumPy (3 ms) + SQLite FTS5 (5 ms) | **~40 – 80 ms** (ver onder 0,5 s) | ~20 – 50 ms | ~15 – 35 ms |

**Geheugengebruik (RAM — mijn schatting):**

* *Bestaande app (Python + WebView2):* ~150–300 MB.
* *Tijdens achtergrond-inlezen (na elkaar, niet tegelijk laden!):*
* SigLIP 2-taak (`vision_model` INT8 + ORT-buffers): **~350–650 MB**.
* OCR-taak (RapidOCR det + 1–2 rec + 1600px afbeelding): **~250–500 MB**.


* *Tijdens actief zoeken (model geladen):*
* SigLIP 2 `text_model` (INT8 ~300 MB + ORT-overhead ~250 MB) + NumPy embeddings (26 MB) + SQLite cache (~20 MB) = **~600 MB extra** (met FP32 `text_model`: ~1,4 GB extra).
* *Tip bij onbekend RAM (bijv. 8 GB):* Laad `text_model` pas bij de eerste vrije zoekopdracht en ontlaad automatisch na 10 minuten zonder zoekopdracht.



**Schijfruimte (alles in eigen app-map, 0 wijzigingen aan foto's):**

* `embeddings.npy`: $16.752 \times 768 \times 2\text{ B}$ = **25,7 MB** *(exact berekend)*.
* `search_index.sqlite` (OCR-tekst, bounding boxes, `ocr_numbers`, FTS5 trigram + unicode61, videoframe-tijdstippen, verwerkingsstatus): **~10–30 MB** *(mijn schatting)*.
* Modellen (SigLIP 2 INT8 ~430 MB of FP16 ~750 MB + RapidOCR det & 3–4 rec-modellen ~70–120 MB): **~500–900 MB** *(mijn schatting)*.
* Extra Python-pakketten (`onnxruntime`, `rapidocr`, `tokenizers`): **~150–300 MB** *(mijn schatting)*.
* **Totaal benodigd:** **~0,7 tot 1,3 GB** (op 505 GB vrij).

---

### 4.4 Gezichten — alleen advies als losse vervolgkeuze (Onderzoek F)

* **Hoe werkt lokaal groeperen?**
1. **Detectie + uitlijning:** Een detector (bijv. SCRFD of OpenCV YuNet) vindt gezichten en 5 ankerpunten (ogen, neus, mond) en draait elk gezicht recht.
2. **Embedding:** Een herkenningsmodel (ArcFace of SFace) maakt per gezicht een 128- of 512-dimensie vector.
3. **Groeperen (clustering):** **DBSCAN** of **Chinese Whispers** op cosinus-afstand groepeert gelijkende gezichten automatisch. De gebruiker geeft een cluster één naam ("Oma", "Adam"); nieuwe foto's worden vergeleken met het clustergemiddelde.


* **Licenties voor privégebruik:**
* **InsightFace (`buffalo_l` / `buffalo_s`):** De Python-code is MIT (`[github.com/deepinsight/insightface](https://github.com/deepinsight/insightface)`), maar de voorgetrainde modellen vallen expliciet onder **"non-commercial research purposes only"** (door de trainingsdatasets). Voor puur privé-thuisgebruik is dit feitelijk niet-commercieel, al blijft het strikt genomen een onderzoekslicentie.
* **OpenCV Zoo (`YuNet` + `SFace`):** Volledig permissieve licenties (**MIT / Apache 2.0**, `[github.com/opencv/opencv_zoo](https://github.com/opencv/opencv_zoo)`) en directe ONNX-modellen. Iets lagere nauwkeurigheid bij moeilijke hoeken dan InsightFace, maar juridisch het schoonst.
* **`dlib` / `face_recognition`:** BSL-1.0 / MIT, maar technisch verouderd (2017) en lastiger te installeren op Windows (C++-buildtools).


* **Privacyrisico's (ook bij 100% lokaal gebruik):**
Een database met biometrische gezichtsvectoren gekoppeld aan echte namen is uiterst gevoelig als een laptop wordt gestolen of als een map per ongeluk wordt meegeback-upt naar een onversleutelde cloud. Bewaar gezichtsdata daarom in een **aparte SQLite-database** die standaard uit staat (opt-in), en vertrouw op BitLocker-schijfversleuteling op Windows.
* **Hoe goed werkt het?**
Voor volwassenen met goed zicht op het gezicht zeer goed (>95% herkenning met InsightFace). Zwak bij zonnebrillen, scherp zijprofiel, donkere foto's en vooral **opgroeiende kinderen** (die vaak in 2–3 leeftijdsclusters uiteenvallen en handmatig samengevoegd moeten worden).

---

### 4.5 Leren van anderen (Onderzoek H)

| App | Licentie | Hoe lossen zij zoeken op? | Belangrijkste klachten van gebruikers | Les voor deze eigen app |
| --- | --- | --- | --- | --- |
| **Immich** (`[github.com/immich-app/immich](https://github.com/immich-app/immich)`) | **AGPL-3.0** | Aparte Python ML-service (ONNXRuntime) met o.a. CLIP / XLM-RoBERTa / SigLIP 2; PostgreSQL + `pgvector`/VectorChord; InsightFace voor gezichten; OCR pas laat toegevoegd. | (1) Zware Docker/Postgres-stack en hoog RAM-gebruik; (2) jarenlang geen goede combinatie van vrije tekst + metadata in één balk; (3) geen duidelijke afkapgrens, waardoor zoekopdrachten onderaan vol onzinresultaten staan. | Combineer metadata + tekst + beeld in één balk en bouw direct een strenge cutoff in. |
| **PhotoPrism** (`[github.com/photoprism/photoprism](https://github.com/photoprism/photoprism)`) | **AGPL-3.0** | Vaste TensorFlow-classificatie (vaste lijst van ~1000 labels) + FaceNet + eigen filtertaal (`country:jp`). | (1) Vrije beschrijvingen en specifieke scènes werken slecht door het vaste label-woordenboek; (2) geen sterke ingebouwde OCR; (3) zware CPU/RAM-belasting bij indexeren. | Gebruik geen vaste labels, maar open embeddings (SigLIP 2) + echte OCR. |
| **Ente Photos** (`[github.com/ente-io/ente](https://github.com/ente-io/ente)`) | **AGPL-3.0** | Volledig lokaal (*on-device*) via ONNX (CLIP/MobileCLIP) + lokale gezichtsherkenning vanwege end-to-end encryptie. | (1) Laptop/telefoon wordt warm en traag bij initieel indexeren; (2) Engelstalige CLIP-modellen scoren zwakker op niet-Engelse zoektermen; (3) minder sterk op tekst/getallen in foto's. | Begrens CPU-threads en procesprioriteit vanaf dag 1 en kies direct een meertalig model. |
| **digiKam** (`invent.kde.org/graphics/digikam`) | **GPL-2.0+** | Lokale C++/Qt-app met SQLite/MySQL, OpenCV YuNet/SFace voor gezichten, kleur/gelijkenis-zoeken; geen moderne ingebouwde CLIP+OCR zoekbalk. | Verouderde zoekervaring voor natuurlijke taal en een drukke, complexe interface. | Houd de UI minimaal: één zoekbalk met heldere badges en klikbare interpretatie-chips. |

---

## 5. Bouwplan in kleine stappen

### Stap 1 — SQLite-schema en pauzeerbare achtergrondwerker (skelet)

* **Wat:** Maak `search_index.sqlite` (met WAL-modus) met tabellen: `index_status` (`file_id`, `mtime`, `size`, `ocr_done`, `emb_done`, `error`), `ocr_text` (`file_id`, `raw_text`, `norm_text`, `lang`, `boxes_json`), `ocr_numbers` (`file_id`, `num_token`), `ocr_fts_trigram`, `ocr_fts_word`, en `video_frames` (`frame_id`, `file_id`, `timestamp_sec`, `emb_row`). Bouw een achtergrondthread/subprocess op lage CPU-prioriteit met een `pause_event` en opslag na elke 25 bestanden.
* **Test (goed genoeg als):** Je het indexeren halverwege stopt (of het venster sluit), opnieuw start en de werker exact verdergaat waar hij gebleven is zonder dubbele rijen; CPU-gebruik blijft onder ~45% en de UI-scroll blijft vloeiend.

### Stap 2 — OCR-pijplijn (RapidOCR + 5 talen + getalnormalisatie)

* **Wat:** Integreer RapidOCR met eerst de snelle detectie-gate op 1600 px, daarna taalroutering (GPS → `latin` / `PP-OCRv5` / `arabic`, of fallback bij lage confidence) en de normalisatiepijplijn (NFKC, Arabische normalisatie, cijferherstel `0/O`, `1/l`). Indexeer eerst een proefset van 300 foto's met bonnen, borden, menu's en normale foto's.
* **Test (goed genoeg als):** Minimaal 85% van leesbare prijzen, huisnummers, bonnen en niet-Latijnse borden uit de proefset terugvindbaar is via SQLite (inclusief deelstrings zoals `580` in `2580` en 2-teken queries zoals `台北` en `15`), en minstens de helft van tekstloze natuurfoto's in <300 ms wordt overgeslagen.

### Stap 3 — SigLIP 2 beeld-index voor foto's (NumPy)

* **Wat:** Laad alleen `vision_model` (INT8 op CPU) en verwerk de 6.352 foto's naar L2-genormaliseerde `float16`-vectoren in een vooraf gealloceerd/aangroeiend `.npy`-bestand (met `file_id`-mapping in SQLite). Voeg een aparte `text_model`-lader toe voor queries (met auto-unload na inactiviteit).
* **Test (goed genoeg als):** Een vrije zoekopdracht ("strand", "rode auto", "menukaart") binnen **< 0,5 seconde** antwoordt (warm model), en 5 onzin-queries (zoals `"paarse olifant op een surfboard"`) door de z-score + absolute cutoff **0 resultaten** opleveren.

### Stap 4 — Videoframes toevoegen (FFmpeg + SigLIP 2)

* **Wat:** Voeg de fast-seek frame-selectie toe (1–8 frames per video), sla zwarte frames over en schrijf de frame-embeddings in dezelfde NumPy-matrix met koppeling naar `(file_id, timestamp_sec)`. Groepeer bij het zoeken op `file_id` (beste frame bepaalt de score én de start-tijdstempel).
* **Test (goed genoeg als):** Een video uit de bibliotheek gevonden wordt op een scène halverwege de clip, elke video maar 1× in het resultaat staat, en het klikken het juiste tijdstip toont.

### Stap 5 — Eén zoekbalk: Query-router, Gated RRF, getalregels en badges

* **Wat:** Koppel de bestaande metadata-parser (`rest`-lijst) aan de nieuwe router: metadata-filter → parallel OCR + SigLIP 2 → negatie-afhandeling (`zonder`/`geen`) → getalregels (`2025`, `15`, `2580`) → gewogen RRF → badges (`📍`, `📝`, `🖼️`, `🎬`) en klikbare interpretatie-chips in de frontend.
* **Test (goed genoeg als):** De volledige testlijst van 30 zoekopdrachten (sectie 6) draait en ten minste 25 van de 30 een duidelijk relevante top-5 opleveren, zonder onzinresultaten bij onbestaande zoektermen.

### Stap 6 — Kwaliteitsslag & optionele GPU-versnelling

* **Wat:** Kalibreer de afkapgrenzen ($z$-drempel en $\tau_{\text{abs}}$) op de testresultaten uit stap 5. Voeg pas hier (indien gewenst) een instelling toe om `onnxruntime-directml` met FP16 te kiezen als de laptop een geschikte GPU heeft.
* **Test (goed genoeg als):** Her-indexeren van 200 foto's op GPU aantoonbaar sneller is zonder crash of geheugenlek, en de zoekresultaten inhoudelijk overeenkomen met CPU.

---

## 6. Testlijst van 30 zoekopdrachten in het Nederlands

*(Inclusief exact 8 opdrachten met getallen, gemarkeerd met `[getal]`.)*

**Enkelvoudige visuele begrippen (1–5)**

1. `strand`
2. `menukaart`
3. `boardingpass`
4. `zonsondergang`
5. `fiets`

**Attributen, scènes en samengestelde beschrijvingen (6–10)**
6. `rode auto`
7. `eten op tafel`
8. `uitzicht vanaf een berg`
9. `treinstation in het donker`
10. `kat op straat`

**Combinatie met metadata: plaats, land, datum, media (11–15)**
11. `strand japan`
12. `eten kyoto november`
13. `video zonsondergang`
14. `tempel taipei`
15. `koffie nederland`

**Opdrachten met getallen — 8 stuks (16–23)**
16. `[getal]` `2580` *(willekeurige code/prijs/bestandsnaam — alleen OCR + bestand)*
17. `[getal]` `2025` *(dubbelzinnig jaartal — primair jaarfilter + tekst-chip)*
18. `[getal]` `15` *(dubbelzinnig kort getal — primair OCR, geen automatische dagfilter)*
19. `[getal]` `15 november` *(eenduidige datum — hard datumfilter)*
20. `[getal]` `12,50` *(prijs op kassabon/menukaart — test komma/punt en spatie-normalisatie)*
21. `[getal]` `2 honden` *(tel-query — test eerlijke melding en honden-recall)*
22. `[getal]` `trein 402` *(combinatie begrip + nummer — test beeld + OCR samen)*
23. `[getal]` `06` *(telefoonnummer-prefix / kort getal op bon of bord)*

**Meertalige OCR en buitenlands schrift (24–27)**
24. `台北` *(2 tekens Traditioneel Chinees — test bypass van FTS5 trigram)*
25. `مطعم` *(Arabisch — test RTL-OCR, normalisatie en semantiek)*
26. `ラーメン` *(Japans katakana — test Japanse menukaarten/borden)*
27. `kassabon` *(documenttype — test combinatie OCR + beeld)*

**Negatie, fouttolerantie en negatieve afkap-tests (28–30)**
28. `zonsondergang zonder mensen` *(negatie-splitsing)*
29. `parkeren` *(test Nederlandse straatborden + eventuele lichte OCR-fouten)*
30. `groene onderzeeër in een woonkamer` *(onzin-test — moet **0** of "geen sterke matches" geven om de cutoff te bewijzen)*

---

## 7. Exacte downloadlinks, bestandsnamen, groottes en licenties

*Opmerking: exacte bestandsgroottes per kwantificatievariant op Hugging Face kunnen door latere re-exports licht verschuiven; controleer de exacte grootte op het tabblad "Files" vóór downloaden (zie ook sectie 8).*

| Component | Officiële bron / link | Bestandsnamen (typisch) | Geschatte grootte | Licentie |
| --- | --- | --- | --- | --- |
| **SigLIP 2 (originele gewichten & documentatie)** | `[https://huggingface.co/google/siglip2-base-patch16-256](https://huggingface.co/google/siglip2-base-patch16-256)` (paper: `[https://arxiv.org/abs/2502.14786](https://arxiv.org/abs/2502.14786)`, feb 2025) | `config.json`, `tokenizer.json`, `preprocessor_config.json` | ~1,5 GB (FP32 PyTorch) *(mijn schatting o.b.v. ~375M params)* | **Apache 2.0** |
| **SigLIP 2 ONNX (kant-en-klaar)** | `[https://huggingface.co/onnx-community/siglip2-base-patch16-256-ONNX](https://huggingface.co/onnx-community/siglip2-base-patch16-256-ONNX)` *(alternatief 224 px: `.../siglip2-base-patch16-224-ONNX`)* | `onnx/vision_model_quantized.onnx` (INT8) of `vision_model_fp16.onnx`; `onnx/text_model_quantized.onnx` (INT8) of `text_model_fp16.onnx`; `tokenizer.json` | Vision INT8: ~90 MB; Tekst INT8: ~300 MB; FP16 totaal: ~750 MB *(mijn schatting — exacte bestandsnamen op HF controleren)* | **Apache 2.0** |
| **RapidOCR (Python-pakket)** | `[https://github.com/RapidAI/RapidOCR](https://github.com/RapidAI/RapidOCR)` (`[https://pypi.org/project/rapidocr/](https://pypi.org/project/rapidocr/)`) | `pip install rapidocr onnxruntime` | ~15–25 MB (+ ~15 MB `onnxruntime` wheel) *(mijn schatting)* | **Apache 2.0** |
| **RapidOCR / PaddleOCR ONNX-modellen** | `[https://github.com/PaddlePaddle/PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR)` en model-releases via RapidOCR (`[https://huggingface.co/SWHL/RapidOCR](https://huggingface.co/SWHL/RapidOCR)` / GitHub Releases) | Detectie: `ch_PP-OCRv4_det_infer.onnx` (of `PP-OCRv5_mobile_det.onnx`); Herkenning: `ch_PP-OCRv5_rec_infer.onnx` (CJK+EN), `latin_PP-OCRv3_rec_infer.onnx` (of v4/v5), `arabic_PP-OCRv3_rec_infer.onnx` (of v4/v5) | Detectie: ~4,5 MB; per herkenner: ~8–25 MB; totaal ~50–120 MB *(mijn schatting)* | **Apache 2.0** |
| **Tokenizers (snel, zonder Transformers)** | `[https://github.com/huggingface/tokenizers](https://github.com/huggingface/tokenizers)` (`pip install tokenizers`) | Python wheel (Rust-backend, laadt `tokenizer.json` direct) | ~5–10 MB *(mijn schatting)* | **Apache 2.0** |
| **Optioneel GPU: DirectML** | `[https://github.com/microsoft/onnxruntime](https://github.com/microsoft/onnxruntime)` (`pip install onnxruntime-directml`) | Vervangt `onnxruntime` (niet beide tegelijk installeren!) | ~30–50 MB *(mijn schatting)* | **MIT** |
| **Optioneel gezichten (later, schoonste licentie)** | `[https://github.com/opencv/opencv_zoo](https://github.com/opencv/opencv_zoo)` | `face_detection_yunet_2023mar.onnx` (~230 KB) + `face_recognition_sface_2021dec.onnx` (~38 MB) *(gemeten door OpenCV Zoo)* | ~39 MB totaal | **MIT / Apache 2.0** |

---

## 8. Risico's en wat niet zeker is

### Belangrijkste technische risico's

1. **ONNX-versie en exacte PP-OCRv5-dekking in RapidOCR:** Hoewel PaddleOCR v5 (mei 2025) CJK+EN in één model samenbrengt, is het niet zonder live controle zeker welke exacte bestandsnamen RapidOCR op dit moment standaard automatisch downloadt voor Arabisch en Latijns v5. *Mitigatie:* Controleer de RapidOCR-documentatie (`RapidAI/RapidOCR`) bij stap 2; als v5 voor Arabisch/Latijns nog niet als ONNX klaarstaat, werken de bewezen `PP-OCRv4`/`v3`-ONNX-herkenners (`latin`, `arabic`) direct als robuuste vervanger.
2. **RAM-beperking bij onbekend werkgeheugen:** Als de laptop slechts 8 GB RAM heeft, kan een geladen FP32-tekstencoder van SigLIP 2 (~1,1–1,4 GB) samen met WebView2 en een browser krap worden. *Mitigatie:* Gebruik de INT8-tekstencoder (~300 MB) en ontlaad het tekstmodel automatisch na inactiviteit.
3. **Kwaliteit van INT8-kwantificatie bij `siglip2`:** Sommige community-INT8-exports kwantificeren ook gevoelige lagen (zoals LayerNorm of de eindprojectie), wat de cosinusscores kan aantasten. *Mitigatie:* Test in stap 3 op 200 foto's of de top-5 tussen FP32 en INT8 grotendeels overeenkomt; zo niet, gebruik FP32 voor de kleine `vision_model` (~345 MB) en INT8 alleen voor de grote `text_model`.
4. **WhatsApp- en Snapchat-compressie:** Veel foto's uit WhatsApp/Snapchat zijn sterk gecomprimeerd en missen GPS-metadata. Daardoor is kleine tekst op bonnen soms onleesbaar (ook voor een mens) en moet de OCR-taalroutering vaker terugvallen op confidence-vergelijking in plaats van land-metadata.
5. **Negaties en tellingen blijven benaderingen:** Zowel `"2 honden"` als `"zonsondergang zonder mensen"` werken via heuristieken op embedding-scores. Ze zijn nuttig in de praktijk, maar nooit 100% exact zoals een SQL-query op datum.
6. **DirectML vs. CPU-pakketconflict:** `onnxruntime` en `onnxruntime-directml` mogen in Python nooit in dezelfde omgeving naast elkaar geïnstalleerd zijn (ze overschrijven elkaars DLL's). Houd ze strikt gescheiden.

### Wat in dit verslag niet zeker is (en vooraf geverifieerd moet worden)

* **Live controle van de nieuwste 2026-releases:** In dit antwoord zijn geen live webverzoeken uitgevoerd; modelvergelijkingen, architectuurdetails en licenties zijn gebaseerd op de officiële papers en repositories tot en met begin 2026. Controleer vóór het downloaden:
1. De exacte bestandsnamen en groottes op `huggingface.co/onnx-community/siglip2-base-patch16-256-ONNX` (met name of `vision_model_int8.onnx` / `vision_model_quantized.onnx` aanwezig is).
2. Of er inmiddels (in de loop van 2026) een nieuwere meertalige opvolger van SigLIP 2 of een geüpdatete `RapidOCR`-versie met volledige PP-OCRv5-ondersteuning voor Arabisch is verschenen.


* **Werkelijke CPU-snelheid en thermisch gedrag op deze specifieke laptop:** De i7-13700H kan per laptopmodel sterk verschillen in koeling en vermogenslimiet (35W vs. 65W+). Alle milliseconden en totaalminuten in sectie 4 zijn daarom **mijn schatting**; meet in stap 2 en 3 eerst op 100 echte bestanden uit de eigen bibliotheek om de exacte snelheid en temperatuur vast te stellen.
* **Exact aandeel tekstfoto's en gemiddelde videoduur:** De schatting van 35% tekstfoto's en gemiddeld 4 frames per video hangt sterk af van de verhouding korte Snapchat-clips versus langere video's en het aantal gefotografeerde borden/bonnen. Een eenmalig tel-script op de bestaande SQLite-metadata geeft vooraf het exacte aantal videoframes.