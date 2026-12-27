"""Hulpjes voor het eigen venster van de LTC-app (Windows): draait hij al, venster naar voren, foutmelding."""
import json, sys, urllib.request


def al_open(poort):
    """Draait er al een LTC-app (of demo) op deze poort?"""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{poort}/api/status", timeout=1) as r:
            return "lampjes" in json.load(r)
    except Exception:
        return False


def breng_naar_voren(titel):
    """Haalt het venster met deze titel naar voren. Alleen Windows; geeft True als dat lukte."""
    if sys.platform != "win32":
        return False
    import ctypes
    u = ctypes.windll.user32
    h = u.FindWindowW(None, titel)
    if not h:
        return False
    u.ShowWindow(h, 9)                                   # SW_RESTORE: ook als hij geminimaliseerd is
    return bool(u.SetForegroundWindow(h))


def foutvenster(tekst, titel="LTC-app"):
    """Gewoon Windows-meldvenster (er is geen zwart venster om een fout in te tonen)."""
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, tekst, titel, 0x10)
    else:
        print(f"{titel}: {tekst}", file=sys.stderr)


# 16 dec: eigen icoon in de taakbalk i.p.v. het Python-logo (Windows ziet de app anders als pythonw.exe).
TAAKBALK_ID = "LTC.App.2"


def eigen_taakbalk_id(app_id=TAAKBALK_ID):
    """Vóór het venster opent: eigen AppUserModelID, zodat Windows de app niet onder 'Python' groepeert."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        return ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p(app_id)) == 0
    except Exception:
        return False


def taakbalk_op_venster(w, app_id, naam, script, icoon):
    """27 dec: dezelfde identiteit ook op het venster zelf. Python uit de Microsoft Store is een 'verpakte' app: Windows
    negeert daar eigen_taakbalk_id() en toont het Python-logo. Wat op het venster staat gaat voor.
    De andere drie waarden gebruikt Windows bij 'Vastmaken aan taakbalk'. Mislukken is niet erg: dan blijft het oude icoon."""
    if sys.platform != "win32":
        return None

    def zet(*_):
        try:
            gelezen = _zet_op_venster(w.native.Handle.ToInt64(), {
                4: naam, 2: f'"{sys.executable}" "{script}"', 3: f"{icoon},0", 5: app_id})       # 5 (de identiteit) als laatste
            print(f"Taakbalk: {gelezen}", flush=True)
        except Exception as e:
            print(f"Taakbalk-icoon instellen lukte niet ({type(e).__name__}: {e})", flush=True)
    w.events.before_show += zet                            # vóór het venster zichtbaar wordt, anders ziet Windows eerst Python
    return zet


def _zet_op_venster(hwnd, waarden):
    """System.AppUserModel.* van een venster zetten (SHGetPropertyStoreForWindow) en de identiteit teruglezen."""
    import ctypes
    from ctypes import POINTER, byref, c_long, c_ubyte, c_uint32, c_ushort, c_void_p, c_wchar_p

    class GUID(ctypes.Structure):
        _fields_ = [("a", c_uint32), ("b", c_ushort), ("c", c_ushort), ("d", c_ubyte * 8)]

    class Sleutel(ctypes.Structure):
        _fields_ = [("soort", GUID), ("nr", c_uint32)]

    class Waarde(ctypes.Structure):                        # PROPVARIANT; alleen tekst (VT_LPWSTR = 31)
        _fields_ = [("vt", c_ushort), ("r", c_ushort * 3), ("tekst", c_wchar_p), ("rest", c_void_p)]

    winkel_id = GUID(0x886D8EEB, 0x8CF2, 0x4446, (c_ubyte * 8)(0x8D, 0x02, 0xCD, 0xBA, 0x1D, 0xBD, 0xCF, 0x99))
    model = GUID(0x9F4C2855, 0x9F79, 0x4B39, (c_ubyte * 8)(0xA8, 0xD0, 0xE1, 0xD4, 0x2D, 0xE1, 0xD5, 0xF3))
    haal = ctypes.windll.shell32.SHGetPropertyStoreForWindow
    haal.argtypes, haal.restype = [c_void_p, POINTER(GUID), POINTER(c_void_p)], c_long
    winkel = c_void_p()

    def goed(hr):
        if hr < 0:
            raise OSError(f"0x{hr & 0xFFFFFFFF:08X}")
    goed(haal(hwnd, byref(winkel_id), byref(winkel)))
    tabel = ctypes.cast(ctypes.cast(winkel, POINTER(c_void_p))[0], POINTER(c_void_p))
    functie = lambda i, *t: ctypes.WINFUNCTYPE(*t)(tabel[i])
    try:
        zet = functie(6, c_long, c_void_p, POINTER(Sleutel), POINTER(Waarde))
        for nr, tekst in waarden.items():
            goed(zet(winkel, byref(Sleutel(model, nr)), byref(Waarde(vt=31, tekst=tekst))))
        goed(functie(7, c_long, c_void_p)(winkel))         # Commit
        uit = Waarde()
        goed(functie(5, c_long, c_void_p, POINTER(Sleutel), POINTER(Waarde))(winkel, byref(Sleutel(model, 5)), byref(uit)))
        gelezen = uit.tekst if uit.vt == 31 else None
        ctypes.windll.ole32.PropVariantClear(byref(uit))
        return gelezen
    finally:
        functie(2, c_uint32, c_void_p)(winkel)             # Release
