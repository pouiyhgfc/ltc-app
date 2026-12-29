"""Sneller via de kabel (27 dec): bundels en scripts. Eerst het script door een echte shell, daarna alles door de échte adb met een
nagemaakte telefoon (nep_adbd.py). Zonder adb worden die laatste overgeslagen. Op Windows draait de kabeltest hier met de echte
adb.exe als LTC_ADB is ingevuld (dat doet de workflow Uitgave)."""
import os, shutil, subprocess, sys, threading, time
import pytest
from kern import telefoon as t

NAMEN = ["gewoon.jpg", "met spatie (2).jpg", "l'été \"x\" $HOME `ls`.jpg", "صورة.jpg", "測試 照片.jpg", "-n.jpg", "a&b;c#%.jpg"]
GEEN_STOP = threading.Event()


WIN = sys.platform == "win32"
ADB = os.environ.get("LTC_ADB") or (None if WIN else shutil.which("adb"))


def _tel(root):
    return t.Telefoon({"adb": ADB or "adb", "telefoon_root": str(root).replace(os.sep, "/")})


def _maak(p, inhoud):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(inhoud)
    os.utime(p, (1_700_000_000, 1_700_000_000))
    return str(p)


@pytest.fixture
def toybox(tmp_path):
    """Dezelfde kleine programma's als op Android, als ze er zijn."""
    tb = shutil.which("toybox")
    if not tb:
        return None
    d = tmp_path / "tb"; d.mkdir()
    for x in ("stat", "mv", "mkdir", "rm", "find", "head", "tail", "md5sum"):
        os.symlink(tb, d / x)
    os.symlink(shutil.which("mksh") or shutil.which("sh"), d / "sh")
    return str(d)


@pytest.mark.skipif(sys.platform == "win32", reason="heeft een sh nodig")
@pytest.mark.parametrize("schil", ["sh", "mksh"])
def test_script_in_echte_shell(tmp_path, toybox, schil):
    if not shutil.which(schil):
        pytest.skip(schil)
    tel, r = _tel(tmp_path), str(tmp_path)
    tel._run = lambda args, invoer=None, **k: (lambda p: (p.returncode, p.stdout.decode(), p.stderr.decode()))(
        subprocess.run([shutil.which(schil)], input=invoer, capture_output=True, env={"PATH": toybox or os.environ["PATH"], "LC_ALL": "C.UTF-8"}))
    werk = [(_maak(f"{r}/uit/{n}", n.encode() * 3), f"{r}/in het/doel {i}/{n}", len(n.encode()) * 3) for i, n in enumerate(NAMEN)]
    ok = []
    tel.verplaats_veel(werk, ok.append, GEEN_STOP)
    assert ok == list(range(len(NAMEN))) and os.listdir(f"{r}/uit") == []
    assert tel.groottes([d for _, d, _ in werk] + [f"{r}/niets"]) == {**{d: g for _, d, g in werk}, f"{r}/niets": -1}
    ok.clear(); tel.verplaats_veel(werk, ok.append, GEEN_STOP)                  # nog eens na een storing: ook goed
    assert ok == list(range(len(NAMEN)))
    # nooit overschrijven, nooit iets wat veranderd is; wat wel kan gaat gewoon door
    a, b, c = _maak(f"{r}/x/a", b"1"), _maak(f"{r}/x/b", b"22"), _maak(f"{r}/x/c", b"333")
    _maak(f"{r}/y/a", b"iets anders")
    ok.clear()
    with pytest.raises(t.TelefoonFout, match="a bestaat op de telefoon al"):
        tel.verplaats_veel([(a, f"{r}/y/a", 1), (b, f"{r}/y/b", 99), (c, f"{r}/y/c", 3)], ok.append, GEEN_STOP)
    assert ok == [2] and open(f"{r}/y/a", "rb").read() == b"iets anders" and os.path.exists(a) and os.path.exists(b)
    ok.clear()
    with pytest.raises(t.TelefoonFout, match="ondertussen veranderd"):
        tel.verwijder_veel([(werk[2][1], werk[2][2]), (b, 99), (f"{r}/al weg", 5), (werk[5][1], werk[5][2])], ok.append, GEEN_STOP)
    assert ok == [0, 2, 3] and os.path.exists(b) and not os.path.exists(werk[2][1]) and not os.path.exists(werk[5][1])
    # twee even grote foto's naar dezelfde plek: de tweede blijft staan en telt niet als gelukt
    p, q = _maak(f"{r}/p/foto", b"111"), _maak(f"{r}/q/foto", b"222")
    ok.clear()
    with pytest.raises(t.TelefoonFout, match="bestaat op de telefoon al"):
        tel.verplaats_veel([(p, f"{r}/z/foto", 3), (q, f"{r}/z/foto", 3)], ok.append, GEEN_STOP)
    assert ok == [0] and open(f"{r}/z/foto", "rb").read() == b"111" and open(q, "rb").read() == b"222"
    # een plek die in hetzelfde rijtje eerst vrijkomt mag wel
    ok.clear(); tel.verplaats_veel([(f"{r}/z/foto", f"{r}/z/weg", 3), (q, f"{r}/z/foto", 3)], ok.append, GEEN_STOP)
    assert ok == [0, 1] and open(f"{r}/z/weg", "rb").read() == b"111" and open(f"{r}/z/foto", "rb").read() == b"222"

    # vingerafdruk: begin en eind, ook bij rare namen
    import hashlib
    b = bytes(range(256)) * 100
    f = _maak(f"{r}/v/'gek $n (1).jpg", b)
    assert tel.vingers([f, f"{r}/niets"])[f] == (hashlib.md5(b[:8192]).hexdigest(), hashlib.md5(b[-8192:]).hexdigest())


def test_bundels_passen(monkeypatch):
    w = [(i, f"/m/{i}.jpg", 50_000_000) for i in range(5)] + [(5, "/n/0.JPG", 1), (6, "/n/4.jpg", 300_000_000)]
    b = list(t.Telefoon._bundels(w))
    assert [n for d in b for n, _, _ in d] == list(range(7))
    for d in b:
        namen = [p.rsplit("/", 1)[-1].lower() for _, p, _ in d]
        assert len(set(namen)) == len(namen) and (len(d) == 1 or sum(g for *_, g in d) <= t.BUNDEL_BYTES)
    lang = list(t.Telefoon._bundels([(i, f"C:\\{'x' * 240}\\{i}.jpg", 1) for i in range(300)]))
    assert all(sum(len(p) + 3 for _, p, _ in d) < 21_000 and len(d) <= t.BUNDEL_N for d in lang)


# ---------- door de echte adb ----------
@pytest.fixture
def echt(tmp_path, toybox, monkeypatch):
    if not ADB:
        pytest.skip("geen adb")
    if not WIN:                                            # doe alsof het adb.exe is: \\n wordt \\r\\n
        class AlsWindows:
            def __getattr__(self, n):
                return getattr(subprocess, n)

            def run(self, *a, **k):
                r = subprocess.run(*a, **k)
                r.stdout = r.stdout.replace(b"\n", b"\r\n")
                return r
        monkeypatch.setattr(t, "subprocess", AlsWindows())
    from nep_adbd import NepTelefoon
    monkeypatch.setenv("ANDROID_ADB_SERVER_PORT", "5499")
    monkeypatch.setenv("HOME", str(tmp_path))
    nep = NepTelefoon(path=toybox)
    root = tmp_path / "opslag"; root.mkdir()
    tel = _tel(root); tel._serial = f"127.0.0.1:{nep.poort}"
    subprocess.run([ADB, "connect", tel._serial], capture_output=True, timeout=20)
    for _ in range(50):
        if subprocess.run([ADB, "-s", tel._serial, "get-state"], capture_output=True).stdout.strip() == b"device":
            break
        time.sleep(0.1)
    yield tel, nep, tel.root, tmp_path
    subprocess.run([ADB, "kill-server"], capture_output=True, timeout=20); nep.dicht()


@pytest.mark.skipif(WIN, reason="namen die Windows niet kent")
def test_heen_en_terug_door_echte_adb(echt):
    tel, nep, r, tmp = echt
    src = [_maak(str(tmp / "laptop" / f"m{i}" / n), os.urandom(3000 + i)) for i, n in enumerate(NAMEN * 2)]     # elke naam twee keer
    werk = [(p, f"{r}/Pictures/Bieb/m{i}/{os.path.basename(p)}") for i, p in enumerate(src)]
    ok = []
    nep.starts = 0
    tel.zetten_veel(werk, ok.append, GEEN_STOP)
    assert ok == list(range(len(src))) and nep.starts <= 8, nep.starts                                 # niet 3 per foto
    assert all(open(a, "rb").read() == open(b, "rb").read() for a, b in werk)
    assert not os.path.exists(f"{r}/.ltc_tijdelijk")
    ok.clear()
    tel.ophalen_veel([(b, os.path.getsize(b)) for _, b in werk], lambda i: str(tmp / "terug" / f"{i}" / os.path.basename(src[i])),
                     lambda i, d: ok.append(i), GEEN_STOP, str(tmp / "tijdelijk"))
    assert ok == list(range(len(src))) and not os.path.exists(tmp / "tijdelijk")
    for i, p in enumerate(src):
        q = tmp / "terug" / f"{i}" / os.path.basename(p)
        assert q.read_bytes() == open(p, "rb").read() and int(q.stat().st_mtime) == 1_700_000_000       # datum behouden


@pytest.mark.skipif(WIN, reason="op Linux getest")
def test_kabel_wiebelt_door_echte_adb(echt, monkeypatch):
    """Verbinding valt weg midden in een bundel en komt terug: alles komt goed aan, nergens een half bestand."""
    tel, nep, r, tmp = echt
    src = [_maak(str(tmp / "laptop" / f"{i}.jpg"), os.urandom(200_000)) for i in range(12)]
    werk = [(p, f"{r}/Bieb/{os.path.basename(p)}") for p in src]

    def wacht(self, w):
        for _ in range(100):
            subprocess.run(["adb", "connect", self._serial], capture_output=True)
            if subprocess.run(["adb", "-s", self._serial, "get-state"], capture_output=True).stdout.strip() == b"device":
                return True
            time.sleep(0.1)
    monkeypatch.setattr(t.Telefoon, "_wacht_op_toestel", wacht)
    nep.breek_na = 1_100_000
    ok = []
    tel.zetten_veel(werk, ok.append, GEEN_STOP)
    assert nep.breek_na is None and ok == list(range(12))
    assert all(open(a, "rb").read() == open(b, "rb").read() for a, b in werk)
    assert sorted(os.listdir(f"{r}/Bieb")) == sorted(os.path.basename(p) for p in src)


@pytest.mark.skipif(WIN, reason="op Linux getest")
def test_stoppen_midden_in_een_bundel(echt):
    tel, nep, r, tmp = echt
    src = [_maak(str(tmp / "laptop" / f"{i}.jpg"), os.urandom(20_000_000)) for i in range(5)]
    stop, ok = threading.Event(), []
    threading.Timer(0.35, stop.set).start()
    t0 = time.time()
    tel.zetten_veel([(p, f"{r}/Bieb/{os.path.basename(p)}") for p in src], ok.append, stop)
    assert time.time() - t0 < 8
    er = os.listdir(f"{r}/Bieb") if os.path.isdir(f"{r}/Bieb") else []
    assert len(er) == len(ok) and all(os.path.getsize(f"{r}/Bieb/{f}") == 20_000_000 for f in er)       # alleen hele foto's
    assert not os.path.exists(f"{r}/.ltc_tijdelijk")


def test_kabeltest_door_echte_adb(echt):
    """De test die op de echte telefoon draait, hier met kleine aantallen. De Galerij-vraag kan alleen een echte telefoon beantwoorden."""
    import kabeltest
    tel, nep, r, tmp = echt
    tel.galerij = lambda filter_: []
    eigen = _maak(f"{r}/Pictures/LTC_testlab/van mij.jpg", b"blijft staan")
    uit = kabeltest.meet(tel, groot=1, klein=12, oud=2, zeg=lambda x: None)
    assert uit["fouten"] == []
    assert not os.path.exists(f"{r}/Pictures/LTC_testlab/kabeltest") and os.path.exists(eigen)
    assert "precies gelijk" in kabeltest.verslag(uit)


def test_verwijderen_gelooft_geen_lege_meting(tmp_path):
    """28 dec: leest de app de groottes niet goed, dan telt een foto die er nog staat nooit als verwijderd."""
    tel, p = _tel(tmp_path), "/storage/emulated/0/a.jpg"
    tel._run = lambda args, invoer=None, **k: (0, ("ltc 0 mis\n" if "\nw 0 " in invoer.decode() else "") + "ltc klaar\n", "")
    ok = []
    with pytest.raises(t.TelefoonFout):
        tel.verwijder_veel([(p, 5)], ok.append, GEEN_STOP)
    assert ok == []
