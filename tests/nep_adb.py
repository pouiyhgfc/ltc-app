"""Nagebootste adb voor tests. Staat in $NEP_ADB_DIR/state.json, telefoonopslag in $NEP_ADB_DIR/telefoon.
Ondersteunt: devices -l, [-s SERIAL] shell CMD, shell sh (script via stdin), pull [-a] [-Z] SRC... DST, push [-Z] SRC... DST.
state.json: staat = device|unauthorized|none|offline|twee, breek_na = n (n-de pull breekt af),
breek_eenmalig = true (de volgende pull breekt één keer af, daarna weer normaal: kabel wiebelt)."""
import io, json, os, shutil, sys

# Echte adb schrijft UTF-8; Windows zet Python standaard op de console-codering (cp1252) en
# crasht dan op Arabische/Chinese bestandsnamen.
class AlsAdbExe(io.BufferedIOBase):
    """28 dec: adb.exe op Windows maakt van elke \\n een \\r\\n. De echte test liep daarop stuk, dus doet deze dat overal ook."""
    def __init__(self, echt):
        self.echt = echt

    def writable(self):
        return True

    def write(self, b):
        self.echt.write(bytes(b).replace(b"\n", b"\r\n"))
        return len(b)

    def flush(self):
        self.echt.flush()


sys.stdout = io.TextIOWrapper(AlsAdbExe(sys.stdout.buffer), encoding="utf-8", errors="replace", newline="\n", write_through=True)
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

D = os.environ["NEP_ADB_DIR"]
ST = os.path.join(D, "state.json")
TEL = os.path.join(D, "telefoon")
ROOT = "/storage/emulated/0"
st = json.load(open(ST))


def lokaal(p):
    for r in (ROOT, "/sdcard"):
        if p.startswith(r):
            return TEL + p[len(r):]
    return p


def fout(msg, code=1):
    sys.stderr.write(msg + "\n"); sys.exit(code)


a = sys.argv[1:]
if a[:1] == ["-s"]:
    if st["staat"] == "none":
        fout(f"adb: device '{a[1]}' not found")
    a = a[2:]
elif a and a[0] != "devices" and st["staat"] == "twee":
    fout("adb: more than one device/emulator")

if a[:1] == ["devices"]:
    print("List of devices attached")
    s = st["staat"]
    if s == "device" or s == "twee":
        print(f"{st['serial']}       device usb:1-1 product:x model:{st['model']} device:y transport_id:1")
    if s == "twee":
        print("XYZ999       device usb:1-2 product:p model:Pixel_8 device:z transport_id:2")
    if s == "unauthorized":
        print(f"{st['serial']}       unauthorized usb:1-1 transport_id:1")
    if s == "offline":
        print(f"{st['serial']}       offline")
    print()
    sys.exit(0)

if st["staat"] == "unauthorized":
    fout("adb: device unauthorized.\nThis adb server's $ADB_VENDOR_KEYS is not set")
if st["staat"] == "offline":
    fout("adb: device offline")
if st["staat"] == "none":
    fout("adb: no devices/emulators found")

if a[:1] == ["shell"]:
    # In Python nagebootst (werkt ook op Windows): alleen de commando's die kern/telefoon.py gebruikt.
    import re, shlex
    cmd = " ".join(a[1:])
    if cmd.startswith("content call --uri content://media "):
        st["scans"] = st.get("scans", 0) + 1
        json.dump(st, open(ST, "w"))
        sys.exit(0)
    if cmd == "pm list packages nl.ltc.galerij":
        print("package:nl.ltc.galerij") if st.get("ltc_galerij") else None
        sys.exit(0)
    if cmd.startswith("monkey ") or "nl.ltc.galerij.laptop" in cmd:      # LTC Galerij: krijgt een lijst en meldt wat hij ziet
        BIN = os.path.join(D, "lijst")
        if st.get("ltc_galerij") == "oud":
            fout("Error while accessing provider:nl.ltc.galerij.laptop\njava.lang.IllegalStateException: Could not find provider")
        if "content write" in cmd:
            open(BIN + ".nieuw", "wb").write(sys.stdin.buffer.read())
        elif "content call" in cmd:
            t = open(BIN + ".nieuw", encoding="utf-8").read().split("\n")
            goed = t[0].startswith("LTC1\t") and t[-2:] == ["EINDE", ""] and int(t[0].split("\t")[2]) == len(t) - 3
            if goed:
                os.replace(BIN + ".nieuw", BIN)
            print(f"Result: Bundle[{{uitkomst={'goed' if goed else 'lijst klopt niet'}}}]")
        elif "content read" in cmd:
            s_ = {"toegang": "VOLLEDIG", "items": 5, "bezig": False}
            if os.path.exists(BIN):
                t = open(BIN, encoding="utf-8").read().split("\n")
                rijen = [r.split("\t") for r in t[1:-2]]
                mist = sum(not os.path.isfile(os.path.join(TEL, *(t[0].split("\t")[3] + "/" + r[0]).split("/"))) for r in rijen)
                pl = sum(bool(r[3]) for r in rijen)
                s_.update(lijst=t[0].split("\t")[1], verwacht=len(rijen), ontbreekt=mist, plek_verwacht=pl, plek_gevonden=pl - st.get("plek_mist", 0))
            print(json.dumps(s_))
        sys.exit(0)
    m = re.match(r"rm -rf -- (.+)$", cmd)
    if m:
        shutil.rmtree(lokaal(shlex.split(m.group(1))[0]), ignore_errors=True); sys.exit(0)
    if cmd == "sh":                         # kern/telefoon.py SCRIPT; de echte tekst draait in test_kabel.py door een echte sh
        st["scripts"] = st.get("scripts", 0) + 1
        json.dump(st, open(ST, "w"))
        max_ = st.get("breek_script_na")
        gr = lambda q: str(os.path.getsize(q)) if os.path.isfile(q) else ""
        n = 0
        for r in sys.stdin.buffer.read().decode("utf-8").split("} </dev/null\n")[-1].split("\n"):
            x = shlex.split(r)
            if not x:
                continue
            if x[0] in "vwk":
                if max_ is not None and n >= max_:            # kabel eruit midden in het script
                    st["breek_script_na"] = None; json.dump(st, open(ST, "w"))
                    fout("adb: error: closed")
                n += 1
            if x[0] == "mkdir":
                for q in x[2:]:
                    if q != "</dev/null":
                        os.makedirs(lokaal(q), exist_ok=True)
            elif x[:2] == ["rm", "-rf"]:
                shutil.rmtree(lokaal(x[3]), ignore_errors=True)
            elif x[:2] == ["rm", "-f"]:
                for q in x[3:]:
                    if q[:1] == "/" and os.path.isfile(lokaal(q)):
                        os.remove(lokaal(q))
            elif x[0] == ":":
                open(lokaal(x[2]), "w").close()
            elif x[0] == "stat":
                for q in x[3:]:
                    if q[:1] == "/" and gr(lokaal(q)):
                        sys.stdout.buffer.write(f"g{gr(lokaal(q))}|{q}\n".encode("utf-8"))
            elif x[0] == "echo":
                sys.stdout.buffer.write(b"ltc klaar\n")
            elif x[0] == "k":
                import hashlib
                b = open(lokaal(x[2]), "rb").read()
                sys.stdout.buffer.write(f"ltc {x[1]} {hashlib.md5(b[:8192]).hexdigest()}  - {hashlib.md5(b[-8192:]).hexdigest()}  -\n".encode())
            elif x[0] == "w":
                sys.stdout.buffer.write(f"ltc {x[1]} {'mis' if os.path.exists(lokaal(x[2])) else 'ok'}\n".encode())
            elif x[0] == "v":
                a_, b_ = lokaal(x[2]), lokaal(x[3])
                u = "bestaat" if os.path.exists(b_) and os.path.exists(a_) else "ok"
                if u == "ok" and os.path.exists(a_):
                    os.replace(a_, b_)
                sys.stdout.buffer.write(f"ltc {x[1]} {u}\n".encode())
            else:
                fout("nep-adb: scriptregel niet nagebootst: " + r)
        sys.exit(0)
    if cmd == "getprop ro.product.marketname":
        print(st.get("marketname", ""))
        sys.exit(0)
    m = re.match(r"find (.+?) -type f -exec stat -c '%s\|%Y\|%n' \{\} \+", cmd)
    if m:
        root = shlex.split(m.group(1))[0]
        for d, _, fs in os.walk(lokaal(root)):
            for f in sorted(fs):
                q = os.path.join(d, f)
                st_ = os.stat(q)
                rel = os.path.relpath(q, TEL).replace(os.sep, "/")
                sys.stdout.buffer.write(f"{st_.st_size}|{int(st_.st_mtime)}|{ROOT}/{rel}\n".encode("utf-8"))
        sys.exit(0)
    m = re.match(r"content query --uri content://media/external/(images|video)/media --projection _data:_size:date_modified "
                 r"--where \"_data LIKE '%(.+?)%'\"$", cmd)
    if m:                                   # Android-medialijst: wat een galerij toont (geen .nomedia-mappen, geen verborgen)
        soort, filt = m.group(1), m.group(2)
        ext = {"images": (".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp"), "video": (".mp4", ".mov", ".3gp")}[soort]
        rij = 0
        for d_, dirs, fs in os.walk(TEL):
            rel_d = os.path.relpath(d_, TEL).replace(os.sep, "/")
            verborgen = any(x.startswith(".") for x in rel_d.split("/") if x != ".")
            pad_d = d_
            nomedia = False
            while pad_d.startswith(TEL):
                if os.path.exists(os.path.join(pad_d, ".nomedia")):
                    nomedia = True; break
                if pad_d == TEL: break
                pad_d = os.path.dirname(pad_d)
            if verborgen or nomedia:
                continue
            for f in sorted(fs):
                q = os.path.join(d_, f)
                full = f"{ROOT}/{os.path.relpath(q, TEL).replace(os.sep, '/')}"
                if f.startswith(".") or not f.lower().endswith(ext) or filt not in full:
                    continue
                st_ = os.stat(q)
                sys.stdout.buffer.write(f"Row: {rij} _data={full}, _size={st_.st_size}, date_modified={int(st_.st_mtime)}\n".encode("utf-8"))
                rij += 1
        if not rij:
            print("No result found.")
        sys.exit(0)
    m = re.match(r"""\[ "\$\(stat -c %s (.+?)\)" = (\d+) \] && mv -n (.+); stat -c %s (.+) 2>/dev/null$""", cmd)
    if m:
        a_, b_ = [lokaal(x) for x in shlex.split(m.group(3))]
        if os.path.exists(a_) and os.path.getsize(a_) == int(m.group(2)) and not os.path.exists(b_):
            os.replace(a_, b_)
        if os.path.exists(b_):
            print(os.path.getsize(b_)); sys.exit(0)
        sys.exit(1)
    m = re.match(r"find (.+?) -type f \\\( -name '\*\.ltcdeel' -o -name '\*\.ltcnieuw' \\\) -delete$", cmd)
    if m:
        for d_, _, fs in os.walk(lokaal(shlex.split(m.group(1))[0])):
            for f in fs:
                if f.endswith((".ltcdeel", ".ltcnieuw")):
                    os.remove(os.path.join(d_, f))
        sys.exit(0)
    m = re.match(r"stat -c %s (.+?)( 2>/dev/null)?$", cmd)
    if m:
        q = lokaal(shlex.split(m.group(1))[0])
        if os.path.exists(q):
            print(os.path.getsize(q)); sys.exit(0)
        sys.exit(1)
    m = re.match(r"mkdir -p (.+)$", cmd)
    if m:
        os.makedirs(lokaal(shlex.split(m.group(1))[0]), exist_ok=True); sys.exit(0)
    m = re.match(r"mv -n (.+)$", cmd)
    if m:
        a_, b_ = [lokaal(x) for x in shlex.split(m.group(1))]
        if not os.path.exists(b_):
            os.replace(a_, b_)
        sys.exit(0)
    m = re.match(r"rm -f -- (.+)$", cmd)
    if m:
        q = lokaal(shlex.split(m.group(1))[0])
        if os.path.isfile(q):
            os.remove(q)
        sys.exit(0)
    if cmd.startswith("df -k"):
        print("Filesystem 1K-blocks Used Available Use% Mounted on")
        print(f"/data 250000000 200000000 {st.get('vrij_kb', 41000000)} 80% /storage/emulated")
        sys.exit(0)
    fout("nep-adb: shell-commando niet nagebootst: " + cmd)

if a[:1] == ["pull"]:
    rest = a[1:]
    behoud = rest[:1] == ["-a"]
    if behoud:
        rest = rest[1:]
    if rest[:1] == ["-Z"]:
        rest = rest[1:]
        st["bundels"] = st.get("bundels", 0) + 1
        for r in rest[:-1]:
            q, d_ = lokaal(r), os.path.join(rest[-1], r.rsplit("/", 1)[-1])
            n = st.get("pulls", 0); st["pulls"] = n + 1
            if st.get("breek_eenmalig") or (st.get("breek_na") is not None and n >= st["breek_na"]):
                st["breek_eenmalig"] = False; json.dump(st, open(ST, "w"))
                open(d_, "wb").write(open(q, "rb").read()[: os.path.getsize(q) // 2])
                fout("adb: error: failed to copy: connection reset (kabel eruit)")
            if os.path.exists(q):
                shutil.copy2(q, d_)
        json.dump(st, open(ST, "w"))
        sys.exit(0)
    src, dst = lokaal(rest[0]), rest[1]
    if not os.path.exists(src):
        fout(f"adb: error: failed to stat remote object '{rest[0]}': No such file or directory")
    n = st.get("pulls", 0)
    st["pulls"] = n + 1
    json.dump(st, open(ST, "w"))
    eenmalig = st.get("breek_eenmalig")
    if eenmalig:
        st["breek_eenmalig"] = False
        json.dump(st, open(ST, "w"))
    if eenmalig or (st.get("breek_na") is not None and n >= st["breek_na"]):
        data = open(src, "rb").read()
        open(dst, "wb").write(data[: len(data) // 2])
        fout("adb: error: failed to copy: connection reset (kabel eruit)")
    (shutil.copy2 if behoud else shutil.copyfile)(src, dst)
    print(f"{rest[0]}: 1 file pulled.")
    sys.exit(0)

if a[:2] == ["push", "-Z"]:
    st["bundels"] = st.get("bundels", 0) + 1
    for src in a[2:-1]:
        d_ = os.path.join(lokaal(a[-1]), os.path.basename(src))
        n = st.get("pushes", 0); st["pushes"] = n + 1
        if st.get("breek_push_na") is not None and n >= st["breek_push_na"]:
            open(d_, "wb").write(open(src, "rb").read()[: os.path.getsize(src) // 2])
            st["staat"] = "none"; json.dump(st, open(ST, "w"))
            fout("adb: error: failed to copy: device offline (kabel eruit)")
        shutil.copy2(src, d_)
    json.dump(st, open(ST, "w"))
    sys.exit(0)

if a[:1] == ["push"]:
    src, dst = a[1], lokaal(a[2])
    if not os.path.isdir(os.path.dirname(dst)):
        fout(f"adb: error: failed to copy '{src}' to '{a[2]}': remote secure_mkdirs failed")
    n = st.get("pushes", 0)
    st["pushes"] = n + 1
    json.dump(st, open(ST, "w"))
    if st.get("breek_push_na") is not None and n >= st["breek_push_na"]:      # kabel eruit midden in een bestand
        data = open(src, "rb").read()
        open(dst, "wb").write(data[: len(data) // 2])
        st["staat"] = "none"; json.dump(st, open(ST, "w"))
        fout("adb: error: failed to copy: device offline (kabel eruit)")
    shutil.copyfile(src, dst)
    print(f"{src}: 1 file pushed.")
    sys.exit(0)

fout("nep-adb: onbekend commando " + " ".join(a))
