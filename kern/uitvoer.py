"""Schrijft alles wat het programma op het scherm zet ook naar een logbestand (vanuit Python zelf,
zodat het logboek er altijd komt, ook als het venster meteen dichtgaat)."""
import sys


class _Dubbel:
    def __init__(self, scherm, bestand):
        self.scherm, self.bestand = scherm, bestand

    def write(self, tekst):
        for doel in (self.scherm, self.bestand):
            try:
                doel.write(tekst)
                doel.flush()
            except (OSError, ValueError, UnicodeEncodeError):
                pass
        return len(tekst)

    def flush(self):
        pass

    def __getattr__(self, naam):          # isatty, fileno, encoding ... van het scherm
        return getattr(self.scherm, naam)


def kopieer_naar(pad):
    f = open(pad, "w", encoding="utf-8", buffering=1)
    sys.stdout, sys.stderr = _Dubbel(sys.stdout, f), _Dubbel(sys.stderr, f)
    return f
