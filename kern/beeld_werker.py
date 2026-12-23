"""Losse werker voor zoeken ronde 2 en 3 (23 dec): kijkt wat er op foto's staat en leest de tekst erop.
Draait NIET in de app maar in een eigen Python (<werkmap>/beeld/venv), zodat de app licht blijft: is hij klaar of loopt hij vast,
dan is het geheugen meteen terug. Foto's worden alleen gelezen. Hoort bij kern/beeld.py; gebruikt zelf niets uit kern.

  --installeer MAP   modellen downloaden en het tekstmodel splitsen (via zoeken-beeld-installeren.bat)
  --woorden MAP      per regel {"q": "..."} op stdin een regel met het zoekwoord als getallen (base64) terug
  --inlezen MAP      eerste regel op stdin = de opdracht, daarna "pauze"/"verder"; sluit stdin = stoppen"""
import base64, hashlib, io, json, os, re, sqlite3, subprocess, sys, threading, time, urllib.error, urllib.request

BRON = "https://huggingface.co/onnx-community/siglip2-base-patch16-256-ONNX/resolve/main/"
BEELD, TEKST, WOORDEN, TOK = "vision_model.onnx", "tekst_rest.onnx", "woorden.npy", "tokenizer.json"
DRAADJES = int(os.environ.get("LTC_BEELD_DRAADJES", "4"))
GEEN_VENSTER = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def meld(**k):
    print(json.dumps(k, ensure_ascii=True), flush=True)


# ---------- installeren ----------
def haal(naam, map_):
    """Eén bestand downloaden (gaat verder na afbreken) en controleren met de sha256 die de site zelf opgeeft."""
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
            raise SystemExit(f"{naam} is niet goed binnengekomen. Start het installeren opnieuw.")
    os.replace(deel, doel)
    return doel


def splits(bron, mm):
    """De woordenlijst (256.000 x 768) uit het tekstmodel halen: die blijft op schijf, alleen de getypte woorden gaan het geheugen in."""
    import numpy as np, onnx
    m = onnx.load(bron)
    g = m.graph
    lijst = max(g.initializer, key=lambda t: int(np.prod(t.dims)))
    n = next(x for x in g.node if x.op_type == "Gather" and lijst.name in x.input)
    np.save(os.path.join(mm, "w.part.npy"), onnx.numpy_helper.to_array(lijst))
    uit, soort, breed = n.output[0], lijst.data_type, lijst.dims[1]
    g.node.remove(n); g.initializer.remove(lijst)
    g.input.append(onnx.helper.make_tensor_value_info("embeds", soort, ["b", "l", breed]))
    for x in g.node:
        for k, v in enumerate(x.input):
            if v == uit:
                x.input[k] = "embeds"
    for v in [v for v in g.value_info if v.name == uit]:
        g.value_info.remove(v)
    onnx.save(m, os.path.join(mm, "t.part.onnx"))
    os.replace(os.path.join(mm, "w.part.npy"), os.path.join(mm, WOORDEN))
    os.replace(os.path.join(mm, "t.part.onnx"), os.path.join(mm, TEKST))


def installeer(map_):
    mm = os.path.join(map_, "modellen")
    os.makedirs(mm, exist_ok=True)
    print("Modellen ophalen (ongeveer 1 GB, eenmalig)")
    haal("tokenizer.json", mm); haal("onnx/vision_model.onnx", mm)
    if not all(os.path.exists(os.path.join(mm, x)) for x in (TEKST, WOORDEN)):
        print("Tekstmodel klaarmaken")
        splits(haal("onnx/text_model_fp16.onnx", mm), mm)
    print("Klaar. Open LTC Foto's opnieuw; het inlezen begint vanzelf.")


# ---------- model ----------
def sessie(pad):
    import onnxruntime as ort
    o = ort.SessionOptions()
    o.intra_op_num_threads, o.inter_op_num_threads, o.log_severity_level = DRAADJES, 1, 3
    # die ene versnelling geeft een fout bij fp16-modellen in onnxruntime
    return ort.InferenceSession(pad, o, providers=["CPUExecutionProvider"], disabled_optimizers=["SimplifiedLayerNormFusion"])


def lang1(v):
    import numpy as np
    v = np.asarray(v, "f4")
    return v / (np.linalg.norm(v) + 1e-9)


def beeldgetallen(s, im):
    """SigLIP 2: 256x256 zonder bijsnijden, waarden -1..1."""
    import numpy as np
    x = np.asarray(im.resize((256, 256), 2), "f4") / 127.5 - 1
    return lang1(s.run(["pooler_output"], {s.get_inputs()[0].name: x.transpose(2, 0, 1)[None]})[0][0])


def woorden(map_):
    import numpy as np
    from tokenizers import Tokenizer
    mm = os.path.join(map_, "modellen")
    t = Tokenizer.from_file(os.path.join(mm, TOK))
    t.enable_truncation(64); t.enable_padding(length=64, pad_id=0, pad_token="<pad>")
    s, w = sessie(os.path.join(mm, TEKST)), np.load(os.path.join(mm, WOORDEN), mmap_mode="r")
    meld(klaar=True)
    for regel in sys.stdin:
        q = json.loads(regel)["q"]
        ids = np.array([t.encode(q.lower()).ids], "i8")
        v = lang1(s.run(["pooler_output"], {"input_ids": ids, "embeds": np.asarray(w[ids[0]])[None]})[0][0])
        meld(q=q, v=base64.b64encode(v.tobytes()).decode())


# ---------- inlezen ----------
def zacht():
    if os.name == "nt":                                          # laagste prioriteit: alles wat jij doet gaat voor
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1), 0x00000040)      # -1 = dit proces zelf
    else:
        os.nice(10)


def op_accu():
    if os.name != "nt":
        return False
    import ctypes
    b = (ctypes.c_ubyte * 12)()
    return bool(ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(b))) and b[0] == 0


def open_foto(pad, maat):
    from PIL import Image, ImageOps
    with Image.open(pad) as im:
        im.draft("RGB", (maat, maat))
        im = ImageOps.exif_transpose(im).convert("RGB")
    im.thumbnail((maat, maat))
    return im


def momenten(duur):
    """Welke seconden van een video: kort = midden, langer = drie, heel lang = om de ~10 s, hooguit 8."""
    if not duur or duur <= 5:
        return [round((duur or 0) / 2, 1)]
    if duur <= 20:
        return [round(duur * x, 1) for x in (.2, .5, .8)]
    n = min(8, max(3, int(duur // 10)))
    return [round(duur * (i + .5) / n, 1) for i in range(n)]


def videobeelden(ffmpeg, pad):
    from PIL import Image
    r = subprocess.run([ffmpeg, "-hide_banner", "-i", pad], capture_output=True, timeout=30, creationflags=GEEN_VENSTER, stdin=subprocess.DEVNULL)
    m = re.search(rb"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    duur = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 0
    for sec in momenten(duur):
        r = subprocess.run([ffmpeg, "-v", "error", "-threads", "2", "-ss", str(sec), "-i", pad, "-an", "-sn", "-frames:v", "1",
                            "-vf", "scale=512:512:force_original_aspect_ratio=decrease", "-f", "image2pipe", "-vcodec", "mjpeg", "-q:v", "4", "-"],
                           capture_output=True, timeout=60, creationflags=GEEN_VENSTER, stdin=subprocess.DEVNULL)
        if r.stdout:
            im = Image.open(io.BytesIO(r.stdout)).convert("RGB")
            laag, hoog = im.convert("L").getextrema()
            if hoog - laag > 12 or hoog > 40:                    # zwart beeld overslaan
                yield sec, im


def maak_db(pad):
    c = sqlite3.connect(pad, timeout=30)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("CREATE TABLE IF NOT EXISTS beeld(s TEXT, sec REAL, v BLOB)")
    c.execute("CREATE TABLE IF NOT EXISTS tekst(s TEXT PRIMARY KEY, t TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS af(s TEXT, fase TEXT, fout TEXT, PRIMARY KEY(s, fase))")
    return c


def inlezen(map_):
    import numpy as np
    werk = json.loads(sys.stdin.readline())
    mag = threading.Event(); mag.set()

    def luister():
        for regel in sys.stdin:
            mag.clear() if regel.strip() == "pauze" else mag.set()
        os._exit(0)                                              # de app is dicht; elk bestand is al apart bewaard
    threading.Thread(target=luister, daemon=True).start()
    zacht()
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
    except ImportError:
        pass
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = 400_000_000
    c = maak_db(werk["db"])
    gezien_accu = [0.0, False]

    def wacht():
        while True:
            if time.time() - gezien_accu[0] > 10:
                accu = op_accu()
                if accu != gezien_accu[1]:
                    meld(accu=accu)
                gezien_accu[:] = [time.time(), accu]
            if mag.is_set() and not gezien_accu[1]:
                return
            mag.wait(1); time.sleep(.5)

    def fase(naam, lijst, doe):
        t = 0.0
        for i, (s, pad, video) in enumerate(lijst):
            wacht()
            fout = None
            try:
                rijen = doe(pad, video)
            except Exception as e:                               # kapot of verdwenen bestand: overslaan, niet blijven proberen
                rijen, fout = [], f"{type(e).__name__}: {e}"[:200]
                if not os.path.exists(pad):
                    continue
            with c:
                if naam == "beeld":
                    c.execute("DELETE FROM beeld WHERE s=?", (s,))
                    c.executemany("INSERT INTO beeld VALUES(?,?,?)", [(s, sec, v) for sec, v in rijen])
                elif rijen:
                    c.execute("INSERT OR REPLACE INTO tekst VALUES(?,?)", (s, rijen))
                c.execute("INSERT OR REPLACE INTO af VALUES(?,?,?)", (s, naam, fout))
            if time.time() - t > 1 or i == len(lijst) - 1:
                t = time.time()
                meld(fase=naam, klaar=i + 1, totaal=len(lijst))

    if werk["beeld"]:
        s = sessie(os.path.join(map_, "modellen", BEELD))

        def kijk(pad, video):
            beelden = videobeelden(werk["ffmpeg"], pad) if video else [(None, open_foto(pad, 512))]
            return [(sec, beeldgetallen(s, im).astype("f2").tobytes()) for sec, im in beelden]
        fase("beeld", werk["beeld"], kijk)
        del s, kijk
    if werk["tekst"]:
        from rapidocr import RapidOCR
        o = RapidOCR(params={"EngineConfig.onnxruntime.intra_op_num_threads": DRAADJES, "Global.log_level": "error"})

        def lees(pad, video):
            r = o(np.asarray(open_foto(pad, 1600))[:, :, ::-1])
            return "\n".join(x for x, z in zip(r.txts or [], r.scores or []) if float(z) >= .6 and x.strip())
        fase("tekst", werk["tekst"], lees)
    meld(af=True)
    os._exit(0)


if __name__ == "__main__":
    {"--installeer": installeer, "--woorden": woorden, "--inlezen": inlezen}[sys.argv[1]](sys.argv[2])
