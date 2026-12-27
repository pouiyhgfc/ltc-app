"""Nagemaakte telefoon voor de échte adb: spreekt het adb-protocol over TCP (adb connect 127.0.0.1:poort).
Zo is te testen of adb zelf veel bestanden, vreemde namen en scripts via stdin aankan. Paden zijn echte paden op deze computer;
de shell is mksh met toybox als die er zijn (dat gebruikt Android ook)."""
import os, queue, shutil, socket, struct, subprocess, threading

SHELL = shutil.which("mksh") or shutil.which("sh")


def _pak(cmd, a, b, data=b""):
    c = struct.unpack("<I", cmd)[0]
    return struct.pack("<6I", c, a, b, len(data), sum(data) & 0xFFFFFFFF, c ^ 0xFFFFFFFF) + data


class Stroom:
    def __init__(self, tel, eigen, ander):
        self.tel, self.eigen, self.ander = tel, eigen, ander
        self.in_, self.buf, self.mag = queue.Queue(), b"", threading.Semaphore(1)

    def lees(self, n):
        while len(self.buf) < n:
            d = self.in_.get()
            if d is None:
                raise EOFError
            self.buf += d
        uit, self.buf = self.buf[:n], self.buf[n:]
        return uit

    def schrijf(self, data):
        for i in range(0, len(data), 65536):
            self.mag.acquire()
            self.tel.stuur(_pak(b"WRTE", self.eigen, self.ander, data[i:i + 65536]))

    def sluit(self):
        self.mag.acquire()
        self.tel.stuur(_pak(b"CLSE", self.eigen, self.ander))


class NepTelefoon:
    """breek_na: na zoveel ontvangen bytes foto valt de verbinding weg (kabel eruit)."""
    def __init__(self, breek_na=None, path=None):
        self.breek_na, self.ontvangen, self.starts = breek_na, 0, 0
        self.env = {**os.environ, **({"PATH": path} if path else {}), "LC_ALL": "C.UTF-8"}
        self.srv = socket.create_server(("127.0.0.1", 0))
        self.poort = self.srv.getsockname()[1]
        threading.Thread(target=self._wacht, daemon=True).start()

    def dicht(self):
        self.srv.close()

    def stuur(self, b):
        with self.slot:
            self.sok.sendall(b)

    def _wacht(self):
        while True:
            try:
                self.sok, _ = self.srv.accept()
            except OSError:
                return
            self.slot, self.stromen = threading.Lock(), {}
            try:
                self._lus()
            except (OSError, EOFError):
                pass
            for s in self.stromen.values():
                s.in_.put(None); s.mag.release()

    def _precies(self, n):
        uit = b""
        while len(uit) < n:
            d = self.sok.recv(n - len(uit))
            if not d:
                raise EOFError
            uit += d
        return uit

    def _lus(self):
        nr = 0
        while True:
            c, a, b, n, _, _ = struct.unpack("<6I", self._precies(24))
            data, cmd = self._precies(n), struct.pack("<I", c)
            if cmd == b"CNXN":
                self.stuur(_pak(b"CNXN", 0x01000001, 262144, b"device::ro.product.name=nep;ro.product.model=Nep;ro.product.device=nep;features=shell_v2,cmd"))
            elif cmd == b"OPEN":
                nr += 1; self.starts += 1
                s = self.stromen[nr] = Stroom(self, nr, a)
                self.stuur(_pak(b"OKAY", nr, a))
                dienst = data.rstrip(b"\0").decode("utf-8")
                threading.Thread(target=self._draai, args=(self._sync if dienst == "sync:" else self._shell, s, dienst), daemon=True).start()
            elif cmd == b"WRTE" and b in self.stromen:
                self.stromen[b].in_.put(data)
                self.stuur(_pak(b"OKAY", b, a))
            elif cmd == b"OKAY" and b in self.stromen:
                self.stromen[b].mag.release()
            elif cmd == b"CLSE" and b in self.stromen:
                self.stromen.pop(b).in_.put(None)

    def _draai(self, f, s, dienst):
        try:
            f(s, dienst)
            s.sluit()
        except (OSError, EOFError):
            pass

    def _shell(self, s, dienst):
        pr = subprocess.Popen([SHELL, "-c", dienst.split(":", 1)[1]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env)

        def invoer():
            try:
                while True:
                    id_, n = struct.unpack("<BI", s.lees(5)); d = s.lees(n)
                    if id_ == 0:
                        pr.stdin.write(d); pr.stdin.flush()
                    elif id_ == 4:                              # "invoer klaar"
                        pr.stdin.close()
            except (EOFError, OSError, ValueError):
                pass
        threading.Thread(target=invoer, daemon=True).start()
        while d := os.read(pr.stdout.fileno(), 32768):
            s.schrijf(struct.pack("<BI", 1, len(d)) + d)
        err = pr.stderr.read()
        if err:
            s.schrijf(struct.pack("<BI", 2, len(err)) + err)
        s.schrijf(struct.pack("<BIB", 3, 1, pr.wait() & 0xFF))

    def _sync(self, s, _):
        while True:
            id_, n = struct.unpack("<4sI", s.lees(8))
            if id_ == b"QUIT":
                return
            arg = s.lees(n).decode("utf-8")
            if id_ == b"STAT":
                st = os.stat(arg) if os.path.exists(arg) else None
                s.schrijf(b"STAT" + (struct.pack("<3I", st.st_mode, st.st_size & 0xFFFFFFFF, int(st.st_mtime)) if st else bytes(12)))
            elif id_ == b"SEND":
                pad = arg.rsplit(",", 1)[0]
                os.makedirs(os.path.dirname(pad), exist_ok=True)
                with open(pad, "wb") as f:
                    while True:
                        k, n = struct.unpack("<4sI", s.lees(8))
                        if k == b"DONE":
                            break
                        d = s.lees(n); f.write(d); f.flush()
                        self.ontvangen += n
                        if self.breek_na is not None and self.ontvangen > self.breek_na:
                            self.breek_na = None
                            self.sok.shutdown(socket.SHUT_RDWR)
                            return
                os.utime(pad, (n, n))
                s.schrijf(b"OKAY" + bytes(4))
            elif id_ == b"RECV":
                with open(arg, "rb") as f:
                    while d := f.read(65536 - 8):
                        s.schrijf(struct.pack("<4sI", b"DATA", len(d)) + d)
                s.schrijf(b"DONE" + bytes(4))
