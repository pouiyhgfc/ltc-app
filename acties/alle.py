"""Alle acties: dunne laag boven de geteste kern. Elke actie: vereisten, vingerafdruk, proef, uitvoeren, nacontrole."""
import hashlib, json, os, shutil
from datetime import datetime
from kern.taken import Actie, Gebruikersfout
from kern import sorteren, datumcheck, dagmappen, media, trips, tripsbijwerken
from kern.bestanden import vrije_naam, veilig_kopieren, veilig_verplaatsen, schrijf_json_atomair
from kern.sensoren import programma_gevonden


def _exiftool_ok(ctx):
    ok = programma_gevonden(ctx.cfg["exiftool"])
    return {"ok": ok, "tekst": "ExifTool gevonden" if ok else "ExifTool ontbreekt (zie installatie)"}


def _telefoon_ok(ctx, schrijven=False):
    """Is de juiste telefoon verbonden? schrijven=True: de actie verandert iets op de telefoon (Vernieuwen, Naar telefoon)."""
    t = ctx.telefoon.toestel()
    serie = ctx.cfg.get("telefoon_serie") or ""
    if t["staat"] == "verbonden" and serie and t.get("serial") != serie:
        return {"ok": False, "tekst": f"Verkeerde telefoon verbonden ({t.get('model', '')}): deze app hoort bij een andere telefoon"}
    if schrijven and ctx.cfg.get("telefoon_alleen_lezen"):
        return {"ok": False, "tekst": "Alleen lezen: met deze instellingen verandert de app niets op de telefoon"}
    teksten = {"verbonden": f"Telefoon verbonden ({t.get('model', '')})", "toestaan": "Druk op 'Toestaan' op je telefoon",
               "geen": "Telefoon niet ingeplugd", "meerdere": "Twee toestellen verbonden: koppel er een los",
               "offline": "Telefoon reageert niet: kabel opnieuw insteken"}
    return {"ok": t["staat"] == "verbonden", "tekst": teksten.get(t["staat"], t.get("melding", "Telefoon niet bereikbaar"))}


def _mb(mb):
    """Megabytes voor op het scherm: '<1' i.p.v. een verwarrende 0, één decimaal onder de 10."""
    return "<1" if 0 < mb < 1 else (round(mb, 1) if mb < 10 else round(mb))


def _vingerafdruk(items):
    """Vingerafdruk van een lijst te doen bestanden; proef en controle gebruiken dezelfde berekening."""
    return hashlib.sha1(repr(sorted((i["bestand"], i.get("doel", ""), i.get("grootte", 0), i.get("uitkomst", ""), i.get("van", ""))
                                    for i in items)).encode()).hexdigest()


def _map_ok(pad, naam):
    ok = os.path.isdir(pad)
    return {"ok": ok, "tekst": f"{naam} gevonden" if ok else f"{naam} niet gevonden: {pad}"}


class Ophalen(Actie):
    naam, titel = "ophalen", "Nieuwe foto's ophalen"
    meteen = True
    uitleg = "Kopieert nieuwe foto's en video's van je telefoon naar _Import telefoon. Op de telefoon verandert niets."
    nodig_telefoon = True

    def vereisten(self, ctx):
        return [_telefoon_ok(ctx), _map_ok(os.path.dirname(ctx.cfg["import"]) or ctx.cfg["import"], "Gebruikersmap")]

    GEZIEN = "opgehaald_namen.txt"     # alles wat de app ooit ophaalde: komt nooit opnieuw

    def _bekend(self, ctx):
        """Wat al eens op de laptop was: (naam, grootte)-paren, plus oude lijsten met alleen namen.
        Alleen de naam is niet genoeg: WhatsApp-namen (IMG-…-WA0001) herhalen zich, zeker met een tweede telefoon."""
        from kern import zelfde
        paren, namen, quarantaine = set(), set(), {}
        self._laptop = {}                                      # kale naam -> [(pad, grootte)], voor zelfde.al_op_laptop
        for k in ("bibliotheek", "import", "twijfel", "quarantaine"):
            for d, _, fs in os.walk(ctx.cfg[k]):
                for f in fs:
                    try:
                        p = os.path.join(d, f)
                        paren.add((f.lower(), os.path.getsize(p)))
                        self._laptop.setdefault(zelfde.kale_naam(f), []).append((p, os.path.getsize(p)))
                        if k == "quarantaine" and media.is_media(f):
                            quarantaine[(f.lower(), os.path.getsize(p))] = f
                    except OSError:
                        namen.add(f.lower())
        lijsten = [os.path.join(ctx.cfg["werkmap"], self.GEZIEN)]   # 15 dec: extra_namen.txt is hierin opgegaan
        for lijst in lijsten:
            if lijst and os.path.exists(lijst):
                with open(lijst, encoding="utf-8-sig") as f:
                    for l in f:
                        l = l.strip()
                        if "|" in l:                       # nieuw formaat: naam|grootte
                            n, g = l.rsplit("|", 1)
                            if g.isdigit():
                                paren.add((n.lower(), int(g)))
                                continue
                        if l:
                            namen.add(l.lower())          # oud formaat: alleen naam
        # wat in de quarantaine staat blijft bekend, ook als die later leeg gegooid wordt
        gezien = getattr(self, "_q_gezien", set())
        if set(quarantaine) - gezien:
            self._q_gezien = gezien | set(quarantaine)
            staat = set()
            if os.path.exists(lijsten[0]):
                with open(lijsten[0], encoding="utf-8-sig") as f:
                    staat = {l.strip().lower() for l in f}
            self._onthoud(ctx, [(f, g) for (n, g), f in quarantaine.items() if f"{n}|{g}" not in staat])
        return paren, namen

    def _onthoud(self, ctx, regels):
        """[(naam, grootte)] erbij in de lijst van wat nooit opnieuw opgehaald hoeft."""
        if regels:
            os.makedirs(ctx.cfg["werkmap"], exist_ok=True)
            with open(os.path.join(ctx.cfg["werkmap"], self.GEZIEN), "a", encoding="utf-8") as f:
                f.write("".join(f"{n}|{g}\n" for n, g in regels))

    def _nieuw(self, ctx):
        paren, namen = self._bekend(ctx)
        root, overslaan = ctx.cfg["telefoon_root"], ctx.cfg.get("telefoon_overslaan", [])
        uit = []
        bronnen = ctx.telefoon.lijst(ctx.cfg["telefoon_mappen"])
        if ctx.cfg.get("whatsapp_uit_galerij", True):          # optie A: alleen WhatsApp-media die de Galerij toont
            gezien_pad = {f["pad"] for f in bronnen}
            wa = [f for f in ctx.telefoon.galerij("WhatsApp/Media/") if f["pad"] not in gezien_pad and "/." not in f["pad"]]
            bronnen += [{**f, "_wa": True} for f in wa]
        for f in bronnen:
            n = os.path.basename(f["pad"]).lower()
            wa = f.get("_wa")                     # WhatsApp uit de Galerij: oude namenlijsten tellen niet (11 dec)
            # Namen die zich herhalen (IMG-…-WA0001, Snapchat-123.jpg): alleen naam+grootte telt, ook buiten de
            # WhatsApp-map, bv. in een Galerij-album (12 dec: 14 album-foto's bleven anders liggen). Echte dubbelen
            # vangt Sorteren daarna op inhoud.
            herhaalt = wa or media.is_whatsapp(os.path.basename(f["pad"])) or n.startswith("snapchat-")
            if (media.is_media(f["pad"]) and (n, f["grootte"]) not in paren and (herhaalt or n not in namen)
                    and (wa or not any(s in f["pad"][len(root):] for s in overslaan))):
                uit.append(f)
        # 30 dec: de laptop zette er een datum of plek in en daardoor klopt de grootte niet meer: kijk dan naar het beeld zelf
        from kern import zelfde
        al = zelfde.al_op_laptop(ctx.telefoon, uit, self._laptop)
        self._onthoud(ctx, [(os.path.basename(f["pad"]), f["grootte"]) for f in uit if f["pad"] in al])
        return [f for f in uit if f["pad"] not in al]

    def _items(self, ctx):
        return [{"bestand": f["pad"], "naam": os.path.basename(f["pad"]), "uitkomst": "ophalen", "grootte": f["grootte"],
                 "reden": f"{f['grootte'] / 1e6:.1f} MB uit {f['pad'].split('/')[-2]}, "
                           f"gemaakt {datetime.fromtimestamp(f['mtime']):%d-%m-%Y}"} for f in self._nieuw(ctx)]

    def vingerafdruk(self, ctx):
        return _vingerafdruk(self._items(ctx))

    def proef(self, ctx, vg):
        items = self._items(ctx)
        mb = sum(i["grootte"] for i in items) / 1e6
        vrij = shutil.disk_usage(os.path.dirname(ctx.cfg["import"]) or ".").free / 1e6
        if mb + 2000 > vrij:
            raise Gebruikersfout(f"Niet genoeg ruimte op de laptop: nodig {mb / 1000:.1f} GB (+2 GB marge), vrij {vrij / 1000:.1f} GB.")
        import time as _t
        schrijf_json_atomair(os.path.join(ctx.cfg["werkmap"], "ophalen.json"), {"t": _t.time()})
        plan = {"items": items, "samenvatting": {"nieuw": len(items), "MB": _mb(mb)}, "vingerafdruk": _vingerafdruk(items),
                "melding": "Geen nieuwe foto's op je telefoon." if not items else f"{len(items)} nieuwe bestanden gevonden."}
        if items and ctx.telefoon is not None:                     # 17 dec: ritme ophalen -> sorteren -> naar telefoon
            try:
                open_ = [i for i in Bijwerken()._verschil(ctx) if i["uitkomst"] != "alleen op telefoon"]
            except Exception:                                      # telefoonkopie niet te lezen: geen waarschuwing, ophalen mag
                open_ = []
            if open_:
                from kern import synclog
                l = synclog.laatste(ctx.cfg["werkmap"])["naar_telefoon"]
                wanneer = f" (laatst naar telefoon: {l['wanneer'][:10]})" if l else ""
                plan["waarschuwing"] = {"bevestig": True, "knop": {"actie": "bijwerken", "tekst": "Eerst naar telefoon"},
                                        "tekst": f"Op je laptop staan {len(open_)} wijzigingen die nog niet op je telefoon staan{wanneer}. "
                                                 "Toch eerst nieuwe foto's ophalen?"}
        return plan

    def uitvoeren(self, ctx, plan, vg, stop):
        gedaan, items = [], plan["items"]

        def klaar(i, dst):
            it = items[i]
            gedaan.append({"van": it["bestand"], "naar": dst, "grootte": it["grootte"]})
            with open(os.path.join(ctx.cfg["werkmap"], self.GEZIEN), "a", encoding="utf-8") as f:
                f.write(f"{it['naam']}|{it['grootte']}\n")
            vg(len(gedaan), len(items), it["naam"])
        ctx.telefoon.ophalen_veel([(it["bestand"], it["grootte"]) for it in items],
                                  lambda i: vrije_naam(os.path.join(ctx.cfg["import"], items[i]["naam"])), klaar, stop,
                                  os.path.join(ctx.cfg["werkmap"], "ophalen_tijdelijk"))
        from kern import synclog
        synclog.noteer(ctx.cfg["werkmap"], "ophalen", aantal=len(gedaan), MB=round(sum(g["grootte"] for g in gedaan) / 1e6))
        return {"gedaan": gedaan, "melding": f"{len(gedaan)} nieuwe bestanden opgehaald. Volgende stap: Sorteren."}

    def nacontrole(self, ctx, plan, res):
        return [f"{os.path.basename(g['naar'])} is onvolledig" for g in res["gedaan"]
                if not os.path.exists(g["naar"]) or os.path.getsize(g["naar"]) != g["grootte"]]


class Sorteren(Actie):
    naam, titel = "sorteren", "Sorteren"
    meteen = terug = True
    uitleg = ("Zet de import in de Fotobibliotheek (jaarmap, of tripmap als je met trips werkt). Dubbelen naar quarantaine, twijfel naar jou. "
              "Bestanden zonder datum erin (WhatsApp) krijgen meteen de datum, zoals bij Datums herstellen; eerst gaat een kopie naar de quarantaine.")

    def vereisten(self, ctx):
        n = sum(1 for _ in media.alle_media(ctx.cfg["import"])) if os.path.isdir(ctx.cfg["import"]) else 0
        return [{"ok": n > 0, "tekst": f"Import: {n} bestanden" if n else "Import is leeg"}, _exiftool_ok(ctx),
                _map_ok(ctx.cfg["bibliotheek"], "Fotobibliotheek")]

    def vingerafdruk(self, ctx):
        return sorteren.vingerafdruk_map(ctx.cfg["import"])

    def proef(self, ctx, vg):
        r = sorteren.maak_plan(ctx.cfg, ctx.sorteer_trips(), vg, tz_trips=ctx.tijdzone_trips())
        bib = ctx.cfg["bibliotheek"]
        vrij = shutil.disk_usage(bib if os.path.isdir(bib) else ctx.cfg["import"]).free / 1e6
        if r["MB_kopie"] + 2000 > vrij:
            raise Gebruikersfout(f"Niet genoeg ruimte voor de kopieën: nodig {r['MB_kopie'] / 1000:.1f} GB (+2 GB marge), vrij {vrij / 1000:.1f} GB.")
        return r

    def uitvoeren(self, ctx, plan, vg, stop, stappen=None):
        return sorteren.voer_uit(ctx.cfg, plan, vg, stop, ctx.log, stappen)

    def nacontrole(self, ctx, plan, res):
        return sorteren.nacontrole(ctx.cfg, plan, res)


class Datums(Actie):
    naam, titel = "datums", "Datums & trips controleren"
    uitleg = "Zoekt bestanden met een ontbrekende datum en losse foto's die in een trip horen. Zekere gevallen herstelt de app; voorstellen en twijfel leg je zelf vast. Wat al in een map staat, blijft daar."

    def vereisten(self, ctx):
        return [_exiftool_ok(ctx), _map_ok(ctx.cfg["bibliotheek"], "Fotobibliotheek")]

    def vingerafdruk(self, ctx):
        return sorteren.vingerafdruk_map(ctx.cfg["bibliotheek"])

    def proef(self, ctx, vg):
        r = datumcheck.controleer(ctx.cfg, ctx.sorteer_trips(), vg, ctx.tijdzone_trips())
        for it in r["items"]:
            it["uitkomst"] = it["categorie"]
        schrijf_json_atomair(os.path.join(ctx.cfg["werkmap"], "datumcheck.json"), r)
        return r

    def uitvoeren(self, ctx, plan, vg, stop):
        res = datumcheck.voer_auto_uit(ctx.cfg, plan, vg, stop, ctx.log, ctx.tijdzone_trips())
        datumcheck.werk_lijst_bij(ctx.cfg["werkmap"], [g["van"] for g in res["gedaan"]])
        return res

    def nacontrole(self, ctx, plan, res):
        return [f"{os.path.basename(g['naar'])} niet gevonden" for g in res["gedaan"] if not os.path.exists(g["naar"])]


class Dagmappen(Actie):
    naam, titel = "dagmappen", "Dagmappen opheffen"
    uitleg = "Haalt bestaande dagmappen (JJJJ-MM-DD) weg: de foto's gaan naar hun tripmap. Albums blijven zoals ze zijn."

    def vereisten(self, ctx):
        return [_map_ok(ctx.cfg["bibliotheek"], "Fotobibliotheek")]

    @staticmethod
    def _vind(ctx):
        r = dagmappen.vind(ctx.cfg["bibliotheek"])
        for it in r["items"]:
            it["uitkomst"] = "omhoog"
        return r

    def vingerafdruk(self, ctx):
        return _vingerafdruk(self._vind(ctx)["items"])     # zelfde items als de proef, anders klopt de vergelijking nooit

    def proef(self, ctx, vg):
        r = self._vind(ctx)
        return {**r, "vingerafdruk": _vingerafdruk(r["items"])}

    def uitvoeren(self, ctx, plan, vg, stop):
        return dagmappen.voer_uit(plan, vg, stop, ctx.log)

    def nacontrole(self, ctx, plan, res):
        over = dagmappen.vind(ctx.cfg["bibliotheek"])["samenvatting"]["bestanden"]
        return [f"er staan nog {over} bestanden in dagmappen"] if over else []


class Platmaken(Actie):
    naam, titel = "plat", "Alles in jaarmappen"
    uitleg = ("Zet elke foto uit een trip- of dagmap los in zijn jaarmap (bv. 2022). Albums en Screenshots blijven staan. "
              "Niets wordt gewist; lege mappen worden opgeruimd en elke verplaatsing staat in het logboek. "
              "Trips uit het Trips-scherm komen bij de volgende Trips bijwerken terug.")

    def vereisten(self, ctx):
        return [_map_ok(ctx.cfg["bibliotheek"], "Fotobibliotheek")]

    @staticmethod
    def _vind(ctx):
        r = dagmappen.vind_plat(ctx.cfg["bibliotheek"])
        for it in r["items"]:
            it["uitkomst"] = "naar jaarmap"
        return r

    def vingerafdruk(self, ctx):
        return _vingerafdruk(self._vind(ctx)["items"])

    def proef(self, ctx, vg):
        r = self._vind(ctx)
        if not r["items"]:
            r["melding"] = "Alles staat al los in de jaarmappen; er verandert niets."
        return {**r, "vingerafdruk": _vingerafdruk(r["items"])}

    def uitvoeren(self, ctx, plan, vg, stop):
        return dagmappen.voer_uit(plan, vg, stop, ctx.log)

    def nacontrole(self, ctx, plan, res):
        over = dagmappen.vind_plat(ctx.cfg["bibliotheek"])["samenvatting"]["bestanden"]
        return [f"er staan nog {over} bestanden in submappen van jaarmappen"] if over else []


class TripsBijwerken(Actie):
    """16 dec: foto's van datum tot datum in de tripmappen uit het Trips-scherm (kern/tripsbijwerken.py)."""
    naam, titel = "trips", "Trips bijwerken"
    meteen = terug = True
    uitleg = ("Zet losse foto's uit de jaarmappen in de trip waar hun datum in valt (map JJJJ/JJJJ-MM Naam). Wat al in een map "
              "staat, blijft daar, ook met een andere datum. Geef je een trip een andere naam, dan verhuist zijn hele map mee. Niets wordt gewist.")

    def vereisten(self, ctx):
        return [_exiftool_ok(ctx), _map_ok(ctx.cfg["bibliotheek"], "Fotobibliotheek")]

    def vingerafdruk(self, ctx):
        bib = ctx.cfg["bibliotheek"]
        bestanden = [{"bestand": p, "grootte": os.path.getsize(p), "van": str(int(os.path.getmtime(p)))}
                     for p in tripsbijwerken.kandidaten(bib, ctx.trips())]
        return _vingerafdruk(bestanden + [{"bestand": "trips.json", "doel": json.dumps(ctx.trips(), sort_keys=True)}])

    def proef(self, ctx, vg):
        trips.verhuisd(ctx.trips_pad, ctx.cfg["bibliotheek"])
        r = tripsbijwerken.maak_plan(ctx.cfg, ctx.trips(), ctx.tijdzone_trips())
        return {**r, "vingerafdruk": self.vingerafdruk(ctx)}

    def uitvoeren(self, ctx, plan, vg, stop, stappen=None):
        try:
            return tripsbijwerken.voer_uit(plan, vg, stop, ctx.log, *([stappen] if stappen else []))
        finally:
            trips.verhuisd(ctx.trips_pad, ctx.cfg["bibliotheek"])

    def nacontrole(self, ctx, plan, res):
        over = tripsbijwerken.maak_plan(ctx.cfg, ctx.trips(), ctx.tijdzone_trips())["items"]
        return [f"nog {len(over)} foto's niet op hun plek"] if over else []


class Datumherstel(Actie):
    naam, titel = "datumherstel", "Datums herstellen"
    uitleg = ("Bestanden zonder datum erin (vooral WhatsApp) krijgen de beste datum, in het bestand zelf: zo zet je Galerij ze "
              "op de juiste dag. Bron: de telefoon (als die is aangesloten en het precies hetzelfde bestand is), anders de naam. "
              "Een datum die er al in staat blijft. Eerst gaat een kopie van elk origineel naar de quarantaine.")

    def vereisten(self, ctx):
        t = _telefoon_ok(ctx)
        return [_exiftool_ok(ctx), _map_ok(ctx.cfg["bibliotheek"], "Fotobibliotheek"),
                {"ok": True, "tekst": t["tekst"] + (" (bron voor ontvangsttijden)" if t["ok"] else " - de app gebruikt dan alleen de namen")}]

    def vingerafdruk(self, ctx):
        return sorteren.vingerafdruk_map(ctx.cfg["bibliotheek"])

    def proef(self, ctx, vg):
        from kern import datumherstel
        tijden = {}
        if _telefoon_ok(ctx)["ok"]:                     # alleen lezen: lijst met bestandsdatums
            lijst = ctx.telefoon.lijst(ctx.cfg["telefoon_mappen"]) + ctx.telefoon.galerij("WhatsApp/Media/")
            tijden = datumherstel.telefoon_tijden(lijst)
        r = datumherstel.maak_plan(ctx.cfg, ctx.tijdzone_trips(), tijden, vg)
        vrij = shutil.disk_usage(ctx.cfg["quarantaine"] if os.path.isdir(ctx.cfg["quarantaine"]) else ctx.cfg["bibliotheek"]).free / 1e6
        if r["MB_kopie"] + 2000 > vrij:
            raise Gebruikersfout(f"Niet genoeg ruimte voor de kopieën: nodig {r['MB_kopie'] / 1000:.1f} GB (+2 GB marge), vrij {vrij / 1000:.1f} GB.")
        return r

    def uitvoeren(self, ctx, plan, vg, stop):
        from kern import datumherstel
        return datumherstel.voer_uit(ctx.cfg, ctx.tijdzone_trips(), plan, vg, stop, ctx.log)

    def nacontrole(self, ctx, plan, res):
        from kern import datumherstel
        return datumherstel.nacontrole(ctx.cfg, ctx.tijdzone_trips(), res)


class Locaties(Actie):
    naam, titel = "locaties", "Locaties aanvullen"
    uitleg = ("Snapchat-bestanden zonder plek krijgen er een, in het bestand zelf: uit een Snapchat-export (zelfde snap) of "
              "anders van de dichtstbijzijnde foto met GPS binnen 1 dag (dan 'geschat'). WhatsApp-foto's en bestanden die al een "
              "plek hebben blijven zoals ze zijn. Eerst gaat een kopie van elk origineel naar de quarantaine. "
              "Doe dit vóór Datums herstellen: dan krijgen snaps ook de juiste tijdzone.")

    def _exports(self, ctx):
        from kern import snapdatums
        d = snapdatums.exportmap(ctx.cfg)
        return d, sorted(os.path.join(d, f) for f in os.listdir(d) if f.lower().endswith(".zip"))

    def vereisten(self, ctx):
        d, z = self._exports(ctx)
        return [_exiftool_ok(ctx), _map_ok(ctx.cfg["bibliotheek"], "Fotobibliotheek"),
                {"ok": True, "tekst": f"{len(z)} Snapchat-export(s) gevonden in {d}" if z else
                 f"Geen Snapchat-export in {d} (mag: dan alleen plekken van foto's ernaast)"}]

    def vingerafdruk(self, ctx):
        return sorteren.vingerafdruk_map(ctx.cfg["bibliotheek"])

    def proef(self, ctx, vg):
        from kern import locaties
        r = locaties.maak_plan(ctx.cfg, ctx.tijdzone_trips(), self._exports(ctx)[1], vg)
        vrij = shutil.disk_usage(ctx.cfg["quarantaine"] if os.path.isdir(ctx.cfg["quarantaine"]) else ctx.cfg["bibliotheek"]).free / 1e6
        if r["MB_kopie"] + 2000 > vrij:
            raise Gebruikersfout(f"Niet genoeg ruimte voor de kopieën: nodig {r['MB_kopie'] / 1000:.1f} GB (+2 GB marge), vrij {vrij / 1000:.1f} GB.")
        return r

    def uitvoeren(self, ctx, plan, vg, stop):
        from kern import locaties
        return locaties.voer_uit(ctx.cfg, plan, vg, stop, ctx.log)

    def nacontrole(self, ctx, plan, res):
        from kern import locaties
        return locaties.nacontrole(ctx.cfg, res)


class Bijwerken(Actie):
    naam, titel = "bijwerken", "Naar telefoon"
    uitleg = ("Maakt de kopie op je telefoon gelijk aan de bibliotheek (de laptop is de baas): nieuwe foto's erop, verplaatste "
              "foto's ook op de telefoon verplaatsen, en wat jij op de laptop weggooide gaat ook op de telefoon weg. Iets wat alleen "
              "op je telefoon staat, blijft staan. Alleen de verschillen gaan over.")
    nodig_telefoon = True
    verder = "Wat al klaar was, blijft klaar. Maak een nieuwe proef; hij doet dan alleen de rest."   # bij een onderbreking
    OPRUIM = "_Opruimen/Fotobibliotheek (niet meer op laptop)"
    VERVANGEN = "_Opruimen/Vervangen door laptop"
    LIJST = "lijst doorgeven"                              # zie kern/telefoonlijst.py

    def vereisten(self, ctx):
        return [_telefoon_ok(ctx, schrijven=True), _map_ok(ctx.cfg["bibliotheek"], "Fotobibliotheek")]

    def _elders(self, ctx):
        if getattr(self, "_el_cache", None) is None:
            from kern import telefoonstand as ts
            self._el_cache = ts.elders(ctx)
        return self._el_cache

    def _verschil(self, ctx):
        self._el_cache = None
        bib = ctx.cfg["bibliotheek"]
        troot = f"{ctx.cfg['telefoon_root']}/{ctx.cfg['telefoon_bibliotheek']}"
        # zelfde lijst als Vernieuwen: alleen foto's/video's, geen verborgen bestanden (.nomedia, prullenbak .trashed-…)
        from kern import telefoonstand as ts
        optel = {rel: v["g"] for rel, v in ts.telefoon_nu(ctx).items()}
        lib = {}
        for p in media.alle_media(bib):
            lib[os.path.relpath(p, bib).replace("\\", "/")] = (p, os.path.getsize(p))
        bekend, _ = Ophalen()._bekend(ctx)        # 17 dec: alleen wat de laptop kent mag op de telefoon weg
        oud = {}                                  # op telefoon, niet (meer) in bibliotheek: (naam, grootte) -> [rel]
        for rel, g in optel.items():
            if rel not in lib:
                oud.setdefault((rel.rsplit("/", 1)[-1], g), []).append(rel)
        verplaatsen, zetten = [], []
        for rel, (p, g) in sorted(lib.items()):
            if optel.get(rel) == g:
                continue
            kand = oud.get((os.path.basename(p), g)) if rel not in optel else None
            if kand:
                van = kand.pop(0)
                verplaatsen.append({"bestand": f"{troot}/{van}", "doel": f"{troot}/{rel}", "naam": os.path.basename(p), "grootte": g,
                                    "uitkomst": "verplaatsen op telefoon", "reden": f"{van} -> {rel}"})
            elif rel not in optel and (os.path.basename(p).lower(), g) in self._elders(ctx):
                continue                          # staat al elders op de telefoon (bv. Galerij-album): niet dubbel zetten
            else:
                zetten.append({"bestand": p, "naam": os.path.basename(p), "rel": rel, "grootte": g, "doel": f"{troot}/{rel}",
                               "uitkomst": "nieuw" if rel not in optel else "gewijzigd", "reden": rel,
                               **({"oud_bekend": (os.path.basename(p).lower(), optel[rel]) in bekend} if rel in optel else {})})
        opruimen = []
        for (naam, g), rels in oud.items():
            for rel in rels:
                weg = (naam.lower(), g) in bekend
                opruimen.append({"bestand": f"{troot}/{rel}", "doel": None, "naam": naam, "grootte": g, "reden": rel,
                                 "uitkomst": "verwijderen op telefoon" if weg else "alleen op telefoon"})
        return verplaatsen + opruimen + zetten

    def vingerafdruk(self, ctx):
        return _vingerafdruk(self._verschil(ctx))

    def _waarschuwingen(self, ctx):
        """17 dec: de laptop is de baas. Telefoonwijzigingen en niet-opgehaalde foto's blokkeren niet meer, maar je moet
        ze eerst zien en bevestigen. Geeft (serial, telefoonstand, [teksten], knop)."""
        from kern import telefoonstand as ts
        from acties.vernieuwen import Vernieuwen
        serial = ctx.telefoon.toestel().get("serial")
        teksten, knop = [], None
        if ts.lees_stand(ctx.cfg["werkmap"], serial) is not None:
            items, _, _ = Vernieuwen()._items(ctx)
            open_ = [i for i in items if i["uitkomst"] in Vernieuwen.OPENSTAAND]
            tel = lambda u: sum(1 for i in open_ if i["uitkomst"] == u)
            delen = [f"{n} {w}" for n, w in ((tel("verplaatsen"), "verplaatst"), (tel("ophalen"), "nieuw"),
                                             (tel("naar quarantaine"), "weggegooid"), (tel("nakijken"), "om na te kijken")) if n]
            if delen:
                teksten.append(f"Op je telefoon is in de Fotobibliotheek iets veranderd ({', '.join(delen)}). "
                               "De laptop is de baas: dat wordt teruggezet zoals op de laptop.")
        n = len(Ophalen()._nieuw(ctx))
        if n:
            teksten.append(f"Er staan nog {n} nieuwe foto's op je telefoon die niet zijn opgehaald. Eerst importeren?")
            knop = {"actie": "ophalen", "tekst": "Eerst importeren"}
        return serial, ts.telefoon_nu(ctx), teksten, knop

    def proef(self, ctx, vg):
        serial, stand_voor, teksten, knop = self._waarschuwingen(ctx)
        items = self._verschil(ctx)
        mb = sum(i["grootte"] for i in items if i["uitkomst"] in ("nieuw", "gewijzigd")) / 1e6
        vrij = ctx.telefoon.vrij_gb()
        if vrij is not None and mb / 1000 + 1 > vrij:
            raise Gebruikersfout(f"Niet genoeg ruimte op de telefoon: nodig {mb / 1000:.1f} GB (+1 GB marge), vrij {vrij} GB.")
        tel = lambda u: sum(1 for i in items if i["uitkomst"] == u)
        plan = {"items": items, "vingerafdruk": _vingerafdruk(items), "serial": serial, "stand_voor": stand_voor,
                "samenvatting": {"erop zetten": tel("nieuw") + tel("gewijzigd"), "verplaatsen": tel("verplaatsen op telefoon"),
                                 "verwijderen": tel("verwijderen op telefoon"), "alleen op telefoon": tel("alleen op telefoon"),
                                 "MB": _mb(mb)}}
        # 30 dec: niets te verplaatsen, maar LTC Galerij heeft de lijst met datums en plekken nog niet (of mist iets)
        if not any(i["uitkomst"] != "alleen op telefoon" for i in items):
            from kern import telefoonlijst
            if telefoonlijst.moet_lijst(ctx, stand_voor):
                items.append({"bestand": "LTC Galerij", "naam": "LTC Galerij", "grootte": 0, "doel": None, "uitkomst": self.LIJST,
                              "reden": "datums en plekken doorgeven aan de app op je telefoon; aan je foto's verandert niets"})
                plan["melding"] = "Je telefoon is al gelijk. Alleen de lijst voor LTC Galerij moet er nog naartoe."
        if teksten:
            plan["waarschuwing"] = {"tekst": " ".join(teksten), "bevestig": True, **({"knop": knop} if knop else {})}
        return plan

    def uitvoeren(self, ctx, plan, vg, stop):
        """Na afloop (ook bij stoppen of een fout) wordt de momentopname: de stand van vóór de export plus wat er gedaan
        is. Zo telt de eigen export nooit als telefoonwijziging, en wat je tijdens de export op je telefoon doet wel."""
        if ctx.cfg.get("telefoon_alleen_lezen"):          # tweede slot, naast de vereisten
            raise Gebruikersfout("Alleen lezen: met deze instellingen verandert de app niets op de telefoon")
        import time as _t
        from kern import telefoonstand as ts
        troot = f"{ctx.cfg['telefoon_root']}/{ctx.cfg['telefoon_bibliotheek'].strip('/')}/"
        rel = lambda pad: pad[len(troot):] if pad.startswith(troot) else None
        stand = dict(plan.get("stand_voor") or {})
        bewaar_map = _t.strftime("%Y-%m-%d %H%M%S")
        gedaan = []
        items = [i for i in plan["items"] if i["uitkomst"] not in ("alleen op telefoon", self.LIJST)]   # onbekend op de laptop: niet aankomen

        def meld(it):
            gedaan.append(it)
            vg(len(gedaan), len(items), f"{it['uitkomst']}: {it['reden']}")

        def verplaatst(it):
            oud = stand.pop(rel(it["bestand"]), {"g": it["grootte"], "t": 0})
            if rel(it["doel"]):                          # verplaatst binnen de bibliotheek (niet naar _Opruimen)
                stand[rel(it["doel"])] = oud
            meld(it)

        def verwijderd(it):
            stand.pop(rel(it["bestand"]), None)
            meld(it)

        def gezet(it):
            stand[rel(it["doel"])] = {"g": it["grootte"], "t": int(_t.time())}
            meld(it)
        soort = lambda *u: [i for i in items if i["uitkomst"] in u]
        ctx.telefoon.ruim_restjes(troot.rstrip("/"))
        try:
            w = soort("verplaatsen op telefoon")
            ctx.telefoon.verplaats_veel([(i["bestand"], i["doel"], i["grootte"]) for i in w], lambda n: verplaatst(w[n]), stop)
            x = soort("verwijderen op telefoon")
            ctx.telefoon.verwijder_veel([(i["bestand"], i["grootte"]) for i in x], lambda n: verwijderd(x[n]), stop)
            for it in soort("gewijzigd"):                      # meestal maar een paar: één voor één
                if stop.is_set():
                    break
                if it.get("oud_bekend"):
                    nieuw = it["doel"] + ".ltcnieuw"           # eerst de nieuwe versie volledig erop, dan pas de oude weg
                    ctx.telefoon.zetten(it["bestand"], nieuw)
                    ctx.telefoon.verwijder(it["doel"])
                    ctx.telefoon.verplaats(nieuw, it["doel"])
                else:                                          # op de telefoon bewerkt (laptop kent die versie niet): apart zetten
                    ctx.telefoon.verplaats(it["doel"], f"{ctx.cfg['telefoon_root']}/{self.VERVANGEN}/{bewaar_map}/{rel(it['doel'])}")
                    ctx.telefoon.zetten(it["bestand"], it["doel"])
                gezet(it)
            y = soort("nieuw")
            if y and not stop.is_set():
                ctx.telefoon.zetten_veel([(i["bestand"], i["doel"]) for i in y], lambda n: gezet(y[n]), stop)
            if gedaan:
                vg(len(gedaan), len(items), "Galerij op je telefoon bijwerken")
                ctx.telefoon.media_bijwerken()
        finally:
            if plan.get("serial"):
                ts.bewaar_stand(ctx.cfg["werkmap"], plan["serial"], stand)
            from kern import synclog
            t = lambda *u: sum(1 for g in gedaan if g["uitkomst"] in u)
            if items:
                synclog.noteer(ctx.cfg["werkmap"], "naar_telefoon", erop=t("nieuw", "gewijzigd"), verplaatst=t("verplaatsen op telefoon"),
                               verwijderd=t("verwijderen op telefoon"), gestopt=len(gedaan) < len(items))
        return {"gedaan": gedaan, "melding": f"Telefoon bijgewerkt: {len(gedaan)} wijzigingen." if items else ""}

    def nacontrole(self, ctx, plan, res):
        fouten = self._controleer(ctx, res)
        if fouten:
            return fouten
        # 30 dec: de bestanden staan goed. Zien Android en LTC Galerij ze ook allemaal, met datum en plek?
        from kern import telefoonlijst, telefoonstand as ts
        from kern.telefoon import TelefoonFout
        try:
            zin, fouten = telefoonlijst.controleer(ctx, {rel: v["g"] for rel, v in ts.telefoon_nu(ctx).items()})
        except TelefoonFout as e:
            zin, fouten = f"Alles staat op je telefoon, maar de controle van de galerij lukte niet: {e} Maak later nog een proef.", []
        res["melding"] = f"{res['melding']} {zin}".strip()
        return fouten

    def _controleer(self, ctx, res):
        fout, weg = [], lambda g: g["uitkomst"] in ("verwijderen op telefoon", "verplaatsen op telefoon")
        nu = ctx.telefoon.groottes([g["doel"] for g in res["gedaan"] if g.get("doel")] + [g["bestand"] for g in res["gedaan"] if weg(g)])
        for g in res["gedaan"]:                                # 27 dec: alles, niet alleen de eerste 300
            if g["uitkomst"] == "verwijderen op telefoon":
                if nu[g["bestand"]] != -1:
                    fout.append(f"{g['naam']} staat nog op de telefoon")
                continue
            if nu[g["doel"]] != g["grootte"]:
                fout.append(f"{g['naam']} staat niet goed op de telefoon")
            elif weg(g) and nu[g["bestand"]] != -1:
                fout.append(f"{g['naam']} staat nog op de oude plek op de telefoon")
        return fout


class Backup(Actie):
    naam, titel = "backup", "Back-up"
    meteen = True
    uitleg = "Kopieert nieuwe en gewijzigde bestanden naar de externe schijf. Oude versies worden apart bewaard, niets gewist."

    def vereisten(self, ctx):
        d = ctx.cfg.get("backup_doel")
        return [{"ok": bool(d) and os.path.isdir(d), "tekst": f"Back-upschijf gevonden: {d}" if d and os.path.isdir(d)
                 else "Back-upschijf niet aangesloten of niet ingesteld (config.json: backup_doel)"}]

    def _verschil(self, ctx):
        bib, doel = ctx.cfg["bibliotheek"], os.path.join(ctx.cfg["backup_doel"], "Fotobibliotheek")
        res = []
        for d, _, fs in os.walk(bib):
            for f in fs:
                p = os.path.join(d, f)
                rel = os.path.relpath(p, bib)
                q = os.path.join(doel, rel)
                if not os.path.exists(q) or os.path.getsize(q) != os.path.getsize(p):
                    res.append({"bestand": p, "naam": f, "rel": rel, "doel": q, "grootte": os.path.getsize(p),
                                "uitkomst": "nieuw" if not os.path.exists(q) else "gewijzigd", "reden": rel})
        return res

    def vingerafdruk(self, ctx):
        return _vingerafdruk(self._verschil(ctx))

    def proef(self, ctx, vg):
        items = self._verschil(ctx)
        return {"items": items, "ook_leeg": True, "vingerafdruk": _vingerafdruk(items), "samenvatting": {"te kopieren": len(items), "MB": _mb(sum(i["grootte"] for i in items) / 1e6)}}

    def uitvoeren(self, ctx, plan, vg, stop):
        stempel = datetime.now().strftime("%Y-%m-%d %H%M")
        versies = os.path.join(ctx.cfg["backup_doel"], "_oude versies", stempel)
        gedaan = []
        for i, it in enumerate(plan["items"]):
            if stop.is_set():
                break
            if os.path.exists(it["doel"]):
                veilig_verplaatsen(it["doel"], os.path.join(versies, os.path.dirname(it["rel"])), ctx.log)
            veilig_kopieren(it["bestand"], it["doel"], ctx.log)
            gedaan.append(it)
            vg(i + 1, len(plan["items"]), it["rel"])
        schrijf_json_atomair(os.path.join(ctx.cfg["werkmap"], "backup.json"), {"laatst": datetime.now().isoformat(timespec="seconds")})
        return {"gedaan": gedaan, "melding": f"Back-up klaar: {len(gedaan)} bestanden bijgewerkt."}

    def nacontrole(self, ctx, plan, res):
        return [f"{g['rel']} klopt niet op de back-upschijf" for g in res["gedaan"]
                if not os.path.exists(g["doel"]) or os.path.getsize(g["doel"]) != g["grootte"]]


class Later(Actie):
    def __init__(self, naam, titel, uitleg):
        self.naam, self.titel, self.uitleg = naam, titel, uitleg

    def vereisten(self, ctx):
        return [{"ok": False, "tekst": "Komt in een volgende versie van het prototype"}]


def alle_acties():
    from acties.vernieuwen import Vernieuwen      # hier: vernieuwen.py gebruikt hulpjes uit dit bestand
    lijst = [Ophalen(), Vernieuwen(), Sorteren(), Datums(), Dagmappen(), Platmaken(), TripsBijwerken(), Locaties(), Datumherstel(), Bijwerken(), Backup(),
             Later("snapchat", "Snapchat-export", "Datum en locatie uit memories_history.json toevoegen (script getest, knop volgt)."),
             Later("opruimen", "Telefoon opruimen", "Download sorteren naar _Opruimen (script bestaat, knop volgt).")]
    return {a.naam: a for a in lijst}
