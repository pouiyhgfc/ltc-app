"""Fotobeheer (prototype). Start: python app.py [--config config.json] [--demo] [--geen-browser]
Alleen bereikbaar vanaf deze laptop (127.0.0.1)."""
import argparse, contextlib, hashlib, json, mimetypes, os, re, sys, threading, time, webbrowser
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from kern.config import laad_config
from kern.telefoon import Telefoon
from kern.taken import Taakbeheer, Bezig, Verouderd, BEZIG
from kern import metadata, sensoren, trips as tripsmod, twijfel, datumcheck, bibliotheek, media, herstart, quarantaine, kijken, bewerken, render, zoeken, beeld, nieuwe_versie, snapdatums, dubbelen
from kern.bestanden import ACTIE, SLOT, lees_json
from acties.alle import alle_acties

STATIC = os.path.join(HIER, "static")
mimetypes.add_type("font/woff2", ".woff2")                   # 23 dec: Windows kent deze types niet altijd
mimetypes.add_type("image/svg+xml", ".svg")


class Ctx:
    def __init__(self, cfg):
        self.cfg = cfg
        self.telefoon = Telefoon(cfg)
        self.log = os.path.join(cfg["werkmap"], "verplaatsingen.tsv")
        self.trips_pad = cfg.get("trips") or os.path.join(os.path.dirname(cfg["_pad"]), "trips.json")

    def trips(self):
        return tripsmod.laad(self.trips_pad)

    def sorteer_trips(self):
        """Trips waar Sorteren nieuwe foto's in zet: je eigen lijst (16 dec, ook bij indeling 'jaar')."""
        return self.trips()

    def tijdzone_trips(self):
        """Tijdzone voor foto's zonder GPS (16 dec): het oude voorstel; je eigen trips hebben geen tijdzone.
        Zonder voorstel-bestand: terugval op de eigen lijst."""
        v = os.path.join(os.path.dirname(self.trips_pad), tripsmod.VOORSTEL)
        return tripsmod.vul_tijdzone(tripsmod.laad(v) if os.path.exists(v) else self.trips())

    def binnen(self, pad):
        """Mag de app dit pad aanraken? Alleen binnen de eigen mappen."""
        p = os.path.normcase(os.path.realpath(pad))
        for k in ("bibliotheek", "import", "twijfel", "quarantaine"):
            r = os.path.normcase(os.path.realpath(self.cfg[k]))
            if p == r or p.startswith(r + os.sep):
                return True
        return False


class App:
    def __init__(self, cfg, kijken=False):
        self.ctx = Ctx(cfg)
        self.acties = alle_acties()
        self.taken = Taakbeheer(self.ctx, self.acties, herstel=not kijken)
        self.herstart = False                            # True: na het sluiten stopt het proces met herstart.CODE
        self.meta_plan = None                            # laatste proef van 'Gegevens aanpassen'
        self.opwarm_stop = None                          # Event: stopt het opwarmen op de achtergrond
        self.sluit = None                                # stopt server of venster; gezet door wie de app start
        self.kijken = kijken                             # 18 dec: kijkstand 'LTC Foto's' (alleen kijken)


def _eis_rustig(app):
    t = app.taken.status() or {}
    if t.get("fase") in BEZIG:
        raise Bezig(f"Er loopt nog een actie ({t.get('titel')}). Wacht tot die klaar is.")
    if not ACTIE.vrij(app.ctx.cfg):                           # 30 dec: ook als hij in het andere venster loopt
        raise Bezig("De LTC-app is nog bezig met je foto's. Wacht tot die klaar is.")


def _mappen(ctx):
    bib = ctx.cfg["bibliotheek"]
    uit = [t["map"] for t in sorted(ctx.sorteer_trips(), key=lambda t: t["van"], reverse=True)]   # indeling jaar: alleen echte mappen
    if os.path.isdir(bib):
        uit += sorted([x for x in os.listdir(bib) if os.path.isdir(os.path.join(bib, x))], reverse=True)
    return uit


_THUMB_SEM = threading.BoundedSemaphore(2)             # miniaturen maken: hooguit 2 tegelijk (18 dec: 3 = laptop te heet)
_LAATST_GEVRAAGD = [0.0]                                  # wanneer het scherm voor het laatst een miniatuur vroeg
RUST_NA_VRAAG = 15                                        # opwarmen wacht zolang je de laatste 15 s aan het kijken/scrollen was
MIN_PAUZE = 0.3                                           # opwarmen: pauze na elk beeld, minstens zo lang als het maken duurde


def _thumb_pad(cfg, pad, groot=False):
    d = os.path.join(cfg["werkmap"], "thumbs")
    st = os.stat(pad)
    maat = 1600 if groot else 320
    naam = lambda wat: os.path.join(d, hashlib.sha1(f"{wat}|{st.st_size}|{st.st_mtime}|{maat}".encode()).hexdigest() + ".jpg")
    t, oud = naam(os.path.basename(pad).lower()), naam(pad)    # 30 dec: zonder de map erin; verplaatsen kost dan geen nieuwe miniatuur
    if os.path.exists(oud) and not os.path.exists(t):         # van vóór 30 dec: hernoemen in plaats van opnieuw maken
        with contextlib.suppress(OSError):
            os.replace(oud, t)
    return d, maat, t


def _bouw_thumb(pad, d, maat, t, threads=2):
    from PIL import Image, ImageDraw, ImageOps
    Image.MAX_IMAGE_PIXELS = 400_000_000                     # 108-200 MP telefoonfoto's zijn echt, geen aanval
    video = os.path.splitext(pad)[1].lower() in media.VIDEO
    im = videobeeld(pad, maat=maat, threads=threads) if video else None
    try:
        if im is None and not video:
            with Image.open(pad) as bron:
                bron.draft("RGB", (maat, maat))                    # JPEG: direct verkleind inlezen (veel sneller)
                im = ImageOps.exif_transpose(bron).convert("RGB")  # staand blijft staand
        if im is None:
            raise ValueError("geen beeld")
        im.thumbnail((maat, maat))
    except Exception:
        im = None
    if im is None:                                               # geen beeld: donker vlak, NIET bewaren
        im = Image.new("RGB", (320, 240), (40, 38, 36))          # (anders blijft het donker, ook als het later wel lukt,
        t = os.path.join(d, "_mislukt.jpg")                     #  bv. na een codec-installatie; 15 dec)
    if video:                                                    # speelknopje zodat je ziet dat het een video is
        w, h = im.size; r = max(14, min(w, h) // 9); cx, cy = w // 2, h // 2
        dr = ImageDraw.Draw(im, "RGBA"); dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(0, 0, 0, 140))
        dr.polygon([(cx - r * .35, cy - r * .5), (cx - r * .35, cy + r * .5), (cx + r * .55, cy)], fill=(255, 255, 255, 230))
    tmp = f"{t}.{threading.get_ident()}.tmp"                     # atomair: een tweede lezer ziet nooit een half bestand
    im.save(tmp, format="JPEG", quality=80)
    os.replace(tmp, t)
    return t


def _maak_thumb(cfg, pad, groot=False, achtergrond=False):
    d, maat, t = _thumb_pad(cfg, pad, groot)
    os.makedirs(d, exist_ok=True)
    if not achtergrond:
        _LAATST_GEVRAAGD[0] = time.time()
    if not os.path.exists(t):
        with _THUMB_SEM:                                         # alleen het maken wacht; lezen uit de cache nooit
            if not os.path.exists(t):
                t = _bouw_thumb(pad, d, maat, t, threads=1 if achtergrond else 2)
    return t


def _zachte_thread():
    """Windows: opwarmthread op laagste prioriteit, zodat alles wat jij doet voorgaat (elders: niets)."""
    try:
        import ctypes
        k = ctypes.windll.kernel32
        k.SetThreadPriority(k.GetCurrentThread(), -15)          # THREAD_PRIORITY_IDLE
    except Exception:
        pass


def thumbs_opwarmen(cfg, stop, wacht_als=lambda: False):
    """Kleine miniaturen (320) voor de hele bibliotheek, nieuwste jaar eerst, één tegelijk, bestaande overslaan.
    Geeft het aantal nieuw gemaakte miniaturen terug."""
    import time
    bib = cfg["bibliotheek"]
    if not os.path.isdir(bib):
        return 0
    paden = []
    for dd, dirs, fs in os.walk(bib):
        dirs[:] = sorted((x for x in dirs if not x.startswith(".")), reverse=True)
        paden += [os.path.join(dd, f) for f in sorted(fs) if media.is_media(f)]
    paden.sort(key=lambda p: os.path.relpath(p, bib), reverse=True)
    n = 0
    for p in paden:
        while wacht_als() or time.time() - _LAATST_GEVRAAGD[0] < RUST_NA_VRAAG:   # jij gaat voor
            if stop.is_set():
                return n
            time.sleep(min(1, RUST_NA_VRAAG / 4))
        if stop.is_set():
            return n
        try:
            if os.path.exists(_thumb_pad(cfg, p)[2]):
                continue
            t0 = time.time()
            _maak_thumb(cfg, p, achtergrond=True)
            n += 1
            time.sleep(max(MIN_PAUZE, time.time() - t0))         # hooguit ~half een kern: laptop blijft koel
        except Exception:
            pass                                                 # één kapot bestand mag het opwarmen niet stoppen
    return n


def _opwarmen(app, stop):
    """Achtergrondthread bij app-start: eerst metadata, dan miniaturen; pauzeert zolang er een actie loopt."""
    import time
    from kern import metacache
    cfg = app.ctx.cfg

    def bezig():
        return (app.taken.status() or {}).get("fase") in BEZIG
    t0 = time.time()
    _zachte_thread()
    try:
        print("Opwarmen: start (metadata en miniaturen)")
        a = metacache.opwarmen(cfg, stop, bezig)
        try:
            zoeken.bijwerken(cfg, app.ctx.tijdzone_trips(), stop, bezig)   # stippen in de kalender
        except Exception as e:                                   # kapot zoekbestand: LTC Foto's zet het opzij; miniaturen gaan door
            print(f"Opwarmen: zoekbestand overgeslagen ({type(e).__name__}: {e})")
        b = thumbs_opwarmen(cfg, stop, bezig)
        print(f"Opwarmen: klaar, {a} bestanden gelezen, {b} nieuwe miniaturen, {time.time() - t0:.0f} s"
              + (" (gestopt)" if stop.is_set() else ""))
    except Exception as e:                                       # de cache is een versnelling: nooit een probleem
        print(f"Opwarmen: gestopt door fout ({type(e).__name__}: {e})")


def _zoeken_bijwerken(app, stop):
    _zachte_thread()
    zoeken.achtergrond(app.ctx.cfg, app.ctx.tijdzone_trips, stop, lambda: time.time() - _LAATST_GEVRAAGD[0] < 3)
    zoeken.bekijken(app.ctx.cfg, app.ctx.tijdzone_trips, stop, lambda: time.time() - _LAATST_GEVRAAGD[0] < 3)


def maak_handler(app):
    ctx = app.ctx

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def handle(self):
            try:
                super().handle()
            except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                pass                                     # browser laadde opnieuw of navigeerde weg (WinError 10053): geen fout

        def _json(self, data, code=200):
            b = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def _bestand(self, pad, ctype=None, cache=False):
            if not os.path.isfile(pad):
                return self._json({"fout": "niet gevonden"}, 404)
            merk = f'"{os.path.basename(pad)}"'                 # miniatuur: de naam zegt al welke versie het is
            if cache == "merk" and self.headers.get("If-None-Match") == merk:
                self.send_response(304)
                self.send_header("ETag", merk)
                self.send_header("Cache-Control", "private, max-age=20")
                self.end_headers()
                return
            b = open(pad, "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", ctype or mimetypes.guess_type(pad)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(len(b)))
            if cache:                                    # 19 dec: venster mag miniaturen even bewaren (sneller terugbladeren)
                self.send_header("Cache-Control", f"private, max-age={20 if cache == 'merk' else 3600}")
                if cache == "merk":                      # 30 dec: na 20 s even vragen of hij nog klopt; de andere app kan de foto bewerkt hebben
                    self.send_header("ETag", merk)
            self.end_headers()
            self.wfile.write(b)

        def _pagina(self, naam):
            """28 dec: iconen in de pagina zelf. Als los bestand haalde het venster ze bij elk nieuw icoon opnieuw op en was het zolang leeg."""
            html, iconen = (open(os.path.join(STATIC, n), encoding="utf-8").read() for n in (naam, "iconen.svg"))
            iconen = iconen.replace("<svg ", '<svg width="0" height="0" style="position:absolute" aria-hidden="true" ', 1)
            b = html.replace("</body>", iconen + "</body>", 1).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def _stream(self, pad, ctype):
            """18 dec (kijkstand): bestand in blokken sturen, met Range zodat je in video's kunt doorspoelen."""
            n = os.path.getsize(pad)
            van, tot, code = 0, n - 1, 200
            m = re.match(r"bytes=(\d*)-(\d*)$", (self.headers.get("Range") or "").strip())
            if m and (m.group(1) or m.group(2)):
                if m.group(1):
                    van = int(m.group(1)); tot = min(int(m.group(2)), n - 1) if m.group(2) else n - 1
                else:
                    van = max(0, n - int(m.group(2)))
                if van >= n or van > tot:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{n}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                code = 206
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "private, max-age=3600")
            self.send_header("Content-Length", str(tot - van + 1))
            if code == 206:
                self.send_header("Content-Range", f"bytes {van}-{tot}/{n}")
            self.end_headers()
            while van <= tot:                                # 22 dec: per blok openen; een wachtende videospeler houdt het
                with open(pad, "rb") as f:                   # bestand anders vast en dan kan Windows het niet vervangen
                    if os.fstat(f.fileno()).st_size != n:
                        break                                # ondertussen vervangen: nooit twee versies door elkaar sturen
                    f.seek(van)
                    b = f.read(min(1 << 20, tot - van + 1))
                if not b:
                    break
                self.wfile.write(b)
                van += len(b)
            if van <= tot:
                self.close_connection = True

        def _kijk_get(self, p, q):
            if p == "/api/kijk/bewerk/stand":
                return self._json(bewerken.stand())
            if p == "/api/kijk/auto/stand":
                return self._json(bewerken.groep_stand(ctx.cfg))
            pad = kijken.in_bib(ctx.cfg, bewerken.volg(q.get("pad", [""])[0]))
            if p.startswith("/api/kijk/bewerk/"):
                return self._bewerk(self._bewerk_get, p, pad, q)
            if q.get("bewerk"):                              # bewerkmodus: het originele bestand (al gecontroleerd via pad)
                pad = bewerken.bron_pad(ctx.cfg, pad)
            if p == "/api/kijk/bestand":
                return self._stream(*kijken.bron(ctx.cfg, pad))
            if p == "/api/kijk/video":
                return self._json({"codec": kijken.codec(pad), "omzet": kijken.omzet_status(ctx.cfg, pad)})
            return self._json({"fout": "onbekend adres"}, 404)

        def _kijk_post(self, p, body):
            if p == "/api/kijk/auto/vooraf":                 # 27 dec: Auto op veel foto's
                return self._json(bewerken.groep_vooraf(ctx.cfg, body.get("paden")))
            if p in ("/api/kijk/auto/start", "/api/kijk/auto/stop"):
                if p.endswith("start"):
                    _eis_rustig(app)
                try:
                    return self._json({"id": bewerken.groep_start(ctx.cfg, body.get("werk"), ctx.log) if p.endswith("start") else bewerken.groep_stop()})
                except ValueError as e:                      # melding voor op het scherm
                    return self._json({"fout": str(e)}, 400)
            if p == "/api/kijk/zonder_datum":                # 26 dec: icoontjes in de editor (alleen lezen)
                return self._json({"paden": kijken.zonder_datum(ctx.cfg, body.get("paden"))})
            pad = kijken.in_bib(ctx.cfg, bewerken.volg(body.get("pad") or ""))
            if p.startswith("/api/kijk/bewerk/"):
                return self._bewerk(self._bewerk_post, p, pad, body)
            if body.get("bewerk"):
                pad = bewerken.bron_pad(ctx.cfg, pad)
            if p == "/api/kijk/omzetten":
                return self._json({"omzet": kijken.start_omzetten(ctx.cfg, pad)})
            if p == "/api/kijk/verkenner":
                if sys.platform != "win32":
                    return self._json({"ok": False})
                import subprocess
                subprocess.Popen(["explorer", "/select,", pad])
                return self._json({"ok": True})
            return self._json({"fout": "onbekend adres"}, 404)

        def _bewerk(self, f, *a):
            try:
                return f(*a)
            except (ValueError, RuntimeError) as e:          # melding voor op het scherm (403 is alleen: buiten de bibliotheek)
                return self._json({"fout": str(e)}, 400)

        def _bewerk_get(self, p, pad, q):
            if p == "/api/kijk/bewerk/recept":
                return self._json(bewerken.huidig(ctx.cfg, pad))
            if p == "/api/kijk/bewerk/bron":
                if bewerken._eis(pad) == "foto":
                    return self._bestand(bewerken.bron_jpeg(ctx.cfg, pad), "image/jpeg")
                return self._stream(*kijken.bron(ctx.cfg, bewerken.bron_pad(ctx.cfg, pad)))
            if p == "/api/kijk/bewerk/knip":
                return self._json({"t": render.knippunt(bewerken.bron_pad(ctx.cfg, pad), float(q.get("t", ["0"])[0]))})
            return self._json({"fout": "onbekend adres"}, 404)

        def _bewerk_post(self, p, pad, body):
            if p == "/api/kijk/bewerk/opslaan":
                bewerken.zet_in_rij(ctx.cfg, pad, body.get("recept"), ctx.log, naam=body["pad"], nr=body.get("nr"))
                return self._json({"ok": True})
            if p == "/api/kijk/bewerk/concept":              # tussenstand: alleen gebruikt als het venster dichtgaat
                bewerken.concept(ctx.cfg, pad, body.get("recept"), ctx.log, body.get("nr"))
                return self._json({"ok": True})
            if p == "/api/kijk/bewerk/herstel":
                uit = bewerken.herstel(ctx.cfg, bewerken.vrij(pad), ctx.log)["pad"]
                return self._json({"pad": os.path.join(os.path.dirname(body["pad"]), os.path.basename(uit))})
            if p == "/api/kijk/bewerk/frame":
                return self._json(bewerken.frame(ctx.cfg, pad, body.get("t"), ctx.log, ctx.tijdzone_trips()))
            return self._json({"fout": "onbekend adres"}, 404)

        def _host_ok(self):
            h = (self.headers.get("Host") or "").split(":")[0]
            return h in ("127.0.0.1", "localhost")

        def do_GET(self):
            if not self._host_ok():
                return self._json({"fout": "alleen lokaal"}, 403)
            u = urlparse(self.path)
            p, q = u.path, parse_qs(u.query)
            try:
                if p.startswith("/api/kijk/"):
                    try:
                        return self._kijk_get(p, q)
                    except ValueError:
                        return self._json({"fout": "geen toegang"}, 403)
                if p in ("/", "/index.html"):
                    return self._pagina("kijken.html" if app.kijken else "index.html")
                if p.startswith("/static/"):
                    naam = os.path.basename(p)
                    return self._bestand(os.path.join(STATIC, naam), cache=naam.endswith(".woff2"))
                if p == "/api/status":
                    l = sensoren.lampjes(ctx)
                    return self._json({"lampjes": l, "volgende": sensoren.volgende_stap(l, sensoren.net_opgehaald(ctx)), "taak": app.taken.status()})
                if p == "/api/versie":                      # 25 dec: is er een nieuwere uitgave?
                    return self._json(nieuwe_versie.kijk(HIER, ctx.cfg["werkmap"]))
                if p == "/api/snapdatums":                 # 25 dec: welke datums aanvragen in Snapchat
                    waar = "bibliotheek" if q.get("waar", [""])[0] == "bibliotheek" else "import"
                    return self._json(snapdatums.overzicht(ctx.cfg, ctx.tijdzone_trips(), waar))
                if p == "/api/overzicht":
                    from kern.overzicht import overzicht
                    t = app.taken.status() or {}
                    return self._json(overzicht(ctx, f"{t.get('id')}:{t.get('fase')}"))
                if p == "/api/zoek":                        # 23 dec: zoeken in de hele bibliotheek (alleen lezen)
                    return self._json(zoeken.zoek(ctx.cfg, ctx.tijdzone_trips(), q.get("q", [""])[0][:200], ruim="ruim" in q, volgorde=q.get("volgorde", [None])[0]))
                if p == "/api/zoek/over":                   # plaats en toestel voor het infopaneel
                    return self._json(zoeken.over(ctx.cfg, ctx.tijdzone_trips(), q.get("pad", [""])[0]))
                if p == "/api/zoek/begin":
                    return self._json(zoeken.begin(ctx.cfg, ctx.tijdzone_trips()))
                if p == "/api/bib/boom":
                    return self._json(bibliotheek.boom(ctx.cfg["bibliotheek"]))
                if p == "/api/bib/map":
                    return self._json(bibliotheek.inhoud(ctx.cfg, q.get("rel", [""])[0], ctx.tijdzone_trips()))
                if p == "/api/acties":
                    return self._json([{"naam": a.naam, "titel": a.titel, "uitleg": a.uitleg, "telefoon": a.nodig_telefoon, "meteen": a.meteen, "terug": a.terug}
                                       for a in app.acties.values()])
                if p.startswith("/api/vereisten/"):
                    return self._json(app.acties[p.rsplit("/", 1)[1]].vereisten(ctx))
                if p == "/api/taak":
                    return self._json(app.taken.status())
                if p == "/api/datums":
                    return self._json(lees_json(os.path.join(ctx.cfg["werkmap"], "datumcheck.json"), {"items": [], "samenvatting": {}}))
                if p == "/api/twijfel":
                    return self._json(twijfel.lijst(ctx.cfg, ctx.sorteer_trips(), ctx.tijdzone_trips()))
                if p == "/api/trips":                       # 16 dec: overzicht voor het Trips-scherm
                    tripsmod.verhuisd(ctx.trips_pad, ctx.cfg["bibliotheek"])
                    return self._json(tripsmod.overzicht(ctx.trips_pad, ctx.cfg["bibliotheek"]))
                if p == "/api/dubbelen":                    # 30 dec: dubbele foto's in de bibliotheek
                    return self._json(dubbelen.uitkomst())
                if p == "/api/bib/dagen":                   # 30 dec: stippen in de kalender
                    return self._json(zoeken.dagen(ctx.cfg, ctx.tijdzone_trips()))
                if p.startswith("/api/terug/"):
                    return self._json(bibliotheek.laatste_actie(ctx.cfg, p.rsplit("/", 1)[1]))
                if p == "/api/bib/stand":                   # 30 dec: verandert zodra een van de twee apps iets verplaatst of bewerkt
                    return self._json(bibliotheek.stand(ctx.cfg))
                if p == "/api/bib/plaatsen":                # 19 dec: suggesties voor plaats en land
                    from kern import plaatsen
                    return self._json(plaatsen.bekend(ctx.cfg, ctx.trips()))
                if p == "/api/bib/plaatsen/zoek":
                    from kern import plaatsen
                    return self._json(plaatsen.zoek(ctx.cfg, q.get("q", [""])[0], trips=ctx.trips(), land=q.get("land", [""])[0]))
                if p == "/api/bib/plaatsen/check":
                    from kern import plaatsen
                    return self._json(plaatsen.herken(ctx.cfg, q.get("plaats", [""])[0], q.get("land", [""])[0], ctx.trips()))
                if p == "/api/bib/plaatsen/bij":
                    from kern import plaatsen
                    return self._json(plaatsen.bij_gps(float(q["lat"][0]), float(q["lon"][0])))
                if p == "/api/mappen":
                    return self._json(_mappen(ctx))
                if p == "/api/synclog":                     # 17 dec: laatst opgehaald / laatst naar telefoon
                    from kern import synclog
                    return self._json(synclog.laatste(ctx.cfg["werkmap"]))
                if p == "/api/logboek":
                    return self._json(app.taken.logboek())
                if p == "/api/quarantaine":
                    return self._json(quarantaine.overzicht(ctx.cfg))
                if p == "/api/thumb":
                    pad = q.get("pad", [""])[0]
                    if not pad or not ctx.binnen(pad) or not os.path.isfile(pad):
                        return self._json({"fout": "geen toegang"}, 403)
                    return self._bestand(_maak_thumb(ctx.cfg, pad, groot="groot" in q), "image/jpeg", cache="merk")
                return self._json({"fout": "onbekend adres"}, 404)
            except Exception as e:
                return self._json({"fout": f"{type(e).__name__}: {e}"}, 500)

        def do_POST(self):
            if not self._host_ok() or self.headers.get("X-Fotobeheer") != "1":
                return self._json({"fout": "geweigerd"}, 403)
            p = urlparse(self.path).path
            zoeken.verouderd(ctx.cfg)                      # er kan iets verplaatst of weggegooid worden: straks opnieuw kijken
            try:
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}") if n else {}
                if p.startswith("/api/kijk/"):
                    try:
                        return self._kijk_post(p, body)
                    except ValueError:
                        return self._json({"fout": "geen toegang"}, 403)
                if app.kijken and p not in KIJK_MAG:       # 19 dec: in LTC Foto's alleen weggooien en Ctrl+Z
                    return self._json({"fout": "alleen kijken"}, 403)
                if p == "/api/versie/installeer":
                    _eis_rustig(app)
                    nieuwe_versie.installeer(HIER, ctx.cfg["werkmap"], "fotos" if app.kijken else "app", app.sluit)
                    return self._json({"ok": True})
                if p == "/api/zoek/pauze":                  # inlezen voor zoeken op beeld even stil of verder
                    beeld.pauzeer(bool(body.get("aan")))
                    return self._json({"beeld": beeld.stand(ctx.cfg)})
                if p.startswith("/api/proef/"):
                    return self._json({"id": app.taken.start_proef(p.rsplit("/", 1)[1], bool(body.get("door")))})
                if p == "/api/uitvoeren":
                    app.taken.start_uitvoeren(body.get("plan_id"), bool(body.get("bevestigd")))
                    return self._json({"ok": True})
                if p == "/api/herstart":
                    _eis_rustig(app)
                    if not herstart.is_kind() or not app.sluit:
                        raise ValueError("Herstarten kan alleen als de app via een start-bat of de snelkoppeling is gestart.")
                    app.herstart = True
                    threading.Timer(0.3, app.sluit).start()          # eerst dit antwoord versturen, dan sluiten
                    return self._json({"ok": True})
                if p == "/api/stop":
                    app.taken.stop()
                    return self._json({"ok": True})
                if p == "/api/toewijzen":
                    paden = body.get("bestanden", [])
                    if not all(ctx.binnen(x) for x in paden):
                        return self._json({"fout": "pad buiten de fotomappen"}, 400)
                    _eis_rustig(app)
                    with SLOT(ctx.cfg):
                        gedaan, fouten = datumcheck.toewijzen(ctx.cfg, ctx.trips(), paden, body.get("trip"), body.get("datum_modus", "behoud"),
                                                              ctx.log, ctx.tijdzone_trips())
                    datumcheck.werk_lijst_bij(ctx.cfg["werkmap"], [x for x in paden if x not in fouten])
                    return self._json({"gedaan": len(gedaan), "fouten": list(fouten.values())})
                if p == "/api/twijfel":
                    dst = twijfel.besluit(ctx.cfg, body["naam"], body["keuze"], body.get("map"), ctx.log)
                    return self._json({"naar": dst})
                if p == "/api/trips":                       # alleen de lijst; verplaatsen gaat via de actie 'trips'
                    return self._json({"ok": True, "trips": tripsmod.bewaar_lijst(ctx.trips_pad, body, ctx.cfg["bibliotheek"])})
                if p == "/api/dubbelen/zoek":
                    dubbelen.start(ctx.cfg, ctx.tijdzone_trips())
                    return self._json({"ok": True})
                if p == "/api/dubbelen/weg":                 # naar de quarantaine; Terugzetten = zelfde als Ctrl+Z
                    _eis_rustig(app)
                    dubbelen.controleer_weg(body.get("paden", []))
                    return self._json(bibliotheek.weggooien(ctx.cfg, [bewerken.vrij(x) for x in body["paden"]], ctx.log))
                eigen = p == "/api/bib/ongedaan" and not body.get("groep") and not bewerken.groep_vooraan()
                wachtte = bewerken.voor_ongedaan() if eigen else None   # 22 dec: nog niet opgeslagen bewerking vervalt gewoon, ook tijdens een actie
                if wachtte:
                    return self._json({"teruggezet": 0, "overgeslagen": 0, "geannuleerd": wachtte})
                if p.startswith("/api/bib/"):        # niet schuiven terwijl een actie dezelfde bestanden gebruikt
                    _eis_rustig(app)
                    tripsmod.verhuisd(ctx.trips_pad, ctx.cfg["bibliotheek"])   # 2 jan: oude tripmap al weg? Dan mag die naam opnieuw gebruikt worden
                if p == "/api/bib/verplaats":
                    nieuw, paden = body.get("nieuw"), [bewerken.vrij(x) for x in body.get("paden", [])]
                    doel = bibliotheek.nieuwe_map(ctx.cfg, nieuw.get("ouder"), nieuw.get("naam")) if nieuw else body.get("doel")
                    return self._json({**bibliotheek.verplaats(ctx.cfg, paden, doel, ctx.log), "map": doel})
                if p == "/api/bib/weggooien":              # 17 dec: Delete -> quarantaine (Ctrl+Z = ongedaan)
                    return self._json(bibliotheek.weggooien(ctx.cfg, [bewerken.vrij(x) for x in body.get("paden", [])], ctx.log))
                if p == "/api/bib/ongedaan":
                    if str(body.get("groep") or "").startswith("actie-"):      # 31 dec: knop Terugdraaien bij Sorteren en Trips
                        return self._json(bibliotheek.ongedaan(ctx.cfg, ctx.log, body["groep"]))
                    groep = body.get("groep") or None         # 27 dec: een hele Auto-groep in één keer
                    if groep or bewerken.groep_vooraan():
                        groep = bewerken.groep_stop() if not groep else (bewerken.groep_stop(), groep)[1]
                        return self._json(bibliotheek.ongedaan(ctx.cfg, ctx.log, groep))
                    return self._json(bibliotheek.ongedaan(ctx.cfg, ctx.log, stap=body.get("stap")))
                if p == "/api/bib/metadata/huidig":         # 19 dec: wat er nu in zit, voor het paneel
                    return self._json(metadata.huidig(ctx.cfg, ctx.tijdzone_trips(), body.get("paden", [])))
                if p == "/api/bib/metadata/proef":          # 17 dec: gegevens aanpassen, eerst proef
                    app.meta_plan = None
                    app.meta_plan = metadata.proef(ctx.cfg, ctx.tijdzone_trips(), body.get("paden", []), body.get("datum") or None,
                                                   body.get("tijd") or None, body.get("plek") or None, body.get("plaats", ""), body.get("land", ""), body.get("land_nu", ""))
                    return self._json(app.meta_plan)
                if p == "/api/bib/metadata/uitvoeren":
                    if not app.meta_plan:
                        return self._json({"fout": "Doe eerst een proef"}, 400)
                    plan, app.meta_plan = app.meta_plan, None
                    return self._json(metadata.uitvoeren(ctx.cfg, plan, ctx.log))
                if p == "/api/bib/hernoem":
                    return self._json(bibliotheek.hernoem_map(ctx.cfg, body.get("map"), body.get("nieuw"), ctx.log, ctx.trips()))
                if p == "/api/bib/map/weggooien":          # 19 dec: map naar quarantaine (Ctrl+Z = terug)
                    bewerken.vrij_map(ctx.cfg, body.get("map"))
                    return self._json(bibliotheek.map_weggooien(ctx.cfg, body.get("map"), ctx.log, ctx.trips()))
                if p == "/api/bib/samenvoegen":
                    return self._json(bibliotheek.voeg_samen(ctx.cfg, body.get("bron"), body.get("doel"), ctx.log, ctx.trips()))
                if p == "/api/snapdatums/open":
                    return self._json(snapdatums.open_map(ctx.cfg))
                if p == "/api/quarantaine/open":
                    return self._json(quarantaine.open_in_verkenner(ctx.cfg, body.get("rel", "")))
                return self._json({"fout": "onbekend adres"}, 404)
            except Bezig as e:
                return self._json({"fout": str(e)}, 409)
            except (Verouderd, ValueError, FileNotFoundError, KeyError, TypeError) as e:
                return self._json({"fout": str(e)}, 400)
            except Exception as e:
                return self._json({"fout": f"{type(e).__name__}: {e}"}, 500)

    return H


def videobeeld(pad, maat=1600, threads=2):
    """Eén beeld uit een video (na 1 s, of het eerste als hij korter is) via de ffmpeg van imageio-ffmpeg. None als het niet lukt.
    18 dec: ffmpeg schaalt zelf naar `maat` en gebruikt maar `threads` kernen (vroeger: 4K-beeld op alle kernen = hete laptop)."""
    try:
        import io, subprocess, imageio_ffmpeg
        from PIL import Image
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        for ss in ("1", "0"):
            r = subprocess.run([exe, "-v", "error", "-threads", str(threads), "-ss", ss, "-i", pad, "-an", "-sn", "-frames:v", "1",
                                "-vf", f"scale='min({maat},iw)':-2", "-threads", str(threads),
                                "-f", "image2pipe", "-vcodec", "mjpeg", "-q:v", "4", "-"],
                               capture_output=True, timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if r.stdout:
                return Image.open(io.BytesIO(r.stdout)).convert("RGB")
    except Exception:
        pass
    return None


KIJK_MAG = {"/api/versie/installeer", "/api/zoek/pauze", "/api/bib/weggooien", "/api/bib/ongedaan", "/api/bib/map/weggooien", "/api/bib/verplaats"}   # acties die de kijkstand mag (naar quarantaine, terugzetten)


class Server(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"                # 30 dec: op Windows zou dit twee apps stil op hetzelfde adres zetten


def start(cfg, poort=None, browser=True, kijken=False):
    cfg["_app"] = "LTC Foto's" if kijken else "de LTC-app"   # Ctrl+Z weet zo in welke app een stap gedaan is
    app = App(cfg, kijken)
    bewerken.registreer(cfg)                             # 22 dec: Gegevens aanpassen houdt het recept van een bewerkte foto
    poort = poort or cfg["poort"]
    for p in range(poort, poort + 20):
        try:
            srv = Server(("127.0.0.1", p), maak_handler(app))
            break
        except OSError:
            continue
    zoeken.koppel(cfg)                                   # 23 dec: na Gegevens aanpassen leest zoeken die foto opnieuw
    app.opwarm_stop = threading.Event()
    if kijken and not os.environ.get("LTC_GEEN_OPWARMEN"):   # zoekbestand bijwerken; toestel lezen wacht zolang je bladert
        threading.Thread(target=_zoeken_bijwerken, args=(app, app.opwarm_stop), daemon=True, name="zoeken").start()
    if not kijken and not os.environ.get("LTC_GEEN_OPWARMEN"):   # kijkstand: alleen miniaturen op verzoek             # tests zetten dit; ook in --demo wel opwarmen
        threading.Thread(target=_opwarmen, args=(app, app.opwarm_stop), daemon=True, name="opwarmen").start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print(f"Fotobeheer draait op {url}  (stoppen: Ctrl+C)")
    if browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    return app, srv


if __name__ == "__main__":
    if not herstart.is_kind():                           # bewaker: start de app als kind en herstart op verzoek
        sys.exit(herstart.bewaak(os.path.abspath(__file__), sys.argv[1:]))
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(HIER, "config.json"))
    ap.add_argument("--demo", action="store_true", help="oefenomgeving met nepbibliotheek en neptelefoon")
    ap.add_argument("--geen-browser", action="store_true")
    ap.add_argument("--poort", type=int)
    ap.add_argument("--log", help="schrijf alle uitvoer ook naar dit bestand")
    a = ap.parse_args()
    if a.log:
        from kern.uitvoer import kopieer_naar
        kopieer_naar(os.path.join(HIER, a.log))
    if a.demo:
        from demo import maak_demo
        a.config = maak_demo(os.path.join(HIER, "data_demo"))
    cfg = laad_config(a.config)
    from kern import venster
    if venster.al_open(a.poort or cfg["poort"]):         # tweede start: melden in plaats van stil naar een andere poort
        venster.foutvenster(f"De LTC-app draait al op http://127.0.0.1:{a.poort or cfg['poort']}/ .\n\n"
                            "Gebruik die, of klik daar op 'App herstarten'. Helemaal opnieuw: eerst stop-ltc.bat.")
        sys.exit(0)
    app, srv = start(cfg, a.poort, not a.geen_browser)
    app.sluit = srv.shutdown
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("Gestopt.")
    srv.server_close()                                   # poort vrijgeven vóór het nieuwe kind start
    sys.exit(herstart.CODE if app.herstart else 0)
