"""Proef voor zoeken ronde 2 en 3 (23 dec): hoe goed en hoe snel is zoeken op beeld en op tekst op deze laptop?
Leest alleen; foto's worden nooit geschreven. Alles komt in <werkmap>/proef-beeld (mag daarna weg).
Start via proef-beeld.bat. Opties: --config, --map, --fotos (beeld), --tekst (foto's voor tekst), --modellen (map met eigen modellen, voor tests)."""
import argparse, base64, hashlib, html, io, json, os, random, sys, time, urllib.request
import numpy as np
from PIL import Image, ImageOps

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BRON = "https://huggingface.co/onnx-community/siglip2-base-patch16-256-ONNX/resolve/main/"
MODELLEN = ("onnx/vision_model.onnx", "onnx/vision_model_int8.onnx", "onnx/text_model_int8.onnx", "tokenizer.json")
FOTO = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp"}
DRAADJES = 4
Image.MAX_IMAGE_PIXELS = 400_000_000
VRAGEN = ["strand", "zonsondergang", "eten op tafel", "menukaart", "boardingpass", "kassabon", "rode auto", "kat", "hond", "fiets", "bergen",
          "tempel", "moskee", "treinstation", "vliegtuig", "groepsfoto", "selfie", "bruiloft", "sneeuw", "waterval", "stad bij nacht",
          "voetbal", "baby", "bouwplaats", "brug", "bloemen", "2 honden", "markt"]
ONZIN = ["paarse olifant op een surfboard", "groene onderzeeër in een woonkamer", "ijsbeer achter een piano", "marsmannetje in een supermarkt",
         "dinosaurus op een fiets", "2580", "qwertz blorf"]
GEWOON = ["een foto", "een afbeelding", "een mens", "een gebouw", "de lucht", "een straat", "iets", "binnen", "buiten", "een voorwerp", "een kamer", "natuur"]
TEKSTVRAGEN = ["een bord met tekst", "een menukaart", "een kassabon", "een ticket", "een screenshot", "een document"]


def haal(naam, map_):
    """Eén bestand downloaden (hervat na afbreken) en controleren met de sha256 die de site zelf opgeeft."""
    doel = os.path.join(map_, os.path.basename(naam))
    if os.path.exists(doel):
        return doel
    class Stop(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a):
            return None
    try:
        kop = urllib.request.build_opener(Stop).open(urllib.request.Request(BRON + naam, method="HEAD"), timeout=30).headers
    except urllib.error.HTTPError as e:                          # 302 naar de opslag: de controlesom staat in deze kop
        if e.code not in (301, 302, 303, 307, 308):
            raise
        kop = e.headers
    som = (kop.get("X-Linked-Etag") or "").strip('"')
    deel = doel + ".part"
    al = os.path.getsize(deel) if os.path.exists(deel) else 0
    r = urllib.request.urlopen(urllib.request.Request(BRON + naam, headers={"Range": f"bytes={al}-"} if al else {}), timeout=60)
    if al and r.status != 206:
        al = 0
    totaal = al + int(r.headers.get("Content-Length") or 0)
    with open(deel, "ab" if al else "wb") as f:
        while b := r.read(1 << 20):
            f.write(b); al += len(b)
            print(f"\r  {os.path.basename(naam)}: {al / 1e6:.0f} van {totaal / 1e6:.0f} MB", end="", flush=True)
    print()
    if len(som) == 64:
        h = hashlib.sha256()
        with open(deel, "rb") as f:
            while b := f.read(1 << 20):
                h.update(b)
        if h.hexdigest() != som:
            os.replace(deel, deel + ".fout")
            raise SystemExit(f"{naam} is niet goed binnengekomen. Start de proef opnieuw.")
    os.replace(deel, doel)
    return doel


def zacht():
    if os.name == "nt":                                          # lage prioriteit: de laptop blijft bruikbaar
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x00004000)


def open_foto(pad, maat):
    with Image.open(pad) as im:
        im.draft("RGB", (maat, maat))
        im = ImageOps.exif_transpose(im).convert("RGB")
    im.thumbnail((maat, maat))
    return im


def sessie(pad):
    import onnxruntime as ort
    o = ort.SessionOptions()
    o.intra_op_num_threads, o.inter_op_num_threads, o.log_severity_level = DRAADJES, 1, 3
    return ort.InferenceSession(pad, o, providers=["CPUExecutionProvider"])


def vector(s, voer):
    uit = [o.name for o in s.get_outputs()]
    naam = next((n for n in ("pooler_output", "image_embeds", "text_embeds") if n in uit), uit[-1])
    v = s.run([naam], voer)[0].astype("f4")
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def beeld(s, im):
    """SigLIP 2: 256x256 zonder bijsnijden, waarden -1..1."""
    x = np.asarray(im.resize((256, 256), Image.BILINEAR), "f4") / 127.5 - 1
    return vector(s, {s.get_inputs()[0].name: x.transpose(2, 0, 1)[None]})[0]


def tekst(s, tok, woorden):
    ids = np.array([tok.encode(w.lower()).ids for w in woorden], "i8")
    voer = {i.name: ids if i.name == "input_ids" else np.ones_like(ids) for i in s.get_inputs()}
    return vector(s, voer)


def laad_tok(pad):
    from tokenizers import Tokenizer
    t = Tokenizer.from_file(pad)
    t.enable_truncation(64); t.enable_padding(length=64, pad_id=0, pad_token="<pad>")
    return t


def zoekvec(s, tok, q):
    """Woord en 'een foto van woord' samen: stabieler bij korte zoekwoorden."""
    v = tekst(s, tok, [q, f"een foto van {q}"]).sum(0)
    return v / np.linalg.norm(v)


def ram():
    if os.name != "nt":
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    import ctypes
    class M(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("pf", ctypes.c_ulong)] + [(f"a{i}", ctypes.c_size_t) for i in range(8)]
    m = M(); m.cb = ctypes.sizeof(m)
    f = ctypes.windll.kernel32.K32GetProcessMemoryInfo
    f.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
    ctypes.windll.kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    f(ctypes.windll.kernel32.GetCurrentProcess(), ctypes.byref(m), m.cb)
    return m.a0 / 1048576                                        # PeakWorkingSetSize in MB


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(HIER, "config.json"))
    ap.add_argument("--map"); ap.add_argument("--modellen")
    ap.add_argument("--fotos", type=int, default=1000); ap.add_argument("--tekst", type=int, default=200)
    ap.add_argument("--haal", help="alleen dit modelbestand downloaden, bijvoorbeeld onnx/text_model_fp16.onnx")
    a = ap.parse_args()
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
    except ImportError:
        pass
    cfg = json.load(open(a.config, encoding="utf-8"))
    doel = a.map or os.path.join(HIER, "data", "proef-beeld")
    mm = a.modellen or os.path.join(doel, "modellen")
    os.makedirs(doel, exist_ok=True); os.makedirs(mm, exist_ok=True)
    if a.haal:
        haal(a.haal, mm)
        print("Klaar. Zeg dit tegen Claude.")
        return
    zacht()
    print("1/4 Modellen (ongeveer 785 MB, eenmalig)")
    pad = {n: haal(n, mm) if not a.modellen else os.path.join(mm, os.path.basename(n)) for n in MODELLEN}
    uit = {"tijd": {}, "ram_mb": {}}

    alle = [os.path.join(d, f) for d, dd, ff in os.walk(cfg["bibliotheek"]) for f in ff if os.path.splitext(f)[1].lower() in FOTO]
    random.Random(23).shuffle(alle)
    keuze = alle[:a.fotos]
    print(f"2/4 Beeld: {len(keuze)} willekeurige foto's van {len(alle)}")
    s8, s32 = sessie(pad[MODELLEN[1]]), sessie(pad[MODELLEN[0]])
    paden, klein, v8, v32, t_open, t8, t32, fout = [], [], [], [], [], [], [], 0
    for i, p in enumerate(keuze):
        try:
            t = time.perf_counter(); im = open_foto(p, 512); t_open.append(time.perf_counter() - t)
        except Exception:
            fout += 1; continue
        t = time.perf_counter(); v8.append(beeld(s8, im)); t8.append(time.perf_counter() - t)
        if len(v32) < 200:                                       # gewone versie: genoeg om te vergelijken
            t = time.perf_counter(); v32.append(beeld(s32, im)); t32.append(time.perf_counter() - t)
        im.thumbnail((220, 220)); b = io.BytesIO(); im.save(b, "JPEG", quality=70)
        paden.append(p); klein.append(base64.b64encode(b.getvalue()).decode())
        if i % 20 == 0:
            print(f"\r  {i + 1} van {len(keuze)}", end="", flush=True)
    print()
    v8, v32 = np.array(v8), np.array(v32)
    uit["ram_mb"]["beeld (beide versies geladen)"] = round(ram())
    del s8, s32
    s = sessie(pad[MODELLEN[2]]); tok = laad_tok(pad[MODELLEN[3]])
    t = time.perf_counter(); zoekvec(s, tok, "strand"); uit["tijd"]["zoekwoord_ms"] = round((time.perf_counter() - t) * 1000)

    print("3/4 Zoekwoorden proberen")
    achter = tekst(s, tok, GEWOON)
    basis = v8 @ achter.T
    mid, spreid = basis.mean(1), basis.std(1) + 1e-6
    res = {}
    for q in VRAGEN + ONZIN:
        z = v8 @ zoekvec(s, tok, q)
        boven = (z - mid) / spreid                               # hoeveel beter past dit woord dan gewone woorden bij déze foto
        volg = np.argsort(-z)[:12]
        res[q] = {"onzin": q in ONZIN, "top": [int(i) for i in volg], "ruw": [round(float(z[i]), 4) for i in volg],
                  "boven": [round(float(boven[i]), 2) for i in volg], "z": round(float((z.max() - z.mean()) / z.std()), 2)}
        n = len(v32)
        o8, o32 = (np.argsort(-(m[:n] @ zoekvec(s, tok, q)))[:10] for m in (v8, v32))
        res[q]["zelfde_top10_int8"] = len(set(o8.tolist()) & set(o32.tolist()))
    uit["ram_mb"]["met tekstmodel"] = round(ram())

    kand = np.argsort(-(v8 @ tekst(s, tok, TEKSTVRAGEN).T).max(1))   # helft waar het model tekst verwacht, helft willekeurig
    helft = a.tekst // 2
    gekozen = [int(i) for i in kand[:helft]] + [i for i in range(len(paden)) if i not in set(kand[:helft].tolist())][:helft]
    print(f"4/4 Tekst lezen in {len(gekozen)} foto's")
    from rapidocr import RapidOCR
    o = RapidOCR(params={"EngineConfig.onnxruntime.intra_op_num_threads": DRAADJES, "Global.log_level": "error"})
    lees, t_ocr = [], []
    for j, i in enumerate(gekozen):
        try:
            im = open_foto(paden[i], 1600)
            t = time.perf_counter(); r = o(np.asarray(im)[:, :, ::-1]); t_ocr.append(time.perf_counter() - t)
            regels = [[x, round(float(c), 2)] for x, c in zip(r.txts or [], r.scores or [])]
        except Exception as e:
            regels = [[f"fout: {type(e).__name__}", 0]]
        lees.append({"i": i, "verwacht": j < helft, "regels": regels})
        print(f"\r  {j + 1} van {len(gekozen)}", end="", flush=True)
    print()

    def ms(x):
        return round(float(np.median(x)) * 1000) if len(x) else None
    uit["tijd"].update(openen_ms=ms(t_open), beeld_int8_ms=ms(t8), beeld_gewoon_ms=ms(t32), tekst_lezen_ms=ms(t_ocr))
    uit["ram_mb"]["alles"] = round(ram())
    uit.update(fotos=len(paden), fout=fout, vragen=res, met_tekst={"verwacht": sum(1 for x in lees[:helft] if x["regels"]),
               "willekeurig": sum(1 for x in lees[helft:] if x["regels"]), "per_groep": helft})
    json.dump(uit, open(os.path.join(doel, "uitslag.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    bladzij = os.path.join(doel, "uitslag.html")
    open(bladzij, "w", encoding="utf-8").write(maak_html(uit, res, paden, klein, lees))
    print("Klaar. De uitslag opent in je browser.")
    if os.name == "nt":
        os.startfile(bladzij)


def maak_html(uit, res, paden, klein, lees):
    e, d = html.escape, []
    for q, r in res.items():
        fotos = "".join(f'<button data-q="{e(q)}" title="{e(os.path.basename(paden[i]))} · {ruw} · {b}"><img loading="lazy" src="data:image/jpeg;base64,{klein[i]}"></button>'
                        for i, ruw, b in zip(r["top"], r["ruw"], r["boven"]))
        d.append(f'<section><h2>{e(q)}{" <small>(onzin: hier hoort niets te passen)</small>" if r["onzin"] else ""}</h2><div>{fotos}</div></section>')
    t = "".join(f'<section class="t"><img loading="lazy" src="data:image/jpeg;base64,{klein[x["i"]]}"><p>{e(" · ".join(r[0] for r in x["regels"]))}</p></section>'
                for x in lees if x["regels"])
    return f"""<!doctype html><html lang="nl"><meta charset="utf-8"><title>Proef zoeken op beeld</title><style>
body{{background:#161513;color:#ece7df;font:15px "Segoe UI",sans-serif;max-width:1180px;margin:0 auto;padding:24px}} h1,h2{{font-weight:500}} h2{{font-size:18px;margin:26px 0 8px}}
small,p{{color:#a8a196}} section div{{display:grid;grid-template-columns:repeat(12,1fr);gap:6px}} button{{padding:0;border:3px solid transparent;border-radius:8px;background:none;cursor:pointer}}
button img{{width:100%;aspect-ratio:1;object-fit:cover;border-radius:5px;display:block}} button.fout{{border-color:#cf6a52}} button.fout img{{opacity:.45}}
.t{{display:flex;gap:14px;align-items:center;margin:8px 0}} .t img{{width:110px;border-radius:5px}} textarea{{width:100%;height:120px;background:#211f1c;color:inherit;border:1px solid #34312d;border-radius:8px;padding:10px}}</style>
<h1>Proef: zoeken op beeld en tekst</h1><p>Klik per zoekwoord de foto's aan die <b>niet</b> kloppen. Kopieer daarna het vak hieronder naar Claude. Dit blad staat alleen op je laptop.</p>
<textarea id="k" readonly></textarea>{"".join(d)}<h1>Gelezen tekst</h1><p>{sum(1 for x in lees if x["regels"])} van {len(lees)} foto's hadden tekst.</p>{t}
<script>const k=document.getElementById("k"),toon=()=>{{const u={{}};document.querySelectorAll("button").forEach(b=>{{const q=b.dataset.q;u[q]=u[q]||[0,0];u[q][1]++;if(!b.classList.contains("fout"))u[q][0]++}});
k.value=Object.entries(u).map(([q,[g,n]])=>q+": "+g+" van "+n+" goed").join("\\n")}};document.querySelectorAll("button").forEach(b=>b.onclick=()=>{{b.classList.toggle("fout");toon()}});toon()</script></html>"""


if __name__ == "__main__":
    main()
