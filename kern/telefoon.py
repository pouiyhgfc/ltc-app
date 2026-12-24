"""De enige plek die adb aanroept. Altijd met serienummer, tijdslimiet, UTF-8 en volledige paden."""
import os, re, shlex, subprocess, sys, time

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


def vertaal(err):
    for patroon, tekst in MELDINGEN:
        if re.search(patroon, err, re.I):
            return tekst
    return "Onbekende fout van adb: " + err.strip()[:200]


class Telefoon:
    def __init__(self, cfg):
        self.adb = cfg["adb"] if isinstance(cfg["adb"], list) else [cfg["adb"]]
        self.root = cfg.get("telefoon_root", "/storage/emulated/0")
        self._serial = None
        self._namen = {}           # serial -> verkoopnaam (een keer opvragen)
        self._flags = {"creationflags": 0x08000000} if sys.platform == "win32" else {}  # geen zwart venster

    def _run(self, args, timeout=30, serial=True):
        cmd = list(self.adb)
        if serial:
            cmd += ["-s", self._serial or self._zoek_serial()]
        try:
            r = subprocess.run(cmd + args, capture_output=True, timeout=timeout, **self._flags)
        except subprocess.TimeoutExpired:
            raise TelefoonFout("De telefoon reageert te traag (tijdslimiet). Probeer opnieuw.")
        except FileNotFoundError:
            raise TelefoonFout("adb is niet gevonden. Controleer het pad naar adb in config.json.")
        out = r.stdout.decode("utf-8", "replace")
        err = r.stderr.decode("utf-8", "replace")
        return r.returncode, out, err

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
        """adb geeft bij Xiaomi alleen de typecode (25080RABDG); de verkoopnaam staat in een eigenschap."""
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
        waarvan het pad `filter_` bevat. Voor WhatsApp: alleen wat Idries in zijn Galerij heeft laten staan (optie A, 11 dec)."""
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
