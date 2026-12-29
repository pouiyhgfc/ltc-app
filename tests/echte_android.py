"""Doet een grote export na op een echte Android (emulator in de cloud) met de echte kabelcode, en telt wat Android daarna ziet.
Alleen voor de workflow Telefoonproef: python tests/echte_android.py [werkmap]"""
import io, json, os, random, shutil, struct, subprocess, sys, threading, time
HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HIER))
from kern.telefoon import Telefoon

STOP, BIB = threading.Event(), "/storage/emulated/0/Pictures/Fotobibliotheek"
R = random.Random(29)


def doos(t, *d):
    b = b"".join(d)
    return struct.pack(">I", 8 + len(b)) + t + b


def foto(nr, plek, soort="foto"):
    """foto = zoals ExifTool en camera's hem schrijven; piexif = met het foutje waar ExifInterface van Android op vastloopt (30 dec);
    xmp = de plek alleen in XMP: dat leest de galerij-app niet zelf, dus dan moet de lijst van de laptop helpen."""
    import piexif
    from PIL import Image
    tijd = f"2026:{1 + nr % 12:02d}:{1 + nr % 28:02d} 10:{nr % 60:02d}:00"
    f, beeld = io.BytesIO(), Image.new("RGB", (32, 24), (nr % 256, nr // 256 % 256, 90))
    if soort != "piexif":
        x = Image.Exif(); x.get_ifd(0x8769)[0x9003] = tijd
        if plek and soort == "foto":
            x.get_ifd(0x8825).update({1: "N", 2: (plek[0], 0.0, 0.0), 3: "E", 4: (plek[1], 0.0, 0.0)})
        beeld.save(f, "JPEG", exif=x)
        b = f.getvalue()
        if soort == "xmp":
            g = lambda v, l: f"{int(v)},{(v % 1) * 60:.6f}{l}"
            t = ('http://ns.adobe.com/xap/1.0/\0<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
                 f'<rdf:Description rdf:about="" xmlns:exif="http://ns.adobe.com/exif/1.0/" exif:GPSLatitude="{g(plek[0], "N")}" '
                 f'exif:GPSLongitude="{g(plek[1], "E")}"/></rdf:RDF></x:xmpmeta>').encode()
            b = b[:2] + b"\xff\xe1" + struct.pack(">H", len(t) + 2) + t + b[2:]
        return b + b"\0" * (nr % 977)
    ex = {"Exif": {piexif.ExifIFD.DateTimeOriginal: tijd.encode()}}
    if plek:
        d = lambda v: [(int(abs(v) * 1e6), 1000000), (0, 1), (0, 1)]
        ex["GPS"] = {1: b"N", 2: d(plek[0]), 3: b"E", 4: d(plek[1])}
    beeld.save(f, "JPEG", exif=piexif.dump(ex))
    return f.getvalue() + b"\0" * (nr % 977)


def video(sjabloon, nr, soort, plek):
    """sjabloon met een plek zoals de camera (xyz), Snapchat (loci) of ExifTool (keys) die schrijft."""
    i = sjabloon.rindex(b"moov") - 4
    n = struct.unpack(">I", sjabloon[i:i + 4])[0]
    kop, moov, staart = sjabloon[:i], sjabloon[i + 8:i + n], sjabloon[i + n:]
    if soort == "xyz":
        t = f"{plek[0]:+08.4f}{plek[1]:+09.4f}/".encode()
        moov += doos(b"udta", doos(b"\xa9xyz", struct.pack(">HH", len(t), 0x15c7), t))
    elif soort == "loci":
        moov += doos(b"udta", doos(b"loci", b"\0" * 4, b"\x15\xc7", b"\0", b"\0", struct.pack(">iii", int(plek[1] * 65536), int(plek[0] * 65536), 0), b"earth\0\0"))
    elif soort == "keys":
        t = f"{plek[0]:+.4f}{plek[1]:+.4f}/".encode()
        naam = b"com.apple.quicktime.location.ISO6709"
        moov += doos(b"meta", doos(b"hdlr", b"\0" * 8, b"mdta", b"\0" * 13), doos(b"keys", struct.pack(">II", 0, 1), doos(b"mdta", naam)),
                     doos(b"ilst", doos(struct.pack(">I", 1), doos(b"data", struct.pack(">II", 1, 0), t))))
    return kop + doos(b"moov", moov) + staart + doos(b"free", b"\0" * (nr % 977))


def maak(map_, aantal, begin=0):
    """-> [{'pad', 'naam', 'g', 'plek', 'soort'}], in dezelfde verhouding als een echte bibliotheek."""
    os.makedirs(map_, exist_ok=True)
    mp4 = os.path.join(map_, "sjabloon.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x336699:s=64x48:r=5:d=1", "-c:v", "libx264", "-pix_fmt", "yuv420p", mp4], check=True)
    sj, uit = open(mp4, "rb").read(), []
    os.remove(mp4)
    for k in range(begin, begin + aantal):
        plek = (R.uniform(1, 60), R.uniform(1, 140))
        w = R.random()
        if w < .30: naam, soort = f"Snapchat-{100000 + k}.jpg", "piexif" if w < .25 else "xmp" if w < .27 else "foto"
        elif w < .43: naam, soort = f"Snapchat-{100000 + k}.mp4", "loci"
        elif w < .46: naam, soort = f"Snapchat-{100000 + k}.mp4", "keys"
        elif w < .49: naam, soort = f"VID_20260101_{k:06d}.mp4", "xyz"
        elif w < .56: naam, soort = f"IMG_20260101_{k:06d}.jpg", "foto"
        elif w < .62: naam, soort, plek = f"IMG_20260101_{k:06d}.jpg", "foto", None
        elif w < .91: naam, soort, plek = f"IMG-20260101-WA{k:04d}.jpg", "foto", None
        else: naam, soort, plek = f"VID-20260101-WA{k:04d}.mp4", "geen", None
        b = foto(k, plek, soort) if soort in ("foto", "piexif", "xmp") else video(sj, k, soort, plek)
        p = os.path.join(map_, naam)
        with open(p, "wb") as f:
            f.write(b)
        t = 1767225600 + k * 60
        os.utime(p, (t, t))
        uit.append({"pad": p, "naam": naam, "g": len(b), "plek": plek, "soort": soort})
    return uit


def telling(tel, verwacht, tekst):
    """verwacht: {pad op telefoon: item}"""
    zicht = {x["pad"]: x["grootte"] for x in tel.galerij("/Pictures/Fotobibliotheek/")}
    mist = [p for p in verwacht if p not in zicht]
    te = [p for p in zicht if p not in verwacht]
    fout = [p for p in verwacht if p in zicht and zicht[p] != verwacht[p]["g"]]
    gr = tel.groottes(list(verwacht))
    print(f"{tekst}: {len(verwacht)} verwacht, {len(zicht)} zichtbaar, {len(mist)} ontbreken, {len(te)} oud, {len(fout)} andere grootte; "
          f"als bestand aanwezig {sum(gr[p] == v['g'] for p, v in verwacht.items())}", flush=True)
    return mist, te


def main(werk="/tmp/proef", tussen=lambda tel, oud: None):
    """tussen: wat er tussen de eerste en de tweede export gebeurt (bv. de galerij-app openen). Geeft (tel, {pad op telefoon: item})."""
    schaal = float(os.environ.get("SCHAAL", "1"))
    n = lambda v: int(v * schaal)
    shutil.rmtree(werk, ignore_errors=True)
    tel = Telefoon({"adb": "adb", "telefoon_root": "/storage/emulated/0"})
    print(tel.toestel(), tel.shell("getprop ro.build.version.release; pm list packages --show-versioncode | grep providers.media").split(), flush=True)
    for _ in range(60):                                      # vlak na het opstarten is de opslag er nog niet
        if "klaar" in tel._run(["shell", "d=/sdcard/.ltc_proef; mkdir -p $d && : > $d/.nomedia && rm -rf $d && echo klaar"])[1]:
            break
        time.sleep(3)
    time.sleep(10)
    t0 = time.time()
    a = maak(werk + "/a", n(5595)); b = maak(werk + "/b", n(4246), 20000)
    print(f"gemaakt {time.time() - t0:.0f} s", flush=True)
    oud = {f"{BIB}/2026/2026-{1 + i % 12:02d} Reis {i % 40}/{x['naam']}": x for i, x in enumerate(a)}
    t0 = time.time(); tel.zetten_veel([(x["pad"], p) for p, x in oud.items()], lambda i: None, STOP); print(f"eerste export {time.time() - t0:.0f} s", flush=True)
    telling(tel, oud, "na eerste export, voor bijwerken")
    t0 = time.time(); tel.media_bijwerken(); print(f"bijwerken {time.time() - t0:.0f} s", flush=True)
    telling(tel, oud, "na eerste export")
    tussen(tel, oud)
    paden = list(oud)
    weg, schuif, blijf = paden[:n(1168)], paden[n(1168):n(1168) + n(3084)], paden[n(1168) + n(3084):]
    nu = {p: oud[p] for p in blijf}
    t0 = time.time()
    tel.verplaats_veel([(p, f"{BIB}/2026/{oud[p]['naam']}", oud[p]["g"]) for p in schuif], lambda i: None, STOP)
    nu.update({f"{BIB}/2026/{oud[p]['naam']}": oud[p] for p in schuif})
    tel.verwijder_veel([(p, oud[p]["g"]) for p in weg], lambda i: None, STOP)
    tel.zetten_veel([(x["pad"], f"{BIB}/2026/{x['naam']}") for x in b], lambda i: None, STOP)
    nu.update({f"{BIB}/2026/{x['naam']}": x for x in b})
    print(f"tweede export {time.time() - t0:.0f} s", flush=True)
    telling(tel, nu, "na tweede export, voor bijwerken")
    t0 = time.time(); tel.media_bijwerken(); print(f"bijwerken {time.time() - t0:.0f} s", flush=True)
    mist, te = telling(tel, nu, "na tweede export")
    json.dump({p: {k: x[k] for k in ("naam", "g", "plek", "soort")} for p, x in nu.items()}, open(werk + "/verwacht.json", "w"))
    if mist or te:
        print("ontbreekt:", mist[:5], "oud:", te[:5], flush=True)
        for p in mist[:3]:
            print(tel.shell(f"content query --uri content://media/external/file --projection _id:_data:media_type:is_pending:is_trashed:_size --where \"_data='{p}'\""), flush=True)
    return tel, nu, mist, te


if __name__ == "__main__":
    _, _, mist, te = main()
    sys.exit(1 if mist or te else 0)
