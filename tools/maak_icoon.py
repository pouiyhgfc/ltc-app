"""Maakt static/ltc.ico: blauw rondje (Bannan-lijn) met de letters LTC."""
import os
from PIL import Image, ImageDraw, ImageFont

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def maak(pad=os.path.join(HIER, "static", "ltc.ico")):
    im = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((8, 8, 248, 248), fill=(0, 112, 189, 255))
    d.ellipse((40, 40, 216, 216), outline=(255, 255, 255, 255), width=14)
    try:
        f = ImageFont.truetype("DejaVuSans-Bold.ttf", 64)
    except OSError:
        f = ImageFont.load_default()
    w = d.textlength("LTC", font=f)
    d.text(((256 - w) / 2, 92), "LTC", font=f, fill=(255, 255, 255, 255))
    im.save(pad, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return pad


if __name__ == "__main__":
    print(maak())
