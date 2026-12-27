"""Kabeltest: hoe snel gaan foto's over de kabel, oud tegen nieuw? Dubbelklik kabeltest.bat.
Gebruikt alleen zelfgemaakte wegwerpbestanden in Pictures/LTC_testlab/kabeltest en Pictures/LTC_kabeltest op je telefoon en ruimt die op.
Je eigen foto's worden niet gelezen, verplaatst of gewist. De uitslag staat ook in kabeltest.log."""
import os, shutil, sys, tempfile, threading, time

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from kern import plek
GEGEVENS = plek.voorbereiden(HIER)
from kern import tijdschatting
from kern.config import laad_config
from kern.telefoon import Telefoon, TelefoonFout

RAAR = ["met spatie (2).jpg", "l'ete $x `y`.jpg", "صورة.jpg", "測試 照片.jpg", "-streepje.jpg"]
OPDRACHT = {"verplaatsen": 4198, "erop zetten": 4015, "verwijderen": 1164}
STOP = threading.Event()


def meet(tel, groot=8, klein=120, oud=12, zeg=print):
    """Geeft {"tijden": {...}, "fouten": [...]}. Seconden per bestand, of MB/s bij groot."""
    from PIL import Image
    basis, tijden, fouten = f"{tel.root}/Pictures/LTC_testlab/kabeltest", {}, []
    kijk = f"{tel.root}/Pictures/LTC_kabeltest"             # niet in LTC_testlab: daar staat .nomedia, dus die ziet de Galerij nooit
    ruim = f"rm -rf -- '{basis}' '{kijk}'"

    def klok(naam, aantal, doe):
        t = time.perf_counter(); doe(); s = time.perf_counter() - t
        tijden[naam] = s / aantal
        return s
    with tempfile.TemporaryDirectory() as d:
        def maak(sub, naam, n):
            p = os.path.join(d, sub, naam); os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(os.urandom(n))
            os.utime(p, (1_700_000_000, 1_700_000_000))
            return p
        g = [maak("groot", f"g{i}.jpg", 20_000_000) for i in range(groot)]
        k = [maak("klein", n, 400_000) for n in RAAR + [f"k{i}.jpg" for i in range(klein - len(RAAR))]]
        o = [maak("oud", f"o{i}.jpg", 400_000) for i in range(oud)]
        naar = lambda ps, sub: [(p, f"{basis}/{sub}/{os.path.basename(p)}") for p in ps]
        lijst = lambda w: [(b, os.path.getsize(a)) for a, b in w]
        niets = lambda *a: None
        gelijk = lambda a, b: os.path.isfile(b) and open(a, "rb").read() == open(b, "rb").read()
        try:
            tel.shell(ruim)
            wg, wk, wo = naar(g, "groot"), naar(k, "klein"), naar(o, "oud")
            zeg("1/6 Kleine foto's erop, oude manier...")
            klok("erop oud", oud, lambda: [tel.zetten(a, b) for a, b in wo])
            zeg("2/6 Kleine foto's erop, nieuwe manier...")
            klok("erop nieuw", klein, lambda: tel.zetten_veel(wk, niets, STOP))
            zeg("3/6 Grote foto's erop...")
            s = klok("groot erop", groot, lambda: tel.zetten_veel(wg, niets, STOP)); tijden["MB/s erop"] = groot * 20 / s
            zeg("4/6 Terughalen en vergelijken...")
            klok("ophalen oud", oud, lambda: [tel.ophalen(b, os.path.join(d, "t1", os.path.basename(a)), os.path.getsize(a)) for a, b in wo])
            klok("ophalen nieuw", klein, lambda: tel.ophalen_veel(lijst(wk), lambda i: os.path.join(d, "t2", os.path.basename(k[i])), niets, STOP, os.path.join(d, "tijd")))
            s = klok("groot ophalen", groot, lambda: tel.ophalen_veel(lijst(wg), lambda i: os.path.join(d, "t3", os.path.basename(g[i])), niets, STOP, os.path.join(d, "tijd")))
            tijden["MB/s ophalen"] = groot * 20 / s
            for ps, t in ((o, "t1"), (k, "t2"), (g, "t3")):
                for p in ps:
                    q = os.path.join(d, t, os.path.basename(p))
                    if not gelijk(p, q):
                        fouten.append(f"niet gelijk teruggekomen: {os.path.basename(p)}")
                    elif abs(os.path.getmtime(q) - 1_700_000_000) > 2:
                        fouten.append(f"datum niet behouden: {os.path.basename(p)}")
            zeg("5/6 Verplaatsen en verwijderen op de telefoon...")
            v = lambda w, sub: [(b, b.replace("/kabeltest/", f"/kabeltest/{sub}/"), os.path.getsize(a)) for a, b in w]
            klok("verplaatsen oud", oud, lambda: [tel.verplaats(a, b) for a, b, _ in v(wo, "m")])
            klok("verplaatsen nieuw", klein, lambda: tel.verplaats_veel(v(wk, "m"), niets, STOP))
            er = tel.groottes([b for _, b, _ in v(wk, "m")])
            fouten += [f"niet goed verplaatst: {b.rsplit('/', 1)[-1]}" for _, b, n in v(wk, "m") if er[b] != n]
            klok("verwijderen oud", oud, lambda: [tel.verwijder(b) for _, b, _ in v(wo, "m")])
            klok("verwijderen nieuw", klein, lambda: tel.verwijder_veel([(b, n) for _, b, n in v(wk, "m")], niets, STOP))
            fouten += [f"niet verwijderd: {b.rsplit('/', 1)[-1]}" for b, n in tel.groottes([b for _, b, _ in v(wk, "m")]).items() if n != -1]
            zeg("6/6 Ziet de Galerij nieuwe en verplaatste foto's?")
            echt = os.path.join(d, "ltc_galerijtest.jpg")
            Image.new("RGB", (200, 150), (200, 90, 30)).save(echt)
            ziet = lambda sub: any(f"/LTC_kabeltest/{sub}/" in x["pad"] for x in tel.galerij("LTC_kabeltest"))
            tel.zetten(echt, f"{kijk}/galerij/ltc_galerijtest.jpg")
            tijden["galerij vanzelf"] = ziet("galerij")
            t = time.perf_counter(); tel.media_bijwerken(); tijden["galerij bijwerken duurt"] = time.perf_counter() - t
            tijden["galerij na bijwerken"] = ziet("galerij")
            tel.verplaats(f"{kijk}/galerij/ltc_galerijtest.jpg", f"{kijk}/galerij2/ltc_galerijtest.jpg")
            tel.media_bijwerken()
            tijden["galerij na verplaatsen"] = ziet("galerij2") and not ziet("galerij")
        finally:
            try:
                tel.shell(ruim)
                tel.media_bijwerken()
            except TelefoonFout:
                zeg("Opruimen lukte niet (kabel los?). Draai de test nog een keer, dan ruimt hij op.")
    return {"tijden": tijden, "fouten": fouten}


def tarief(t):
    """Van de meting naar seconden per foto en MB per seconde, voor de tijdschatting in de app."""
    los = lambda klein, mbs: round(max(0.005, klein - 0.4 / mbs), 4)
    return {"erop": (los(t["erop nieuw"], t["MB/s erop"]), round(t["MB/s erop"], 1)),
            "ophalen": (los(t["ophalen nieuw"], t["MB/s ophalen"]), round(t["MB/s ophalen"], 1)),
            "verplaatsen": (round(t["verplaatsen nieuw"], 4), 0), "verwijderen": (round(t["verwijderen nieuw"], 4), 0)}


def verslag(r):
    t, kom = r["tijden"], lambda x, n=2: f"{x:.{n}f}".replace(".", ",")
    ja = lambda x: "ja" if x else "nee"
    uit = ["", f"{'':14}{'oud':>10}{'nieuw':>10}   (seconden per foto van 0,4 MB)"]
    uit += [f"{n:14}{kom(t[n + ' oud'], 3):>10}{kom(t[n + ' nieuw'], 3):>10}" for n in ("erop", "ophalen", "verplaatsen", "verwijderen")]
    uit += ["", f"Grote foto's: {kom(t['MB/s erop'], 1)} MB/s erop, {kom(t['MB/s ophalen'], 1)} MB/s ophalen",
            f"Galerij ziet een nieuwe foto vanzelf: {ja(t['galerij vanzelf'])}; na bijwerken: {ja(t['galerij na bijwerken'])}; "
            f"na verplaatsen: {ja(t['galerij na verplaatsen'])} (bijwerken duurt {kom(t['galerij bijwerken duurt'], 1)} s)", ""]
    m = {w: (OPDRACHT[w] * t[k + " oud"] / 60, OPDRACHT[w] * t[k + " nieuw"] / 60) for w, k in (("verplaatsen", "verplaatsen"), ("erop zetten", "erop"), ("verwijderen", "verwijderen"))}
    uit += [f"Naar schatting voor {OPDRACHT[w]} foto's {w}: {kom(a, 0)} min was het, {kom(b, 1)} min wordt het" for w, (a, b) in m.items()]
    uit += ["", "FOUTEN:"] + r["fouten"][:20] if r["fouten"] else ["", "Alle foto's kwamen precies gelijk over, met de goede datum en naam."]
    return "\n".join(uit)


def main():
    regels = []

    def zeg(x):
        print(x, flush=True); regels.append(str(x))
    try:
        cfg = laad_config(os.path.join(GEGEVENS, "config.json"))
        tel = Telefoon(cfg)
        s = tel.toestel()
        if s["staat"] != "verbonden":
            zeg(s.get("melding") or "Telefoon niet gevonden. Sluit de kabel aan, ontgrendel je telefoon en probeer het opnieuw.")
            return 1
        zeg("Kabeltest: duurt ongeveer 2 minuten. Laat de kabel zitten.")
        zeg(tel._run(["version"], serial=False)[1].split("\n")[1].strip())
        r = meet(tel, zeg=zeg)
        zeg(verslag(r))
        if not r["fouten"]:
            tijdschatting.bewaar_tarief(cfg, tarief(r["tijden"]))
            zeg("De app gebruikt deze tijden voortaan voor zijn schatting.")
        return 1 if r["fouten"] else 0
    except Exception as e:
        zeg(f"Gestopt: {type(e).__name__}: {e}")
        return 1
    finally:
        with open(os.path.join(GEGEVENS, "kabeltest.log"), "w", encoding="utf-8") as f:
            f.write("\n".join(regels))


if __name__ == "__main__":
    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    sys.exit(main())
