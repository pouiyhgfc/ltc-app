"""Eén blijvend ExifTool-proces (-stay_open) in plaats van één proces per bestand."""
import os, subprocess, threading, time, json
from PIL import Image
from kern import media, exifsessie


def _jpg(p):
    Image.new("RGB", (8, 8)).save(p)
    return str(p)


def test_zelfde_uitkomst_als_los_proces(tmp_path):
    a = _jpg(tmp_path / "a.jpg")
    with exifsessie.Sessie("exiftool") as s:
        r = s.voer_uit(["-charset", "filename=utf8", "-q", "-m", "-DateTimeOriginal=2020:01:02 03:04:05", "-o", str(tmp_path / "b.jpg"), a])
        assert r.returncode == 0 and os.path.exists(tmp_path / "b.jpg")
        r = s.voer_uit(["-q", "-m", "-if", "not $DateTimeOriginal", "-DateTimeOriginal=2021:01:01 00:00:00",
                        "-o", str(tmp_path / "c.jpg"), str(tmp_path / "b.jpg")])
        assert r.returncode == 2 and not os.path.exists(tmp_path / "c.jpg")        # -if sloeg over
        r = s.voer_uit(["-q", str(tmp_path / "bestaat-niet.jpg")])
        assert r.returncode == 1 and b"not found" in r.stderr
        r = s.voer_uit(["-j", "-DateTimeOriginal", str(tmp_path / "b.jpg")])
        assert json.loads(r.stdout)[0]["DateTimeOriginal"] == "2020:01:02 03:04:05"


def test_een_proces_voor_alle_bestanden(tmp_path, monkeypatch):
    """media.schrijf_tags binnen een sessie start geen nieuw ExifTool-proces per bestand."""
    paden = [_jpg(tmp_path / f"f{i}.jpg") for i in range(5)]
    gestart = []
    echt = subprocess.Popen
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: gestart.append(a) or echt(*a, **k))
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("los proces gestart")))
    with media.sessie("exiftool"):
        for p in paden:
            assert media.schrijf_tags("exiftool", p, ["-DateTimeOriginal=2020:01:02 03:04:05"]) == (True, "")
        metas = media.exif("exiftool", paden)
    assert len(gestart) == 1
    assert all(media.meta_van(metas, p)["DateTimeOriginal"] == "2020:01:02 03:04:05" for p in paden)


def test_namen_met_vreemde_tekens(tmp_path):
    p = _jpg(tmp_path / "Café 台北 ☕.jpg")
    with media.sessie("exiftool"):
        assert media.schrijf_tags("exiftool", p, ["-DateTimeOriginal=2020:01:02 03:04:05"]) == (True, "")
    assert media.meta_van(media.exif("exiftool", [p]), p)["DateTimeOriginal"] == "2020:01:02 03:04:05"


def test_vastgelopen_proces_geeft_timeout_en_herstart(tmp_path):
    a = _jpg(tmp_path / "a.jpg")
    hangt = tmp_path / "hangt.sh"
    hangt.write_text("#!/bin/sh\nexec sleep 60\n"); hangt.chmod(0o755)        # neemt alles aan, antwoordt nooit
    with exifsessie.Sessie(str(hangt)) as s:
        t = time.time()
        try:
            s.voer_uit(["-ver"], timeout=0.5)
            assert False, "had moeten stoppen"
        except subprocess.TimeoutExpired:
            pass
        assert time.time() - t < 5 and s._p is None                           # vastgelopen proces is gestopt
        s.exiftool = "exiftool"
        r = s.voer_uit(["-j", "-FileName", a])                                 # daarna gewoon verder met een nieuw proces
        assert r.returncode == 0 and json.loads(r.stdout)[0]["FileName"] == "a.jpg"


def test_buiten_sessie_los_proces(tmp_path):
    p = _jpg(tmp_path / "a.jpg")
    assert media.schrijf_tags("exiftool", p, ["-DateTimeOriginal=2020:01:02 03:04:05"]) == (True, "")


def test_kapotte_sessie_valt_terug_op_los_proces(tmp_path, monkeypatch):
    """Werkt -stay_open niet (andere ExifTool-versie op Windows?), dan gewoon de oude manier: één proces per bestand."""
    pogingen = []
    def kapot(self, args, timeout=120):
        pogingen.append(1)
        raise BrokenPipeError("ExifTool stopte onverwacht")
    monkeypatch.setattr(exifsessie.Sessie, "voer_uit", kapot)
    paden = [_jpg(tmp_path / f"f{i}.jpg") for i in range(3)]
    with media.sessie("exiftool"):
        for p in paden:
            assert media.schrijf_tags("exiftool", p, ["-DateTimeOriginal=2020:01:02 03:04:05"]) == (True, "")
    assert len(pogingen) == 1                                                    # na de eerste mislukking niet meer proberen
    assert media.meta_van(media.exif("exiftool", paden[-1:]), paden[-1])["DateTimeOriginal"] == "2020:01:02 03:04:05"
