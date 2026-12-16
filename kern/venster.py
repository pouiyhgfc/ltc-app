"""Hulpjes voor het eigen venster van de LTC-app (Windows): draait hij al, venster naar voren, foutmelding."""
import json, os, sys, urllib.request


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
TAAKBALK_ID = "Idries.LTCApp"


def eigen_taakbalk_id():
    """Vóór het venster opent: eigen AppUserModelID, zodat Windows de app niet onder 'Python' groepeert."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        return ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p(TAAKBALK_ID)) == 0
    except Exception:
        return False


def zet_icoon(titel, pad):
    """Zet het icoon op het open venster (groot voor de taakbalk/Alt+Tab, klein voor de titelbalk) via WM_SETICON."""
    if sys.platform != "win32" or not os.path.exists(pad):
        return False
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        u.FindWindowW.restype = wintypes.HWND
        u.LoadImageW.restype = wintypes.HANDLE
        u.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
        u.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        hwnd = u.FindWindowW(None, titel)
        if not hwnd:
            return False
        for soort, metriek in ((1, 11), (0, 49)):             # ICON_BIG/SM_CXICON, ICON_SMALL/SM_CXSMICON
            m = u.GetSystemMetrics(metriek)
            h = u.LoadImageW(None, pad, 1, m, m, 0x10)        # IMAGE_ICON, LR_LOADFROMFILE
            if h:
                u.SendMessageW(hwnd, 0x0080, soort, h)        # WM_SETICON
        return True
    except Exception:
        return False
