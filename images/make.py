"""Draws the name under the logo:  make.py FONT.otf  (we used Inter ExtraBold).  Changes RosenauUpdater-image.png and -thumb.png; the logo above it stays as it is"""
import os, sys
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__)); P = HERE + '/RosenauUpdater-image.png'; im = Image.open(P).convert('RGB'); d = ImageDraw.Draw(im); d.rectangle([0, 470, 1280, 720], fill=im.getpixel((4, 4)))
def line(t, y, size, gap, c):
    f = ImageFont.truetype(sys.argv[1], size); x = 640 - (sum(map(f.getlength, t)) + gap * (len(t) - 1)) / 2
    for ch in t: d.text((x, y), ch, c, f, anchor='ls'); x += f.getlength(ch) + gap
line('GAMES INSTALLER', 560, 68, 14, (104, 206, 222)); line('AND UPDATER', 626, 34, 12, (170, 178, 200))
im.save(P, optimize=True); im.resize((640, 360), Image.LANCZOS).save(HERE + '/RosenauUpdater-thumb.png', optimize=True)
