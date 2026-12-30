"""Bestaande dagmappen (JJJJ-MM-DD ...) opheffen: inhoud één niveau omhoog naar de tripmap."""
import os, re
from kern.bestanden import veilig_verplaatsen

DAG = re.compile(r"^\d{4}-\d{2}-\d{2}(\s.*)?$")


def vind(bib):
    items = []
    for d, dirs, fs in os.walk(bib):
        rel = os.path.relpath(d, bib).replace("\\", "/")
        if rel.split("/")[0].lower() == "albums":
            dirs[:] = []
            continue
        for x in list(dirs):
            if DAG.match(x):
                dagmap = os.path.join(d, x)
                for dd, _, ff in os.walk(dagmap):
                    sub = os.path.relpath(dd, dagmap)
                    for f in ff:
                        items.append({"bestand": os.path.join(dd, f), "naam": f, "dagmap": dagmap,
                                      "doel": os.path.normpath(os.path.join(d, sub)),
                                      "reden": f"{x} -> {os.path.relpath(d, bib).replace(os.sep, '/')}"})
                dirs.remove(x)
    return {"items": items, "samenvatting": {"dagmappen": len({i["dagmap"] for i in items}), "bestanden": len(items)}}


JAAR = re.compile(r"^\d{4}$")


def vind_plat(bib):
    """Alles in de jaarmappen (12 dec, bewuste keuze): elk bestand in een submap van een jaarmap gaat naar die jaarmap.
    Albums en Screenshots & app-afbeeldingen zijn geen jaarmappen en blijven zoals ze zijn."""
    items = []
    for jaar in sorted(os.listdir(bib)) if os.path.isdir(bib) else []:
        jpad = os.path.join(bib, jaar)
        if not (JAAR.match(jaar) and os.path.isdir(jpad)):
            continue
        for sub in sorted(os.listdir(jpad)):
            spad = os.path.join(jpad, sub)
            if not os.path.isdir(spad):
                continue
            for dd, _, ff in os.walk(spad):
                for f in sorted(ff):
                    if f.lower() in ("desktop.ini", "thumbs.db"):
                        continue                      # systeembestandjes van Windows: laten staan
                    items.append({"bestand": os.path.join(dd, f), "naam": f, "dagmap": spad, "doel": jpad,
                                  "reden": f"{os.path.relpath(dd, bib).replace(os.sep, '/')} -> {jaar}"})
    return {"items": items, "samenvatting": {"mappen": len({i["dagmap"] for i in items}), "bestanden": len(items)}}


def voer_uit(plan, vg, stop, log):
    gedaan = []
    for i, it in enumerate(plan["items"]):
        if stop.is_set():
            break
        if os.path.exists(it["bestand"]):
            gedaan.append({"van": it["bestand"], "naar": veilig_verplaatsen(it["bestand"], it["doel"], log)})
        vg(i + 1, len(plan["items"]), it["naam"])
    for dm in sorted({it["dagmap"] for it in plan["items"]}, key=len, reverse=True):
        for d, _, _ in sorted(os.walk(dm), key=lambda w: len(w[0]), reverse=True):
            try:
                os.rmdir(d)          # alleen als leeg
            except OSError:
                pass
    n_mappen = len({i["dagmap"] for i in plan["items"]})
    over = sorted({it["dagmap"] for it in plan["items"] if os.path.isdir(it["dagmap"])})
    melding = f"{len(gedaan)} bestanden uit {n_mappen} mappen verplaatst." + (f" {len(over)} mappen bleven staan (niet leeg)." if over else " Lege mappen zijn opgeruimd.")
    return {"gedaan": gedaan, "melding": melding, "mappen_over": over}
