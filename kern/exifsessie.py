"""Eén blijvend ExifTool-proces (-stay_open) voor een hele reeks bestanden.
Op Windows kost elke ExifTool-start ongeveer een halve seconde; bij duizenden bestanden scheelt dit minuten.
Protocol (ExifTool-documentatie, -stay_open; zelfde aanpak als PyExifTool, BSD-3, alleen het idee):
argumenten per regel via stdin, afsluiten met -echo4 '{readyN ${status}}' en -executeN. Stdout eindigt met
'{readyN}', stderr met '{readyN <afsluitcode>}'. Leesdraden + wachtrij: zo kan een vastgelopen ExifTool
niets laten hangen (timeout -> proces stoppen, volgende keer een nieuw)."""
import itertools, queue, re, subprocess, sys, threading

_FLAGS = {"creationflags": 0x08000000} if sys.platform == "win32" else {}


class Sessie:
    def __init__(self, exiftool):
        self.exiftool = exiftool
        self._p = None
        self._teller = itertools.count(1)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.sluit()

    def _start(self):
        self._p = subprocess.Popen([self.exiftool, "-stay_open", "True", "-@", "-"], stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, **_FLAGS)
        self._uit, self._fout = queue.Queue(), queue.Queue()
        for stroom, q in ((self._p.stdout, self._uit), (self._p.stderr, self._fout)):
            threading.Thread(target=self._lees, args=(stroom, q), daemon=True).start()

    @staticmethod
    def _lees(stroom, q):
        for regel in iter(stroom.readline, b""):
            q.put(regel)
        q.put(None)                                      # proces is weg

    @staticmethod
    def _tot(q, teken, timeout):
        """Regels uit q tot en met de regel die met `teken` begint. Geeft (regels ervoor, die regel)."""
        regels = []
        while True:
            r = q.get(timeout=timeout)
            if r is None:
                raise BrokenPipeError("ExifTool stopte onverwacht")
            if r.startswith(teken):
                return b"".join(regels), r.decode("utf-8", "replace").strip()
            regels.append(r)

    def voer_uit(self, args, timeout=120):
        """Zoals subprocess.run([exiftool, *args]); geeft een CompletedProcess met returncode, stdout, stderr."""
        if self._p is None or self._p.poll() is not None:
            self._start()
        n = next(self._teller)
        teken = f"{{ready{n}".encode()
        invoer = "\n".join([*args, "-echo4", f"{{ready{n} ${{status}}}}", f"-execute{n}"]) + "\n"
        try:
            self._p.stdin.write(invoer.encode("utf-8"))
            self._p.stdin.flush()
            uit, _ = self._tot(self._uit, teken, timeout)
            fout, slot = self._tot(self._fout, teken, timeout)
        except (queue.Empty, BrokenPipeError, OSError) as e:
            self._stop()                                 # vastgelopen of weg: volgende aanroep start een nieuw proces
            if isinstance(e, queue.Empty):
                raise subprocess.TimeoutExpired(self.exiftool, timeout)
            raise
        m = re.search(r"\s(\d+)\}$", slot)
        code = int(m.group(1)) if m else (1 if b"Error" in fout else 0)   # oude ExifTool zonder ${status}
        return subprocess.CompletedProcess(args, code, uit, fout)

    def _stop(self):
        if self._p is not None:
            try:
                self._p.kill()
                self._p.wait(5)
            except Exception:
                pass
        self._p = None

    def sluit(self):
        if self._p is None or self._p.poll() is not None:
            self._p = None
            return
        try:
            self._p.stdin.write(b"-stay_open\nFalse\n")
            self._p.stdin.flush()
            self._p.wait(10)
        except Exception:
            pass
        self._stop()
