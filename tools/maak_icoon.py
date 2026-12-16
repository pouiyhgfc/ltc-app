"""Maakt static/ltc.ico en static/ltc.png: LTC in de kleuren van het thema (oranje op bijna zwart).
16 dec 2026: was blauw; nu gelijk aan static/thema.css (--accent #e2834a, --achter #141312)."""
import os
from PIL import Image, ImageDraw, ImageFont

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORANJE, ZWART = (226, 131, 74, 255), (20, 19, 18, 255)
LETTERS = ["DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "arialbd.ttf", "segoeuib.ttf"]


def _letter(grootte):
    for f in LETTERS:
        try:
            return ImageFont.truetype(f, grootte)
        except OSError:
            pass
    return ImageFont.load_default()


def teken(n=1024, klein=False):
    """klein=True: voor 16-32 px (taakbalk, tabblad): geen ring, grotere letters, anders onleesbaar."""
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = n * 0.2                                           # afgeronde hoeken, zoals Windows-app-iconen
    d.rounded_rectangle((n * .03, n * .03, n * .97, n * .97), radius=r, fill=ZWART)
    if not klein:
        d.ellipse((n * .13, n * .13, n * .87, n * .87), outline=ORANJE, width=int(n * .055))
    f = _letter(int(n * (.36 if klein else .25)))
    l, t, rr, b = d.textbbox((0, 0), "LTC", font=f)
    d.text(((n - (rr - l)) / 2 - l, (n - (b - t)) / 2 - t), "LTC", font=f, fill=ORANJE)
    return im


def maak(map_=os.path.join(HIER, "static")):
    groot, klein = teken(), teken(klein=True)
    maten = [16, 24, 32, 48, 64, 128, 256]
    beelden = [(klein if m <= 32 else groot).resize((m, m), Image.LANCZOS) for m in maten]
    ico, png = os.path.join(map_, "ltc.ico"), os.path.join(map_, "ltc.png")
    beelden[-1].save(ico, sizes=[(m, m) for m in maten], append_images=beelden[:-1])
    beelden[-1].save(png)
    beelden[2].save(os.path.join(map_, "favicon.png"))       # 32 px, voor het browsertabblad
    return ico, png


if __name__ == "__main__":
    print(maak())
