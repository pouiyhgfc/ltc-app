"""Draait één actie tegelijk op de achtergrond: proef -> (jij bevestigt) -> uitvoeren -> nacontrole."""
import contextlib, os, sys, threading, time, traceback, uuid
from datetime import datetime
from kern.bestanden import ACTIE, SLOT, lees_json, schrijf_json_atomair
from kern import bibliotheek, tijdschatting

BEZIG = {"controleren", "proef", "uitvoeren", "nacontrole"}


class Bezig(Exception):
    pass


class Verouderd(Exception):
    pass


class Gebruikersfout(Exception):
    """Fout met een melding in gewone taal (bijv. te weinig ruimte). Wordt zo getoond.
    knop = {"actie", "tekst"}: het scherm toont een knop naar die actie (bijv. eerst vernieuwen)."""
    def __init__(self, melding, knop=None):
        super().__init__(melding)
        self.knop = knop


class Actie:
    """Basis voor elke actie. Subklassen vullen deze vier onderdelen in."""
    naam = ""
    titel = ""
    uitleg = ""
    nodig_telefoon = False
    meteen = False           # één klik: na de proef vanzelf door, tenzij er een waarschuwing is (31 dec). Alleen als er niets stuk kan of `terug`
    terug = False            # onthoudt elke stap; daarna is er een knop Terugdraaien

    def vereisten(self, ctx):
        return []

    def vingerafdruk(self, ctx):
        return ""

    def proef(self, ctx, vg):
        raise NotImplementedError

    def uitvoeren(self, ctx, plan, vg, stop):
        raise NotImplementedError

    def nacontrole(self, ctx, plan, resultaat):
        return []


def _wakker(aan):
    """Houdt Windows wakker tijdens een actie (slaapstand zou een kopie onderbreken)."""
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x00000001 if aan else 0))


class Taakbeheer:
    def __init__(self, ctx, acties, herstel=True):
        self.ctx, self.acties = ctx, acties
        self.map = os.path.join(ctx.cfg["werkmap"], "taken")
        os.makedirs(self.map, exist_ok=True)
        self._lock = threading.Lock()
        self._bewaar_lock = threading.RLock()   # beschermt self.taak tegen gelijktijdig lezen/schrijven
        self._stop = threading.Event()
        self._plannen = {}
        self._klok, self._klok_start = None, 0
        self.taak = {"fase": "rust"}
        self._laatst_bewaard = 0
        if herstel:                             # niet in LTC Foto's: de actie kan gewoon nog lopen in de LTC-app
            self._herstel_onderbroken()

    # ---------- openbaar ----------
    def start_proef(self, naam, door=False):
        with self._lock:
            if self.taak.get("fase") in BEZIG:
                raise Bezig(f"Er loopt al een actie: {self.taak.get('titel')}")
            actie = self.acties[naam]
            self.taak = self._nieuw(actie, "controleren")
            ver = actie.vereisten(self.ctx)
            self.taak["vereisten"] = ver
            mis = [v["tekst"] for v in ver if not v["ok"]]
            if mis:
                self._zet(fase="geweigerd", melding="Nog niet klaar om te starten: " + "; ".join(mis))
                return self.taak["id"]
            self._zet(fase="proef")
            threading.Thread(target=self._proef, args=(actie, door and actie.meteen), daemon=True).start()
            return self.taak["id"]

    def start_uitvoeren(self, plan_id, bevestigd=False):
        with self._lock:
            if self.taak.get("fase") in BEZIG:
                raise Bezig(f"Er loopt al een actie: {self.taak.get('titel')}")
            plan = self._plannen.get(plan_id)
            if not plan or self.taak.get("plan_id") != plan_id:
                raise Verouderd("Deze proef bestaat niet meer. Draai opnieuw een proef.")
            actie = self.acties[plan["actie"]]
            if (plan.get("waarschuwing") or {}).get("bevestig") and not bevestigd:   # 17 dec: eerst 'Toch doorgaan'
                raise ValueError("Lees eerst de waarschuwing en kies 'Toch doorgaan'.")
            geldig = self.ctx.cfg.get("proef_geldig_min", 60)    # 15 dec: 15 -> 60; de vingerafdruk is de echte bewaker
            if time.time() - plan["tijd"] > geldig * 60:
                raise Verouderd(f"De proef is ouder dan {geldig} minuten. Draai opnieuw een proef.")
            if actie.vingerafdruk(self.ctx) != plan["vingerafdruk"]:
                raise Verouderd("Er is iets veranderd sinds de proef (bestanden of telefoon). Draai opnieuw een proef.")
            self._stop.clear()
            self._zet(fase="uitvoeren", voortgang={"n": 0, "totaal": len(plan["items"]), "tekst": ""})
            threading.Thread(target=self._uitvoeren, args=(actie, plan), daemon=True).start()

    def stop(self):
        self._stop.set()

    def status(self):
        with self._bewaar_lock:
            t = {k: (list(v) if isinstance(v, list) else dict(v) if isinstance(v, dict) else v) for k, v in self.taak.items()}
        if "items" in t:
            t["aantal_items"] = len(t["items"])
            t["items"] = t["items"][:500]
        t["log"] = t.get("log", [])[-200:]
        return t

    def logboek(self, n=50):
        rij = []
        for f in sorted(os.listdir(self.map), reverse=True):
            d = lees_json(os.path.join(self.map, f))
            if d:
                rij.append({k: d.get(k) for k in ("id", "actie", "titel", "fase", "start", "eind", "melding", "samenvatting", "voortgang")})
        rij.sort(key=lambda r: r.get("start") or "", reverse=True)
        return rij[:n]

    # ---------- intern ----------
    def _nieuw(self, actie, fase):
        return {"id": datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4], "actie": actie.naam,
                "titel": actie.titel, "fase": fase, "start": datetime.now().isoformat(timespec="seconds"),
                "log": [], "voortgang": {"n": 0, "totaal": 0, "tekst": ""}}

    def _log(self, tekst):
        with self._bewaar_lock:
            self.taak.setdefault("log", []).append(f"{datetime.now():%H:%M:%S} {tekst}")

    def _zet(self, **kw):
        with self._bewaar_lock:
            self.taak.update(kw)
        if "fase" in kw:
            self._log(f"fase: {kw['fase']}")
            if kw["fase"] not in BEZIG:
                with self._bewaar_lock:
                    self.taak["eind"] = datetime.now().isoformat(timespec="seconds")
        self._bewaar(force="fase" in kw)

    def _bewaar(self, force=False):
        if not force and time.time() - self._laatst_bewaard < 1:
            return
        self._laatst_bewaard = time.time()
        with self._bewaar_lock:
            kopie = {k: (list(v) if isinstance(v, list) else v) for k, v in self.taak.items()}
            schrijf_json_atomair(os.path.join(self.map, kopie["id"] + ".json"), kopie)

    def _vg(self, n, totaal, tekst=""):
        with self._bewaar_lock:
            self.taak["voortgang"] = {"n": n, "totaal": totaal, "tekst": tekst, **self._rest(n, totaal)}
            if tekst:
                self._log(tekst)
                self.taak["log"] = self.taak["log"][-1000:]
        self._bewaar()

    def _rest(self, n, totaal):
        """27 dec: "nog ongeveer 6 min". Zonder schatting vooraf (Sorteren e.d.) puur uit hoe het tot nu toe ging."""
        if self.taak.get("fase") != "uitvoeren" or n >= totaal:
            return {}
        weg = time.monotonic() - self._klok_start
        if self._klok:
            sec = self._klok.rest(n, weg)
        elif n >= 5 and weg >= 5:
            sec = weg / n * (totaal - n)
        else:
            return {}
        return {"rest": "nog " + ("" if sec < 50 else "ongeveer ") + tijdschatting.tekst(sec)}

    def _melding_fout(self, stap, e):
        from kern.telefoon import TelefoonFout
        if isinstance(e, Gebruikersfout):
            return f"{e} Er is niets veranderd."
        verder = getattr(self.acties.get(self.taak.get("actie")), "verder", None) if stap == "uitvoeren" else None
        if verder and not isinstance(e, TelefoonFout):           # hier kan al iets verwijderd zijn: niet "er is niets gewist" zeggen
            return f"Er ging iets mis bij stap {stap}: {type(e).__name__}: {e}. {verder}"
        if isinstance(e, PermissionError):
            naam = os.path.basename(getattr(e, "filename", "") or "") or "een bestand"
            return (f"{naam} is in gebruik door een ander programma (bijv. Foto's of Verkenner-voorbeeld). "
                    f"Sluit dat en druk opnieuw op Proefdraaien; wat al klaar was blijft staan en er is niets gewist.")
        if verder:                                               # 23 dec
            return f"{e} {verder}"
        if isinstance(e, (TelefoonFout, Verouderd)):
            return f"{e} (bij stap {stap}). Er is niets gewist."
        return f"Er ging iets mis bij stap {stap}: {type(e).__name__}: {e}. Details staan in het logboek; er is niets gewist."

    def _proef(self, actie, door=False):
        """door: in één klik; zonder waarschuwing gaat hij in dezelfde draad verder, nooit even op 'wacht' (31 dec)."""
        meteen = False
        try:
            plan = actie.proef(self.ctx, self._vg)
            plan_id = uuid.uuid4().hex[:8]
            if "vingerafdruk" not in plan:          # acties die de proef al vingerafdrukken: niet nog eens uitlezen
                plan["vingerafdruk"] = actie.vingerafdruk(self.ctx)
            plan.update(actie=actie.naam, tijd=time.time())
            plan.setdefault("items", [])
            self._plannen = {plan_id: plan}
            extra = {"waarschuwing": plan["waarschuwing"]} if plan.get("waarschuwing") else {}
            plan["kosten"] = tijdschatting.kosten(self.ctx.cfg, actie.naam, plan["items"])
            if plan["kosten"]:
                extra["duur"] = tijdschatting.tekst(sum(plan["kosten"]) + tijdschatting.VAST.get(actie.naam, 0), kort=True)
            meteen = bool(door and not plan.get("waarschuwing") and (plan["items"] or plan.get("ook_leeg")))
            if meteen:
                self._stop.clear()
                extra["voortgang"] = {"n": 0, "totaal": len(plan["items"]), "tekst": ""}
            self._zet(fase="uitvoeren" if meteen else "wacht", plan_id=plan_id, samenvatting=plan.get("samenvatting", {}),
                      items=plan["items"], melding=plan.get("melding", ""), **extra)
        except Gebruikersfout as e:                 # geweigerd met uitleg, niets mis
            self._log(f"geweigerd: {e}")
            self._zet(fase="geweigerd", melding=self._melding_fout("proefdraaien", e), **({"knop": e.knop} if e.knop else {}))
        except Exception as e:
            self._log(traceback.format_exc())
            self._zet(fase="fout", melding=self._melding_fout("proefdraaien", e))
        if meteen:
            self._uitvoeren(actie, plan)

    def _uitvoeren(self, actie, plan):
        with contextlib.ExitStack() as st:
            try:
                st.enter_context(ACTIE(self.ctx.cfg))       # vanaf nu weigert het andere venster weggooien, verplaatsen en Ctrl+Z
                with SLOT(self.ctx.cfg):                     # en wat daar al liep, is eerst klaar
                    pass
            except OSError as e:
                self._zet(fase="fout", melding=f"Kon niet beginnen: {e}. Er is niets veranderd.")
                return
            self._uitvoeren_met_slot(actie, plan)

    def _uitvoeren_met_slot(self, actie, plan):
        _wakker(True)
        vast = tijdschatting.VAST.get(actie.naam, 0)
        self._klok = tijdschatting.Klok(plan["kosten"], vast) if plan.get("kosten") else None
        self._klok_start = time.monotonic()
        try:
            stappen = bibliotheek.Stappen(self.ctx.cfg, actie) if actie.terug else None
            try:
                res = actie.uitvoeren(self.ctx, plan, self._vg, self._stop, *([stappen] if stappen else []))
            finally:
                if stappen:                                 # ook na een fout halverwege
                    stappen.bewaar()
            if self._klok:
                try:
                    tijdschatting.leer(self.ctx.cfg, actie.naam, self._klok.geschat(self.taak["voortgang"]["n"]) + vast, time.monotonic() - self._klok_start)
                except Exception:
                    self._log(traceback.format_exc())       # een schatting mag nooit een gelukte actie laten mislukken
            with self._bewaar_lock:                         # 30 dec: het scherm kan net de status lezen
                self.taak["resultaat"] = res
            if self._stop.is_set():
                self._zet(fase="gestopt", melding=f"Gestopt na {self.taak['voortgang']['n']} van {len(plan['items'])}. Opnieuw starten gaat veilig verder.")
                return
            self._zet(fase="nacontrole")
            fouten = actie.nacontrole(self.ctx, plan, res)
            if fouten:
                self._zet(fase="fout", fouten=fouten, melding="De nacontrole vond problemen: " + "; ".join(fouten[:5]))
            else:
                self._zet(fase="klaar", fouten=[], melding=res.get("melding", "Gelukt."))
        except Exception as e:
            self._log(traceback.format_exc())
            self._zet(fase="fout", melding=self._melding_fout("uitvoeren", e))
        finally:
            self._plannen = {}
            _wakker(False)

    def _herstel_onderbroken(self):
        for f in os.listdir(self.map):
            p = os.path.join(self.map, f)
            d = lees_json(p)
            if d and d.get("fase") in BEZIG:
                v = d.get("voortgang") or {}
                d["fase"] = "onderbroken"
                d["melding"] = (f"Onderbroken (programma of laptop gestopt) na {v.get('n', 0)} van {v.get('totaal', '?')}. "
                                "Er is niets gewist; opnieuw starten gaat veilig verder.")
                schrijf_json_atomair(p, d)
