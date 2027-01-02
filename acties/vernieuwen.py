"""Vernieuwen: wat je op je telefoon in de bibliotheek-kopie veranderde, ook op de laptop doen.

Werkt met de momentopname uit kern/telefoonstand.py (ontwerp §6.2 en §6.4). Een botsing (de laptop
veranderde hetzelfde bestand zelf) voert hij niet uit: de laptop houdt dan zijn versie (bewuste keuze)."""
import os
from kern.taken import Actie, Gebruikersfout
from kern.bestanden import vrije_naam, veilig_verplaatsen
from kern import telefoonstand as ts, media
from acties.alle import _telefoon_ok, _map_ok, _vingerafdruk, _mb

Q_MAP = "Verwijderd op telefoon"


class Vernieuwen(Actie):
    naam, titel = "vernieuwen", "Vernieuwen van telefoon"
    uitleg = ("Wat je op je telefoon in de fotobibliotheek veranderde (verplaatst, nieuw, weggegooid), doet de app ook op de "
              "laptop. Weggegooide foto's gaan op de laptop naar de quarantaine; er wordt niets gewist.")
    nodig_telefoon = True

    def vereisten(self, ctx):
        return [_telefoon_ok(ctx, schrijven=True), _map_ok(ctx.cfg["bibliotheek"], "Fotobibliotheek")]

    def _pad(self, ctx, rel):
        return os.path.join(ctx.cfg["bibliotheek"], *rel.split("/"))

    OPENSTAAND = ("ophalen", "verplaatsen", "naar quarantaine", "nakijken")   # wat de laptop nog niet weerspiegelt

    @staticmethod
    def _laptop(ctx):
        """{rel: grootte} van de bibliotheek op de laptop."""
        bib = ctx.cfg["bibliotheek"]
        return {os.path.relpath(p, bib).replace("\\", "/"): os.path.getsize(p) for p in media.alle_media(bib)}

    def _items(self, ctx):
        """(items, te_bewaren_stand, eerste_keer). Een telefoonwijziging telt alleen als de laptop haar nog niet
        weerspiegelt (zelfde pad + grootte): zo geeft herhalen na een onderbreking nooit dubbele foto's."""
        serial = ctx.telefoon.toestel().get("serial")
        if not serial:
            raise Gebruikersfout("Telefoon niet verbonden.")
        troot = f"{ctx.cfg['telefoon_root']}/{ctx.cfg['telefoon_bibliotheek'].strip('/')}"
        nu = ts.telefoon_nu(ctx)
        stand = ts.lees_stand(ctx.cfg["werkmap"], serial)
        lap = self._laptop(ctx)
        item = lambda rel, uitkomst, reden, **kw: {"naam": rel.rsplit("/", 1)[-1], "rel": rel, "uitkomst": uitkomst,
                                                  "reden": reden, "grootte": nu.get(rel, {}).get("g", 0), **kw}
        botsing = lambda rel, reden, **kw: item(rel, "botsing", f"{reden}; de laptop houdt zijn versie", **kw)
        items = []
        if stand is None:                                # eerste keer: de telefoon is leidend (afgesproken 10-11 dec)
            if not nu:                                   # nog geen kopie op de telefoon: niets doen, nooit alles naar quarantaine
                return [], nu, True
            from collections import Counter, defaultdict
            tel_ng = Counter((r.rsplit("/", 1)[-1], nu[r]["g"]) for r in nu)
            lap_ng = defaultdict(list)
            for r, g in lap.items():
                lap_ng[(r.rsplit("/", 1)[-1], g)].append(r)
            for rel in sorted(nu):
                g = nu[rel]["g"]
                if lap.get(rel) == g:
                    continue                             # staat al goed
                if rel in lap:
                    items.append(botsing(rel, f"{rel}: op de laptop staat een ander bestand met deze naam"))
                    continue
                kopie = lap_ng.get((rel.rsplit("/", 1)[-1], g), [])
                los = [p for p in kopie if p not in nu]  # laptop-kopieën die niet al op een telefoonplek staan
                if not kopie:
                    items.append(item(rel, "ophalen", f"staat alleen op je telefoon: {rel}", bestand=f"{troot}/{rel}"))
                elif len(los) == 1 and tel_ng[(rel.rsplit("/", 1)[-1], g)] == 1:
                    items.append(item(rel, "verplaatsen", f"{los[0]} → {rel} (indeling van je telefoon)", van=los[0]))
                elif los:
                    items.append({"naam": rel.rsplit("/", 1)[-1], "rel": rel, "uitkomst": "nakijken", "grootte": 0,
                                  "reden": f"{rel}: zelfde naam en grootte staat vaker op de laptop; leg het zelf goed in de Bibliotheek"})
            kandidaten = [r for r in sorted(lap) if r not in nu and (r.rsplit("/", 1)[-1], lap[r]) not in tel_ng]
            el = ts.elders(ctx) if kandidaten else {}
            for r in kandidaten:
                items.append(self._weg_of_elders(r, lap[r], el))
            return self._vul(items, troot), nu, True
        if not nu and stand:
            raise Gebruikersfout("De fotobibliotheek op je telefoon lijkt leeg of onleesbaar. Kijk of de map "
                                 "Pictures/Fotobibliotheek op je telefoon nog bestaat.")
        v = ts.vergelijk(stand, nu)
        for van, naar in v["verplaatst"]:
            g = nu[naar]["g"]
            if lap.get(naar) == g:
                continue                                 # al gedaan (bijv. vorige keer onderbroken)
            if naar in lap or lap.get(van) != g:
                items.append(botsing(naar, f"{van} → {naar}: ook op de laptop veranderd", van=van))
            else:
                items.append(item(naar, "verplaatsen", f"{van} → {naar}", van=van))
        el = ts.elders(ctx) if any(r in lap and lap[r] == stand[r]["g"] for r in v["weg"]) else {}
        for rel in v["weg"]:
            if rel not in lap:
                continue
            if lap[rel] == stand[rel]["g"]:
                items.append(self._weg_of_elders(rel, stand[rel]["g"], el, "weggegooid op je telefoon"))
            else:
                items.append(botsing(rel, f"{rel}: weggegooid op je telefoon, maar op de laptop veranderd"))
        bewaar = dict(nu)
        # laptopfoto's die al een rol hebben in dit plan blijven van de nieuwe foto's af
        gebruikt = {i[k] for i in items for k in ("rel", "van") if k in i} | {t["rel"] for t in v["twijfel"]}
        nieuw_los = [rel for rel in v["nieuw"] if rel not in lap]
        gelijk, bezet = {}, {}                           # bezet: laptopfoto -> telefoonplekken die er al bij horen
        if nieuw_los:
            from kern import zelfde
            kaal = lambda r: zelfde.kale_naam(r.rsplit("/", 1)[-1])
            namen = {kaal(r) for r in nieuw_los}
            # foto's die de laptop zelf verplaatste staan op de telefoon nog op de oude plek: ook dan is het nieuwe een kopie
            oude_plek = [r for r in sorted(nu) if r in stand and r not in lap and kaal(r) in namen]
            lap_index, pad_rel = {}, {}
            for r in sorted(lap):
                p = self._pad(ctx, r)
                pad_rel[p] = r
                lap_index.setdefault(kaal(r), []).append((p, lap[r]))
            kand_tel = [{"pad": f"{troot}/{rel}", "grootte": nu[rel]["g"]} for rel in sorted({*nieuw_los, *oude_plek})]
            al = zelfde.al_op_laptop(ctx.telefoon, kand_tel, lap_index)
            gelijk = {rel: [pad_rel[p] for p in al.get(f"{troot}/{rel}", [])] for rel in nieuw_los}
            for q in oude_plek:
                for p in al.get(f"{troot}/{q}", []):
                    bezet.setdefault(pad_rel[p], set()).add(q)
        for rel in v["nieuw"]:
            g = nu[rel]["g"]
            if lap.get(rel) == g:
                continue
            if rel in lap and rel in stand and lap[rel] == stand[rel]["g"]:   # alleen op de telefoon bewerkt
                items.append(item(rel, "vervangen door telefoon",
                                  f"op je telefoon bewerkt: {rel}; de laptopversie gaat naar de quarantaine", bestand=f"{troot}/{rel}"))
            elif rel in lap:
                items.append(botsing(rel, f"{rel}: op de laptop staat een ander bestand met deze naam"))
            else:
                # staat de foto nog ergens anders in de bibliotheek op de telefoon, dan is dit een kopie en geen verhuizing
                kand = [r for r in gelijk.get(rel, []) if r not in gebruikt and r not in nu and not bezet.get(r, set()) - {rel}]
                if kand and rel in stand:                # op de telefoon bewerkt, op de laptop verplaatst: de laptop is de baas
                    items.append(botsing(rel, f"{rel}: op je telefoon bewerkt, maar op de laptop verplaatst naar {kand[0]}"))
                elif len(kand) == 1:
                    gebruikt.add(kand[0])
                    items.append(item(rel, "verplaatsen", f"{kand[0]} → {rel} (stond al op de laptop)", van=kand[0]))
                elif len(kand) > 1:
                    items.append({"naam": rel.rsplit("/", 1)[-1], "rel": rel, "uitkomst": "nakijken", "grootte": 0,
                                  "reden": f"{rel}: zelfde foto staat vaker op de laptop; leg het zelf goed in de Bibliotheek"})
                    bewaar.pop(rel, None)                        # blijft openstaan tot het op de laptop goed staat
                else:
                    items.append(item(rel, "ophalen", f"nieuw op je telefoon: {rel}", bestand=f"{troot}/{rel}"))
        for t in v["twijfel"]:
            rel = t["rel"]
            if (rel in nu and lap.get(rel) == nu[rel]["g"]) or (rel not in nu and rel not in lap):
                continue                                 # de laptop weerspiegelt het al
            items.append({"naam": rel.rsplit("/", 1)[-1], "rel": rel, "uitkomst": "nakijken",
                          "reden": f"{rel}: {t['reden']}; leg het zelf goed in de Bibliotheek", "grootte": 0})
            bewaar.pop(rel, None)                        # blijft openstaan tot het op de laptop goed staat
            if rel in stand:
                bewaar[rel] = stand[rel]
        return self._vul(items, troot), bewaar, False

    @staticmethod
    def _weg_of_elders(rel, g, el, reden="staat niet (meer) op je telefoon"):
        """Niet meer in de bibliotheek-kopie op de telefoon: naar quarantaine, tenzij hij elders op de telefoon staat."""
        naam = rel.rsplit("/", 1)[-1]
        plek = el.get((naam.lower(), g))
        if plek:
            return {"naam": naam, "rel": rel, "uitkomst": "elders op telefoon", "grootte": 0,
                    "reden": f"staat op je telefoon in {plek}; blijft op de laptop: {rel}"}
        return {"naam": naam, "rel": rel, "uitkomst": "naar quarantaine", "grootte": g, "reden": f"{reden}: {rel}"}

    @staticmethod
    def _vul(items, troot):
        """Elk item een bron op de telefoon, voor de vingerafdruk (die ook uitkomst en van meeneemt)."""
        for i in items:
            i.setdefault("bestand", f"{troot}/{i['rel']}")
        return items

    def vingerafdruk(self, ctx):
        return _vingerafdruk(self._items(ctx)[0])

    def proef(self, ctx, vg):
        items, nu, eerste = self._items(ctx)
        tel = lambda u: sum(1 for i in items if i["uitkomst"] == u)
        stand = ts.lees_stand(ctx.cfg["werkmap"], ctx.telefoon.toestel().get("serial")) or {}
        weg = tel("naar quarantaine")
        waarschuwing = None
        if weg >= 5 and (weg > 100 or weg > 0.25 * len(stand)):      # veel tegelijk: extra opletten
            waarschuwing = {"tekst": f"Let op: {weg} foto's zouden naar de quarantaine gaan omdat ze niet meer op je telefoon "
                                     f"staan. Klopt dat? Zo niet: druk niet op Uitvoeren en kijk eerst op je telefoon."}
        sam = {"nieuw": tel("ophalen"), "verplaatst": tel("verplaatsen"), "weggegooid": tel("naar quarantaine"),
               "nakijken": tel("nakijken"), "botsing": tel("botsing"), "bewerkt": tel("vervangen door telefoon"),
               "elders op telefoon": tel("elders op telefoon")}
        if eerste:
            if weg >= 5:
                waarschuwing = {"tekst": f"Let op: {weg} foto's staan niet (meer) op je telefoon en gaan op de laptop naar de "
                                         f"quarantaine (Verwijderd op telefoon). Er wordt niets gewist. Kijk de lijst na voordat je op Uitvoeren drukt."}
            if sam["verplaatst"] >= 50:
                waarschuwing = waarschuwing or {"tekst": f"Let op: {sam['verplaatst']} foto's worden op je laptop verplaatst naar de "
                                                         f"indeling van je telefoon. Kijk de lijst na voordat je op Uitvoeren drukt."}
        if eerste and not nu:
            melding = ("Je telefoon heeft nog geen kopie van de bibliotheek; er verandert niets op de laptop. "
                       "Zet hem er eerst op via Exporteren > Naar telefoon.")
        elif eerste:
            melding = ("Eerste keer: je telefoon is leidend. Wat op je telefoon op een andere plek staat, wordt op de laptop ook "
                       "verplaatst; wat alleen op je telefoon staat wordt opgehaald; wat niet (meer) op je telefoon staat gaat op de laptop naar de quarantaine. "
                       "Daarna onthoudt de app de stand.")
        elif not items:
            melding = "Niets veranderd op je telefoon."
        else:
            melding = f"{len(items)} wijzigingen op je telefoon gevonden." + (" Bij een botsing houdt de laptop zijn versie." if sam["botsing"] else "")
        return {"items": items, "samenvatting": sam, "vingerafdruk": _vingerafdruk(items), "stand_nu": nu,
                **({"waarschuwing": waarschuwing} if waarschuwing else {}),
                "serial": ctx.telefoon.toestel().get("serial"), "melding": melding,
                "MB": _mb(sum(i["grootte"] for i in items if i["uitkomst"] == "ophalen") / 1e6)}

    def uitvoeren(self, ctx, plan, vg, stop):
        if ctx.cfg.get("telefoon_alleen_lezen"):          # tweede slot, naast de vereisten
            raise Gebruikersfout("Alleen lezen: met deze instellingen verandert de app niets op de bibliotheek via deze telefoon")
        bib, gedaan = ctx.cfg["bibliotheek"], []
        volgorde = {"verplaatsen": 0, "naar quarantaine": 1, "vervangen door telefoon": 2, "ophalen": 3}
        werk = sorted((i for i in plan["items"] if i["uitkomst"] in volgorde), key=lambda i: volgorde[i["uitkomst"]])
        leeg_kandidaten = set()
        los, nieuw = [i for i in werk if i["uitkomst"] != "ophalen"], [i for i in werk if i["uitkomst"] == "ophalen"]
        for n, it in enumerate(los):
            if stop.is_set():
                break
            doel = self._pad(ctx, it["rel"])
            if it["uitkomst"] == "verplaatsen":
                src = self._pad(ctx, it["van"])
                naar = veilig_verplaatsen(src, os.path.dirname(doel), ctx.log, naam=it["naam"])
                leeg_kandidaten.add(os.path.dirname(src))
            elif it["uitkomst"] == "naar quarantaine":
                sub = os.path.dirname(it["rel"]).split("/") if "/" in it["rel"] else []
                naar = veilig_verplaatsen(doel, os.path.join(ctx.cfg["quarantaine"], Q_MAP, *sub), ctx.log)
                leeg_kandidaten.add(os.path.dirname(doel))
            else:                                                # vervangen door telefoon: laptopversie bewaren, dan telefoonversie ophalen
                sub = os.path.dirname(it["rel"]).split("/") if "/" in it["rel"] else []
                veilig_verplaatsen(doel, os.path.join(ctx.cfg["quarantaine"], "Vervangen door telefoon", *sub), ctx.log)
                ctx.telefoon.ophalen(it["bestand"], doel, it["grootte"])
                naar = doel
            gedaan.append({**it, "naar": naar})
            vg(n + 1, len(werk), f"{it['uitkomst']}: {it['rel']}")

        def klaar(i, naar):
            gedaan.append({**nieuw[i], "naar": naar})
            vg(len(gedaan), len(werk), f"ophalen: {nieuw[i]['rel']}")
        if nieuw and not stop.is_set():                      # vrije_naam: nooit overschrijven, anders ' (2)'
            ctx.telefoon.ophalen_veel([(i["bestand"], i["grootte"]) for i in nieuw], lambda i: vrije_naam(self._pad(ctx, nieuw[i]["rel"])),
                                      klaar, stop, os.path.join(ctx.cfg["werkmap"], "ophalen_tijdelijk"))
        self._ruim_lege_mappen(bib, leeg_kandidaten)
        if not stop.is_set():
            ts.bewaar_stand(ctx.cfg["werkmap"], plan["serial"], plan["stand_nu"])
        return {"gedaan": gedaan, "melding": f"Laptop bijgewerkt: {len(gedaan)} wijzigingen van je telefoon overgenomen."}

    @staticmethod
    def _ruim_lege_mappen(bib, mappen):
        """Lege mappen (bijv. na een hernoemde map op de telefoon) weghalen, nooit de bibliotheek zelf."""
        bib = os.path.normcase(os.path.realpath(bib))
        for m in sorted(mappen, key=len, reverse=True):
            while os.path.normcase(os.path.realpath(m)).startswith(bib + os.sep):
                try:
                    os.rmdir(m)                  # lukt alleen als de map leeg is
                except OSError:
                    break
                m = os.path.dirname(m)

    def nacontrole(self, ctx, plan, res):
        return [f"{g['rel']} is niet goed overgenomen" for g in res["gedaan"] if not os.path.exists(g["naar"])]
