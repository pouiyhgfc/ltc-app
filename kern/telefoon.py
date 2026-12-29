"""De enige plek die adb aanroept. Altijd met serienummer, tijdslimiet, UTF-8 en volledige paden."""
import os, re, shlex, shutil, subprocess, sys, time

MELDINGEN = [
    (r"unauthorized", "Druk op 'Toestaan' op je telefoon (vink 'Altijd toestaan' aan)."),
    (r"more than one device", "Er zijn twee toestellen verbonden. Koppel er een los."),
    (r"offline", "De telefoon reageert niet (offline). Haal de kabel eruit en steek hem opnieuw in."),
    (r"no devices|not found", "Telefoon niet gevonden. Controleer de kabel en of USB-foutopsporing aan staat."),
    (r"connection reset|closed|protocol fault|failed to copy", "Verbinding met de telefoon verbroken. Steek de kabel opnieuw in en start opnieuw; niets is half gekopieerd."),
    (r"No space left", "De opslag van je telefoon is vol."),
]


class TelefoonFout(Exception):
    pass


# Fouten die vanzelf overgaan (kabel wiebelt, telefoon even offline/traag): wachten op dezelfde telefoon en opnieuw.
TIJDELIJK = re.compile(r"verbroken|offline|te traag|niet gevonden|onvolledig|niet volledig", re.I)


# 27 dec: elke start van adb kost ~0,15 s. Bij duizenden foto's is dat het meeste wachten, dus gaan ze in bundels.
BUNDEL_N, BUNDEL_BYTES, BUNDEL_TEKENS = 80, 120_000_000, 20_000      # tekens: Windows staat hooguit 32.767 per opdracht toe
RIJ_N = 100                                                          # verplaatsen of verwijderen: zoveel per keer
# Elk los programmaatje (stat, mv) kost op de telefoon ook tijd (~15 ms). Daarom vraagt de app de groottes van een heel rijtje in
# één keer op, vóór en na. v = verplaatsen, w = kijken of hij weg is; [ -e ] zit in de shell zelf en kost niets. Nooit overschrijven.
SCRIPT = """v() { if [ -e "$3" ]; then if [ -e "$2" ]; then echo "ltc $1 bestaat"; else echo "ltc $1 ok"; fi; else mv -n "$2" "$3" 2>/dev/null; if [ -e "$2" ]; then echo "ltc $1 mis"; else echo "ltc $1 ok"; fi; fi; } </dev/null
w() { if [ -e "$2" ]; then echo "ltc $1 mis"; else echo "ltc $1 ok"; fi; } </dev/null
k() { echo "ltc $1 $(head -c 8192 "$2" 2>/dev/null | md5sum) $(tail -c 8192 "$2" 2>/dev/null | md5sum)"; } </dev/null
"""
WAAROM = {"weg": "staat niet meer op de telefoon", "anders": "is ondertussen veranderd; maak een nieuwe proef",
          "bestaat": "bestaat op de telefoon al op de nieuwe plek", "mis": "lukte niet"}


def vertaal(err):
    for patroon, tekst in MELDINGEN:
        if re.search(patroon, err, re.I):
            return tekst
    return "Onbekende fout van adb: " + err.strip()[:200]


def _tekst(b):
    """adb.exe op Windows maakt van elke \\n een \\r\\n. Hier meteen weg: anders heet een foto ineens "a.jpg\\r" en lijkt hij verdwenen."""
    return b.decode("utf-8", "replace").replace("\r\n", "\n")


class Telefoon:
    def __init__(self, cfg):
        self.adb = cfg["adb"] if isinstance(cfg["adb"], list) else [cfg["adb"]]
        self.root = cfg.get("telefoon_root", "/storage/emulated/0")
        self._serial = None
        self._namen = {}           # serial -> verkoopnaam (een keer opvragen)
        self._flags = {"creationflags": 0x08000000} if sys.platform == "win32" else {}  # geen zwart venster

    def _run(self, args, timeout=30, serial=True, invoer=None, stop=None):
        cmd = list(self.adb)
        if serial:
            cmd += ["-s", self._serial or self._zoek_serial()]
        try:
            if stop is not None:
                return self._run_stopbaar(cmd + args, timeout, stop)
            r = subprocess.run(cmd + args, capture_output=True, timeout=timeout, input=invoer, **self._flags)
        except subprocess.TimeoutExpired:
            raise TelefoonFout("De telefoon reageert te traag (tijdslimiet). Probeer opnieuw.")
        except FileNotFoundError:
            raise TelefoonFout("adb is niet gevonden. Controleer het pad naar adb in config.json.")
        return r.returncode, _tekst(r.stdout), _tekst(r.stderr)

    def _run_stopbaar(self, cmd, timeout, stop):
        """Voor een bundel foto's: op Stoppen meteen afbreken. Wat al heel over is telt daarna gewoon mee."""
        eind = time.time() + timeout
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **self._flags) as pr:
            while True:
                try:
                    out, err = pr.communicate(timeout=0.3)
                    return pr.returncode, _tekst(out), _tekst(err)
                except subprocess.TimeoutExpired:
                    if stop.is_set() or time.time() > eind:
                        pr.kill()
                        pr.communicate()
                        return -1, "", "gestopt" if stop.is_set() else "te traag"

    def toestel(self):
        try:
            code, out, err = self._run(["devices", "-l"], timeout=8, serial=False)
        except TelefoonFout as e:
            return {"staat": "fout", "melding": str(e)}
        regels = [l for l in out.splitlines()[1:] if l.strip() and not l.startswith("*")]
        if not regels:
            return {"staat": "geen"}
        if len(regels) > 1:
            return {"staat": "meerdere", "melding": vertaal("more than one device")}
        delen = regels[0].split()
        serial, st = delen[0], delen[1]
        m = re.search(r"model:(\S+)", regels[0])
        staat = {"device": "verbonden", "unauthorized": "toestaan", "offline": "offline"}.get(st, "geen_rechten")
        info = {"staat": staat, "serial": serial, "model": m.group(1).replace("_", " ") if m else ""}
        if staat == "verbonden":
            self._serial = serial
            info["model"] = self._verkoopnaam(serial) or info["model"]
        return info

    def _verkoopnaam(self, serial):
        """adb geeft bij Xiaomi alleen de typecode (GP4BC); de verkoopnaam staat in een eigenschap."""
        if serial not in self._namen:
            try:
                code, out, _ = self._run(["shell", "getprop ro.product.marketname"], timeout=8)
                self._namen[serial] = out.strip() if code == 0 else ""
            except TelefoonFout:
                return ""
        return self._namen[serial]

    def _zoek_serial(self):
        t = self.toestel()
        if t["staat"] != "verbonden":
            raise TelefoonFout(t.get("melding") or vertaal({"toestaan": "unauthorized", "offline": "offline"}.get(t["staat"], "no devices")))
        return t["serial"]

    def shell(self, cmd, timeout=60):
        code, out, err = self._run(["shell", cmd], timeout=timeout)
        if code != 0 and err.strip() and "No such file" not in err:
            raise TelefoonFout(vertaal(err))
        return out

    def lijst(self, mappen):
        res = []
        for m in mappen:
            p = f"{self.root}/{m.strip('/')}"
            out = self.shell(f"find {shlex.quote(p)} -type f -exec stat -c '%s|%Y|%n' {{}} + 2>/dev/null", timeout=120)
            for l in out.splitlines():
                delen = l.split("|", 2)
                if len(delen) == 3 and delen[0].isdigit():
                    res.append({"pad": delen[2], "grootte": int(delen[0]), "mtime": int(delen[1])})
        return res

    def galerij(self, filter_):
        """Foto's/video's uit de Android-medialijst (= wat de Galerij toont: geen .nomedia-mappen, geen prullenbak)
        waarvan het pad `filter_` bevat. Voor WhatsApp: alleen wat je in de Galerij hebt laten staan (optie A, 11 dec)."""
        res = []
        for soort in ("images", "video"):
            out = self.shell(f"content query --uri content://media/external/{soort}/media --projection _data:_size:date_modified "
                             f"--where \"_data LIKE '%{filter_}%'\"", timeout=120)
            for l in out.splitlines():
                m = re.search(r"_data=(.*), _size=(\d+), date_modified=(\d+)\s*$", l)
                if m:
                    res.append({"pad": m.group(1), "grootte": int(m.group(2)), "mtime": int(m.group(3))})
        return res

    def _wacht_op_toestel(self, wacht):
        """Wacht tot dezelfde telefoon weer verbonden is (nooit een andere). True als hij terug is."""
        eind, gewenst = time.time() + wacht, self._serial
        while True:
            try:
                t = self.toestel()                        # let op: toestel() onthoudt zelf het serienummer dat hij ziet
                if t["staat"] == "verbonden" and (gewenst is None or t.get("serial") == gewenst):
                    return True
            except TelefoonFout:
                pass
            self._serial = gewenst                        # andere telefoon: daar nooit op verder
            if time.time() >= eind:
                return False
            time.sleep(2)

    def _met_herstel(self, doe, pogingen=3, wacht=60):
        """15 dec: een korte onderbreking breekt een hele actie niet meer af. Bij een tijdelijke fout: wachten
        (max `wacht` s) tot dezelfde telefoon terug is, dan dit ene bestand opnieuw. Lukt het niet: de oude melding."""
        for poging in range(pogingen):
            try:
                return doe()
            except TelefoonFout as e:
                if poging == pogingen - 1 or not TIJDELIJK.search(str(e)) or not self._wacht_op_toestel(wacht):
                    raise

    def ophalen(self, src, dst, grootte):
        """adb pull -a naar dst.part, groottecontrole, dan hernoemen. dst mag nog niet bestaan.
        Een half .part van een onderbroken poging is van de app zelf en wordt bij de volgende poging overschreven."""
        if os.path.exists(dst):
            raise FileExistsError(dst)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        part = dst + ".part"

        def een_keer():
            code, out, err = self._run(["pull", "-a", src, part], timeout=60 + grootte // 500_000)
            if code != 0:
                raise TelefoonFout(vertaal(err or out))
            if os.path.getsize(part) != grootte:
                raise TelefoonFout(f"Kopie van {os.path.basename(src)} is onvolledig. Start opnieuw.")
        self._met_herstel(een_keer)
        os.replace(part, dst)
        return dst

    def zetten(self, src, dst):
        """Push naar een plek die nog niet bestaat (Naar telefoon zet een gewijzigde versie eerst apart).
        23 dec: eerst als <dst>.ltcdeel, pas bij de juiste grootte krijgt hij zijn echte naam. Kabel eruit = nooit een halve
        foto in de Galerij; het restje ruimt ruim_restjes() bij de volgende keer op."""
        map_, deel, n = dst.rsplit("/", 1)[0], dst + ".ltcdeel", os.path.getsize(src)

        def een_keer():
            self.shell(f"mkdir -p {shlex.quote(map_)}")
            code, out, err = self._run(["push", src, deel], timeout=60 + n // 500_000)
            if code != 0:
                raise TelefoonFout(vertaal(err or out))
            d, e = shlex.quote(deel), shlex.quote(dst)
            uit = self.shell(f'[ "$(stat -c %s {d})" = {n} ] && mv -n {d} {e}; stat -c %s {e} 2>/dev/null').strip()   # in één keer: scheelt tijd
            if uit != str(n):
                raise TelefoonFout(f"{os.path.basename(src)} staat niet volledig op de telefoon.")
        self._met_herstel(een_keer)

    def ruim_restjes(self, map_):
        """Halve kopieën van de app zelf (.ltcdeel, .ltcnieuw) van een onderbroken export; foto's hebben nooit zo'n naam."""
        self.shell(f"find {shlex.quote(map_)} -type f \\( -name '*.ltcdeel' -o -name '*.ltcnieuw' \\) -delete", timeout=120)

    def verplaats(self, src, dst):
        """Verplaatst op de telefoon zelf (mv -n: overschrijft nooit). Controleert daarna."""
        self.shell(f"mkdir -p {shlex.quote(dst.rsplit('/', 1)[0])}")
        g = self.grootte(src)
        self.shell(f"mv -n {shlex.quote(src)} {shlex.quote(dst)}")
        if self.grootte(dst) != g or self.grootte(src) != -1:
            raise TelefoonFout(f"Verplaatsen op de telefoon lukte niet: {dst.rsplit('/', 1)[1]} (bestaat het doel al?)")

    def verwijder(self, pad):
        """17 dec: echt verwijderen op de telefoon (alleen voor bestanden die de laptop kent; zie Bijwerken). Controleert daarna."""
        self.shell(f"rm -f -- {shlex.quote(pad)}")
        if self.grootte(pad) != -1:
            raise TelefoonFout(f"Verwijderen op de telefoon lukte niet: {pad.rsplit('/', 1)[-1]}")

    # ---- bundels ----

    @property
    def _tijdelijk(self):
        """Buiten DCIM, Pictures en Movies: een half bestand van een losgetrokken kabel telt zo nergens mee."""
        return f"{self.root}/.ltc_tijdelijk"

    def _script(self, regels, timeout=120):
        """Veel regels in één keer naar de telefoon. Geeft {nummer: uitkomst}. Via stdin: geen limiet op de lengte."""
        def een_keer():
            code, out, err = self._run(["shell", "sh"], timeout=timeout, invoer=(SCRIPT + "\n".join([*regels, "echo ltc klaar"]) + "\n").encode("utf-8"))
            uit = {int(m.group(1)): m.group(2).strip() for m in re.finditer(r"^ltc (\d+) ?(.*)$", out, re.M)}
            uit["groottes"] = {m.group(2): int(m.group(1)) for m in re.finditer(r"^g(\d+)\|(.*)$", out, re.M)}
            if "ltc klaar" not in out or len(uit) - 1 < sum(1 for r in regels if r[:2] in ("v ", "w ", "k ")):
                raise TelefoonFout(vertaal(err) if err.strip() else "Verbinding met de telefoon verbroken.")
            return uit
        return self._met_herstel(een_keer)

    @staticmethod
    def _regel(soort, nr, *delen):
        return " ".join([soort, str(nr), *(shlex.quote(str(d)) for d in delen)])

    @staticmethod
    def _mappen(paden):
        mappen = sorted({p.rsplit("/", 1)[0] for p in paden})
        return ["mkdir -p " + " ".join(shlex.quote(m) for m in mappen) + " </dev/null"]

    def _meld(self, uit, namen, klaar):
        """Wat gelukt is doorgeven, ook als er verderop iets misging; pas daarna de eerste fout."""
        fout = None
        for i, naam in namen:
            if uit.get(i) == "ok":
                klaar(i)
            elif fout is None:
                fout = f"{naam} {WAAROM.get(uit.get(i), 'lukte niet')}."
        if fout:
            raise TelefoonFout(fout)

    @staticmethod
    def _meet(paden):
        """Eén regel die de grootte van al deze bestanden meldt; wat er niet is ontbreekt in de uitkomst."""
        return "stat -c 'g%s|%n' " + " ".join(shlex.quote(p) for p in paden) + " 2>/dev/null </dev/null"

    def _verplaats_rij(self, deel):
        """deel: [(nr, van, naar, grootte)] -> {nr: uitkomst}. Meten, verplaatsen, weer meten. Is het bij een vorige poging (kabel eruit)
        al gebeurd, dan is dat ook goed."""
        uit = {}
        voor = self._script([self._meet([p for _, a, b, _ in deel for p in (a, b)])])["groottes"]
        doen, bronnen = [], {a for _, a, _, _ in deel}
        for nr, a, b, g in deel:
            if a not in voor:
                uit[nr] = "ok" if voor.get(b) == g else "weg"
            elif voor[a] != g:
                uit[nr] = "anders"
            elif b in voor and b not in bronnen:            # staat er nu een die zelf ook nog verhuist, dan beslist het script
                uit[nr] = "bestaat"
            else:
                doen.append((nr, a, b, g))
        if doen:
            r = self._script(self._mappen(b for _, _, b, _ in doen) + [self._regel("v", nr, a, b) for nr, a, b, _ in doen] +
                             [self._meet([b for _, _, b, _ in doen])])
            for nr, _, b, g in doen:
                uit[nr] = r[nr] if r[nr] != "ok" or r["groottes"].get(b) == g else "mis"
        return uit

    def verplaats_veel(self, werk, klaar, stop):
        """werk: [(van, naar, grootte)]. klaar(i) na elke gelukte; werkt als verplaats(), maar 100 per keer."""
        for s in range(0, len(werk), RIJ_N):
            if stop.is_set():
                return
            deel = [(i, *w) for i, w in enumerate(werk)][s:s + RIJ_N]
            self._meld(self._verplaats_rij(deel), [(i, a.rsplit("/", 1)[-1]) for i, a, _, _ in deel], klaar)

    def verwijder_veel(self, werk, klaar, stop):
        """werk: [(pad, grootte)]. Alleen bestanden die de laptop kent (zie verwijder) en die nog precies zo groot zijn."""
        for s in range(0, len(werk), RIJ_N):
            if stop.is_set():
                return
            deel = [(i, *w) for i, w in enumerate(werk)][s:s + RIJ_N]
            er = self._script([self._meet([p for _, p, _ in deel])])["groottes"]
            uit = {i: "anders" for i, p, g in deel if p in er and er[p] != g}
            weg = [shlex.quote(p) for _, p, g in deel if er.get(p) == g]
            # ook van wat er volgens de meting niet meer was: echt kijken of hij weg is
            uit.update(self._script((["rm -f -- " + " ".join(weg) + " 2>/dev/null </dev/null"] if weg else []) +
                                    [self._regel("w", i, p) for i, p, _ in deel if i not in uit]))
            self._meld(uit, [(i, p.rsplit("/", 1)[-1]) for i, p, _ in deel], klaar)

    def groottes(self, paden):
        """{pad: grootte} voor veel bestanden tegelijk; -1 = staat er niet."""
        uit = {}
        for s in range(0, len(paden), 500):
            er = self._script([self._meet(paden[s:s + 500])])["groottes"]
            uit.update({p: er.get(p, -1) for p in paden[s:s + 500]})
        return uit

    def vingers(self, paden):
        """{pad: (md5 van de eerste 8 KB, md5 van de laatste 8 KB)}; zie kern/zelfde.py."""
        uit = {}
        for s in range(0, len(paden), RIJ_N):
            deel = paden[s:s + RIJ_N]
            r = self._script([self._regel("k", i, p) for i, p in enumerate(deel)])
            for i, p in enumerate(deel):
                m = re.findall(r"[0-9a-f]{32}", r.get(i, ""))
                if len(m) == 2:
                    uit[p] = tuple(m)
        return uit

    @staticmethod
    def _bundels(werk):
        """werk: [(nr, pad, grootte)] in stukken die in één opdracht passen. Nooit twee keer dezelfde naam in één bundel:
        op de tijdelijke plek staan ze naast elkaar."""
        nu, namen, bytes_, tekens = [], set(), 0, 0
        for nr, pad, g in werk:
            naam = re.split(r"[\\/]", pad)[-1].lower()
            if nu and (len(nu) >= BUNDEL_N or bytes_ + g > BUNDEL_BYTES or tekens + len(pad) > BUNDEL_TEKENS or naam in namen):
                yield nu
                nu, namen, bytes_, tekens = [], set(), 0, 0
            nu.append((nr, pad, g)); namen.add(naam)
            bytes_ += g; tekens += len(pad) + 3
        if nu:
            yield nu

    def zetten_veel(self, werk, klaar, stop):
        """werk: [(bestand op laptop, plek op telefoon)]. Een bundel gaat eerst naar een verborgen tijdelijke map en krijgt pas zijn
        echte naam als de grootte klopt. Wat in de bundel niet lukte gaat daarna los, met zetten()."""
        tijd = self._tijdelijk
        self._script([f"rm -rf -- {shlex.quote(tijd)}", f"mkdir -p {shlex.quote(tijd)}", f": > {shlex.quote(tijd + '/.nomedia')}"])
        try:
            for deel in self._bundels([(i, src, os.path.getsize(src)) for i, (src, _) in enumerate(werk)]):
                if stop.is_set():
                    return
                n = sum(g for _, _, g in deel)
                self._run(["push", "-Z", *(p for _, p, _ in deel), tijd + "/"], timeout=60 + n // 500_000, stop=stop)
                uit = self._verplaats_rij([(i, f"{tijd}/{os.path.basename(p)}", werk[i][1], g) for i, p, g in deel])
                for i, p, g in deel:
                    if uit.get(i) != "ok":
                        if stop.is_set():
                            continue
                        self.zetten(p, werk[i][1])
                    klaar(i)
        finally:
            try:
                self.shell(f"rm -rf -- {shlex.quote(tijd)}")
            except TelefoonFout:
                pass                                       # kabel eruit: de volgende keer opgeruimd

    def ophalen_veel(self, werk, naar, klaar, stop, tijdelijk):
        """werk: [(pad op telefoon, grootte)]; naar(i) geeft de plek op de laptop; klaar(i, plek) na elke gelukte.
        Zelfde veiligheid als ophalen(): eerst naar `tijdelijk`, pas bij de juiste grootte naar de echte plek."""
        shutil.rmtree(tijdelijk, ignore_errors=True)       # alleen eigen restjes van een onderbroken keer
        os.makedirs(tijdelijk, exist_ok=True)
        try:
            for deel in self._bundels([(i, p, g) for i, (p, g) in enumerate(werk)]):
                if stop.is_set():
                    return
                goed = [d for d in deel if not re.search(r'[<>:"|?*\\]|[. ]$', d[1].rsplit("/", 1)[-1])]     # namen die Windows niet kan
                if goed:
                    self._run(["pull", "-a", "-Z", *(p for _, p, _ in goed), tijdelijk], timeout=60 + sum(g for *_, g in goed) // 500_000, stop=stop)
                for i, p, g in deel:
                    t = os.path.join(tijdelijk, p.rsplit("/", 1)[-1])
                    heel = os.path.isfile(t) and os.path.getsize(t) == g
                    if not heel and stop.is_set():
                        continue
                    dst = naar(i)
                    if heel and self._schuif(t, dst):
                        klaar(i, dst)
                    else:
                        self.ophalen(p, dst, g)
                        klaar(i, dst)
        finally:
            shutil.rmtree(tijdelijk, ignore_errors=True)

    @staticmethod
    def _schuif(t, dst):
        """Hernoemen binnen dezelfde schijf; nooit over iets heen. False = doe het maar los."""
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.exists(dst):
            raise FileExistsError(dst)
        try:
            os.rename(t, dst)
            return True
        except OSError:
            return False                                   # andere schijf

    def media_bijwerken(self):
        """Galerij en andere apps laten zien wat er verplaatst of bijgekomen is. Mislukken is niet erg: Android doet het later zelf."""
        try:
            self._run(["shell", "content call --uri content://media --method scan_volume --arg external_primary"], timeout=180)
        except TelefoonFout:
            pass

    def grootte(self, pad):
        out = self.shell(f"stat -c %s {shlex.quote(pad)} 2>/dev/null").strip()
        return int(out) if out.isdigit() else -1

    def vrij_gb(self):
        out = self.shell(f"df -k {shlex.quote(self.root)}")
        for l in out.splitlines()[1:]:
            delen = l.split()
            if len(delen) >= 4 and delen[3].isdigit():
                return round(int(delen[3]) / 1024 / 1024, 1)
        return None
