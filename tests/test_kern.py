import os, json, pytest
from conftest import zet_staat, telbestand
from kern import bestanden
from kern.telefoon import Telefoon, TelefoonFout
from kern.config import laad_config


def cfg_met(adb, tmp_path):
    return {"adb": adb, "telefoon_root": "/storage/emulated/0"}


@pytest.mark.parametrize("staat,verwacht", [
    ("device", "verbonden"), ("unauthorized", "toestaan"), ("none", "geen"),
    ("offline", "offline"), ("twee", "meerdere")])
def test_toestel_staten(neptel, tmp_path, staat, verwacht):
    adb, d = neptel
    zet_staat(d, staat)
    t = Telefoon(cfg_met(adb, tmp_path)).toestel()
    assert t["staat"] == verwacht
    if verwacht == "verbonden":
        assert t["model"] == "Redmi Note 15 Pro 5G" and t["serial"] == "ABC123"


def test_lijst_met_rare_namen(neptel, tmp_path):
    adb, d = neptel
    telbestand(d, "DCIM/Camera/IMG_20260928_143000.jpg", mtime=1790000000)
    telbestand(d, "DCIM/Camera/-streepje met spatie.jpg")
    telbestand(d, "DCIM/Camera/صورة 照片.jpg", b"y" * 5)
    lijst = Telefoon(cfg_met(adb, tmp_path)).lijst(["DCIM/Camera", "BestaatNiet"])
    namen = {os.path.basename(x["pad"]): x for x in lijst}
    assert set(namen) == {"IMG_20260928_143000.jpg", "-streepje met spatie.jpg", "صورة 照片.jpg"}
    assert namen["صورة 照片.jpg"]["grootte"] == 5
    assert namen["IMG_20260928_143000.jpg"]["mtime"] == 1790000000
    assert namen["IMG_20260928_143000.jpg"]["pad"] == "/storage/emulated/0/DCIM/Camera/IMG_20260928_143000.jpg"


def test_ophalen_behoudt_datum_en_controleert_grootte(neptel, tmp_path):
    adb, d = neptel
    telbestand(d, "DCIM/Camera/a.jpg", b"z" * 4096, mtime=1790000000)
    t = Telefoon(cfg_met(adb, tmp_path))
    dst = str(tmp_path / "imp" / "a.jpg")
    t.ophalen("/storage/emulated/0/DCIM/Camera/a.jpg", dst, 4096)
    assert os.path.getsize(dst) == 4096 and int(os.path.getmtime(dst)) == 1790000000
    assert not os.path.exists(dst + ".part")


def test_ophalen_kabel_eruit_laat_geen_echt_bestand(neptel, tmp_path):
    adb, d = neptel
    telbestand(d, "DCIM/Camera/b.jpg", b"z" * 4096)
    zet_staat(d, "device", breek_na=0)
    t = Telefoon(cfg_met(adb, tmp_path))
    dst = str(tmp_path / "imp" / "b.jpg")
    with pytest.raises(TelefoonFout):
        t.ophalen("/storage/emulated/0/DCIM/Camera/b.jpg", dst, 4096)
    assert not os.path.exists(dst)


def test_niet_toegestaan_geeft_duidelijke_fout(neptel, tmp_path):
    adb, d = neptel
    zet_staat(d, "unauthorized")
    with pytest.raises(TelefoonFout) as e:
        Telefoon(cfg_met(adb, tmp_path)).lijst(["DCIM"])
    assert "Toestaan" in str(e.value)


def test_zetten_en_grootte(neptel, tmp_path):
    adb, d = neptel
    src = tmp_path / "x.jpg"; src.write_bytes(b"q" * 777)
    t = Telefoon(cfg_met(adb, tmp_path))
    t.zetten(str(src), "/storage/emulated/0/Pictures/Fotobibliotheek/2026/x y.jpg")
    assert t.grootte("/storage/emulated/0/Pictures/Fotobibliotheek/2026/x y.jpg") == 777


def test_veilig_verplaatsen_overschrijft_nooit(tmp_path):
    (tmp_path / "doel").mkdir()
    (tmp_path / "doel" / "a.jpg").write_bytes(b"oud")
    src = tmp_path / "a.jpg"; src.write_bytes(b"nieuw")
    log = tmp_path / "log.tsv"
    dst = bestanden.veilig_verplaatsen(str(src), str(tmp_path / "doel"), str(log))
    assert dst.endswith("a (2).jpg")
    assert (tmp_path / "doel" / "a.jpg").read_bytes() == b"oud"
    assert open(dst, "rb").read() == b"nieuw"
    assert str(src) in log.read_text(encoding="utf-8")


def test_veilig_kopieren_weigert_bestaand_doel(tmp_path):
    a = tmp_path / "a"; a.write_bytes(b"1"); b = tmp_path / "b"; b.write_bytes(b"2")
    with pytest.raises(FileExistsError):
        bestanden.veilig_kopieren(str(a), str(b))
    assert b.read_bytes() == b"2"


def test_geen_wisfunctie_in_bestanden():
    import inspect
    bron = inspect.getsource(bestanden)
    for verboden in ("os.remove(", "os.unlink(", "shutil.rmtree(", "send2trash"):
        assert verboden not in bron


def test_json_atomair(tmp_path):
    p = str(tmp_path / "x.json")
    bestanden.schrijf_json_atomair(p, {"a": 1})
    assert json.load(open(p)) == {"a": 1} and not [f for f in os.listdir(tmp_path) if f.endswith(".tmp")]


def test_config_standaarden(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"bibliotheek": str(tmp_path / "bib")}), encoding="utf-8")
    c = laad_config(str(p))
    assert c["poort"] == 8765 and c["telefoon_root"] == "/storage/emulated/0"
    assert c["bibliotheek"] == str(tmp_path / "bib")
    assert "DCIM" in c["telefoon_mappen"] and "/Pictures/Fotobibliotheek/" in c["telefoon_overslaan"]
