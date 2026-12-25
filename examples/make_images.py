"""見本用の絵を描く(写真の代わり)。"""
import math
import random
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from shinbun.ink import find_font

D = Path(__file__).parent
rnd = random.Random(3)


def noise(im, a=9):
    n = Image.effect_noise(im.size, a * 4).convert("L")
    return Image.blend(im, n, 0.09)


def sky(w, h, top, bot, hz):
    im = Image.new("L", (w, h))
    d = ImageDraw.Draw(im)
    for y in range(h):
        t = min(1, y / hz)
        d.line((0, y, w, y), fill=int(top + (bot - top) * t))
    cl = Image.new("L", (w, h), 0)
    c = ImageDraw.Draw(cl)
    for _ in range(26):
        x, y, r = rnd.randrange(w), rnd.randrange(int(hz * .7)), rnd.randrange(30, 130)
        c.ellipse((x - r * 2, y - r * .3, x + r * 2, y + r * .3), fill=rnd.randrange(40, 120))
    im.paste(250, mask=cl.filter(ImageFilter.GaussianBlur(26)))
    return im


def library():
    w, h = 1500, 1000
    im = sky(w, h, 130, 225, 700)
    d = ImageDraw.Draw(im)
    for x in range(0, w, 40):
        t = 560 + 50 * math.sin(x / 90) + rnd.randrange(30)
        d.ellipse((x - 60, t, x + 70, t + 240), fill=70 + rnd.randrange(35))
    d.polygon([(0, 760), (w, 700), (w, h), (0, h)], fill=165)
    d.polygon([(260, 400), (1020, 300), (1020, 770), (260, 790)], fill=222)
    d.polygon([(1020, 300), (1330, 410), (1330, 760), (1020, 770)], fill=120)
    d.polygon([(220, 392), (1030, 278), (1370, 402), (1360, 424), (1026, 306), (225, 418)], fill=45)
    for i in range(11):
        x = 300 + i * 64
        y = 452 - i * 8
        d.polygon([(x, y), (x + 46, y - 6), (x + 46, 745 - i), (x, 748 - i)], fill=70 + (i * 37) % 50)
        for j in range(1, 5):
            yy = y + j * 62
            d.line((x, yy, x + 46, yy - 4), fill=200, width=4)
    for i in range(5):
        x = 1050 + i * 54
        d.polygon([(x, 400 + i * 18), (x + 36, 412 + i * 18), (x + 36, 735), (x, 738)], fill=60)
    for _ in range(16):
        x, y = rnd.randrange(80, 1420), rnd.randrange(800, 930)
        s = (y - 700) / 5
        d.ellipse((x - s * .2, y - s * 1.9, x + s * .2, y - s * 1.45), fill=40)
        d.rounded_rectangle((x - s * .32, y - s * 1.45, x + s * .32, y), 8, fill=rnd.choice((35, 60, 95, 210)))
    noise(im.filter(ImageFilter.GaussianBlur(1.1))).save(D / "library.png")


def harbor():
    w, h = 1300, 900
    im = sky(w, h, 150, 235, 430)
    d = ImageDraw.Draw(im)
    d.polygon([(0, 430)] + [(x, 370 - 60 * math.sin(x / 240) - 20 * math.sin(x / 61)) for x in range(0, w + 20, 20)] + [(w, 430)], fill=125)
    for y in range(430, h):
        d.line((0, y, w, y), fill=int(150 - (y - 430) * .12))
    for _ in range(900):
        x, y = rnd.randrange(w), rnd.randrange(435, h)
        q = (y - 420) / 9
        d.line((x, y, x + q, y), fill=rnd.choice((95, 190, 215)), width=1 + int(q / 22))
    for x, y, s in ((300, 610, 1.0), (760, 680, 1.35), (1080, 540, .65)):
        d.polygon([(x - 200 * s, y - 50 * s), (x + 210 * s, y - 70 * s), (x + 165 * s, y + 30 * s), (x - 165 * s, y + 30 * s)], fill=235)
        d.polygon([(x - 180 * s, y), (x + 178 * s, y), (x + 165 * s, y + 32 * s), (x - 165 * s, y + 32 * s)], fill=45)
        d.rectangle((x - 20 * s, y - 150 * s, x + 90 * s, y - 58 * s), fill=215)
        d.rectangle((x - 8 * s, y - 136 * s, x + 78 * s, y - 104 * s), fill=50)
        d.line((x - 90 * s, y - 55 * s, x - 90 * s, y - 250 * s), fill=30, width=int(7 * s))
        d.line((x - 90 * s, y - 245 * s, x + 180 * s, y - 70 * s), fill=60, width=max(1, int(2 * s)))
    noise(im.filter(ImageFilter.GaussianBlur(1))).save(D / "harbor.png")


def chart(name, title, unit, v, first, top, tail="(年度)"):
    """棒グラフ。topは縦軸の上端。最後の棒だけ黒くする。"""
    w, h = 1200, 900
    im = Image.new("L", (w, h), 255)
    d = ImageDraw.Draw(im)
    f = lambda s: ImageFont.truetype(find_font("NotoSansCJK-Bold.ttc"), s)
    d.rectangle((0, 0, w, 110), fill=0)
    d.text((w / 2, 55), title, font=f(62), fill=255, anchor="mm")
    for i in range(5):
        y = 800 - i * 150
        d.line((110, y, 1170, y), fill=170, width=2)
        d.text((98, y), f"{top * i / 4:g}", font=f(36), fill=0, anchor="rm")
    d.text((110, 150), unit, font=f(34), fill=0, anchor="lm")
    for i, a in enumerate(v):
        x, y = 140 + i * 130, 800 - a * 600 / top
        d.rectangle((x, y, x + 84, 800), fill=0 if i == len(v) - 1 else 135)
        d.text((x + 42, y - 24), str(a), font=f(38), fill=0, anchor="mm")
        d.text((x + 42, 838), f"{first + i}", font=f(38), fill=0, anchor="mm")
    d.text((1170, 880), tail, font=f(30), fill=0, anchor="rm")
    im.save(D / name)


def charts():
    chart("bus.png", "青浜市の路線バス利用者数", "(万人)", [182, 171, 158, 112, 121, 134, 149, 163], 18, 200)
    chart("cargo.png", "青浜港の取扱貨物量", "(万トン)", [318, 327, 341, 296, 322, 351, 379, 412], 19, 480, "(年)")
    chart("rail.png", "青浜線の1日平均利用者", "(人)", [5210, 4980, 4730, 3120, 3460, 3890, 2310, 2340], 18, 6000)
    chart("visitors.png", "県議会の傍聴者数", "(人)", [1190, 1104, 986, 214, 402, 517, 580, 612], 18, 1200)


def person(d, x, y, s, hair=0, mouth="smile", arm=0):
    d.ellipse((x - 60 * s, y - 60 * s, x + 60 * s, y + 60 * s), fill=255, outline=0, width=int(6 * s))
    if hair == 0:
        d.pieslice((x - 62 * s, y - 66 * s, x + 62 * s, y + 40 * s), 180, 360, fill=0)
    else:
        d.arc((x - 62 * s, y - 74 * s, x + 62 * s, y + 20 * s), 200, 340, fill=0, width=int(16 * s))
    for q in (-22, 22):
        d.ellipse((x + (q - 5) * s, y + 4 * s, x + (q + 5) * s, y + 16 * s), fill=0)
    if mouth == "smile":
        d.arc((x - 20 * s, y + 10 * s, x + 20 * s, y + 42 * s), 20, 160, fill=0, width=int(5 * s))
    else:
        d.ellipse((x - 9 * s, y + 26 * s, x + 9 * s, y + 46 * s), outline=0, width=int(5 * s))
    d.rounded_rectangle((x - 55 * s, y + 62 * s, x + 55 * s, y + 175 * s), int(24 * s), fill=255 if hair else 190, outline=0, width=int(6 * s))
    d.line((x + 50 * s, y + 90 * s, x + 105 * s, y + (90 - arm) * s), fill=0, width=int(9 * s))


def comic():
    w, h = 560, 2080
    im = Image.new("L", (w, h), 255)
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(find_font("NotoSansCJK-Bold.ttc"), 38)

    def say(x, y, cols, r=True):
        ww, hh = 48 * len(cols) + 36, max(map(len, cols)) * 42 + 44
        d.rounded_rectangle((x, y, x + ww, y + hh), 34, fill=255, outline=0, width=5)
        for i, c in enumerate(cols):
            for j, ch in enumerate(c):
                xx, yy = x + ww - 18 - 48 * i - 24, y + 22 + j * 42 + 21
                if ch == "ー":
                    d.line((xx, yy - 15, xx, yy + 15), fill=0, width=5)
                else:
                    d.text((xx, yy), ch, font=f, fill=0, anchor="mm")
    for i in range(4):
        y = 10 + i * 518
        d.rectangle((8, y, w - 8, y + 496), outline=0, width=7)
    person(d, 160, 270, 1, 1), say(330, 40, ["新しい", "図書館", "だって"])
    y = 518
    d.rectangle((300, y + 200, 520, y + 480), fill=205, outline=0, width=5)
    for q in range(3):
        for r in range(8):
            d.rectangle((312 + r * 25, y + 215 + q * 88, 332 + r * 25, y + 285 + q * 88), fill=(r * 61 + q * 40) % 200 + 40)
    person(d, 150, y + 290, 1, 0, "o", 40), say(60, y + 32, ["夜九時", "までか"])
    y = 1036
    for q in range(22):
        d.line((12, y + 16 + q * 14, w - 12, y + 16 + q * 14), fill=150, width=4)
    person(d, 280, y + 300, 1, 0, "smile", 60), say(350, y + 30, ["今夜は", "読むぞ"])
    y = 1554
    d.rectangle((40, y + 360, 520, y + 384), fill=90)
    d.ellipse((190, y + 270, 330, y + 380), fill=255, outline=0, width=6)
    d.pieslice((186, y + 262, 334, y + 372), 180, 360, fill=0)
    d.polygon([(330, y + 356), (430, y + 326), (500, y + 356)], fill=230, outline=0)
    for q, z in ((350, 44), (400, 60), (455, 78)):
        d.text((q, y + 270 - z * 2), "Z", font=ImageFont.truetype(find_font("NotoSansCJK-Black.ttc"), z), fill=0, anchor="mm")
    say(40, y + 34, ["九時です", "閉館です"])
    im.save(D / "comic.png")


def basket():
    w, h = 1000, 1250
    im = Image.new("L", (w, h), 90)
    d = ImageDraw.Draw(im)
    for _ in range(1500):
        x, y = rnd.randrange(w), rnd.randrange(700)
        r = rnd.randrange(8, 17)
        d.ellipse((x - r, y - r, x + r, y + r), fill=rnd.randrange(60, 150))
    im = im.filter(ImageFilter.GaussianBlur(7))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 860, w, h), fill=196)
    for i in range(12):
        d.line((i * 100 - 100, h, 300 + i * 40, 860), fill=178, width=4)
    d.rectangle((40, 60, 380, 300), fill=236, outline=40, width=10)
    d.rectangle((140, 170, 280, 270), outline=50, width=8)
    d.ellipse((130, 296, 300, 336), outline=20, width=11)
    for i in range(7):
        d.line((138 + i * 26, 320, 165 + i * 17, 430), fill=235, width=4)

    def player(x, y, s, body, up):
        L = lambda a, b, ww, c: (d.line([(x + a[0] * s, y + a[1] * s), (x + b[0] * s, y + b[1] * s)], fill=c, width=int(ww * s)),
                                 d.ellipse((x + b[0] * s - ww * s / 2, y + b[1] * s - ww * s / 2, x + b[0] * s + ww * s / 2, y + b[1] * s + ww * s / 2), fill=c))
        skin = 172
        L((-20, 150), (-60, 290), 44, skin), L((-60, 290), (-30, 420), 34, skin), L((30, 150), (70, 280), 44, skin), L((70, 280), (120, 390), 34, skin)
        d.rounded_rectangle((x - 62 * s, y - 40 * s, x + 62 * s, y + 175 * s), int(28 * s), fill=body)
        d.rectangle((x - 66 * s, y + 120 * s, x + 66 * s, y + 205 * s), fill=body)
        for q in up:
            L((q[0], -20), (q[1], -120), 32, skin), L((q[1], -120), (q[2], -225), 26, skin)
        d.ellipse((x - 42 * s, y - 145 * s, x + 42 * s, y - 45 * s), fill=skin)
        d.pieslice((x - 45 * s, y - 152 * s, x + 45 * s, y - 60 * s), 170, 370, fill=25)
        t = 235 if body < 100 else 30
        d.text((x, y + 50 * s), "4" if body > 100 else "7", font=ImageFont.truetype(find_font("NotoSansCJK-Black.ttc"), int(80 * s)), fill=t, anchor="mm")
    player(830, 760, 1.0, 45, [(-40, -90, -110), (40, 70, 60)])
    player(560, 560, 1.25, 240, [(-40, -70, -50), (40, 40, -10)])
    d.ellipse((470, 150, 580, 260), fill=120, outline=30, width=6)
    d.arc((440, 150, 540, 260), 300, 60, fill=30, width=5)
    d.line((474, 205, 576, 205), fill=30, width=5)
    noise(im.filter(ImageFilter.GaussianBlur(1.2))).save(D / "basket.png")


def mochi():
    w, h = 1400, 950
    im = Image.new("L", (w, h), 150)
    d = ImageDraw.Draw(im)
    for y in range(0, h, 7):
        d.line((0, y, w, y + 30), fill=140 + rnd.randrange(26), width=5)
    d.rounded_rectangle((980, 520, 1500, 610), 40, fill=35)
    d.ellipse((230, 70, 1110, 890), fill=30)
    d.ellipse((275, 112, 1065, 846), fill=72)
    for i in range(4):
        for j in range(3):
            x, y = 430 + i * 140 + (j % 2) * 30 + rnd.randrange(-8, 8), 270 + j * 165 + rnd.randrange(-8, 8)
            d.rounded_rectangle((x - 4, y + 4, x + 116, y + 124), 26, fill=45)
            d.rounded_rectangle((x, y, x + 112, y + 114), 26, fill=236)
            d.ellipse((x + 22, y + 26, x + 84, y + 84), fill=196)
            d.ellipse((x + 38, y + 40, x + 72, y + 72), fill=160)
    for _ in range(150):
        x, y = rnd.randrange(400, 960), rnd.randrange(240, 740)
        d.ellipse((x, y, x + 13, y + 9), outline=90, width=3)
    noise(im.filter(ImageFilter.GaussianBlur(1.5))).save(D / "mochi.png")


def train():
    w, h = 1500, 1000
    im = sky(w, h, 160, 238, 480)
    d = ImageDraw.Draw(im)
    d.polygon([(0, 480)] + [(x, 380 - 90 * math.sin(x / 300 + 1) - 25 * math.sin(x / 70)) for x in range(0, w + 20, 20)] + [(w, 480)], fill=135)
    d.rectangle((0, 470, w, 640), fill=172)
    for _ in range(300):
        x, y = rnd.randrange(w), rnd.randrange(475, 640)
        d.line((x, y, x + 30, y), fill=rnd.choice((205, 150)), width=2)
    d.polygon([(0, 640), (w, 600), (w, h), (0, h)], fill=120)
    for _ in range(2600):
        x, y = rnd.randrange(w), rnd.randrange(650, h)
        d.ellipse((x, y, x + 9, y + 6), fill=rnd.randrange(80, 170))
    for i in range(30):
        d.polygon([(i * 62 - 60, 905), (i * 62 - 24, 903), (i * 62 - 60, 965), (i * 62 - 104, 967)], fill=70)
    d.line((0, 912, w, 890), fill=225, width=10), d.line((0, 955, w, 930), fill=225, width=12)
    d.polygon([(150, 470), (260, 430), (1420, 440), (1440, 470), (1440, 860), (150, 890)], fill=228)
    d.polygon([(150, 470), (420, 462), (420, 884), (150, 890)], fill=205)
    d.polygon([(150, 700), (1440, 690), (1440, 750), (150, 765)], fill=60)
    d.rectangle((178, 515, 278, 660), fill=45), d.rectangle((292, 512, 392, 658), fill=45)
    d.ellipse((190, 785, 232, 827), fill=255, outline=30, width=5), d.ellipse((340, 782, 382, 824), fill=255, outline=30, width=5)
    for i in range(8):
        x = 450 + i * 122
        d.rectangle((x, 520, x + 92, 650), fill=55 if i not in (1, 6) else 160)
        if i % 3 == 0:
            d.ellipse((x + 28, 575, x + 64, 615), fill=170), d.rectangle((x + 18, 615, x + 74, 650), fill=95)
    for x in (300, 520, 1120, 1330):
        d.ellipse((x, 850, x + 76, 926), fill=35), d.ellipse((x + 22, 872, x + 54, 904), fill=140)
    for x in (90, 1470):
        d.line((x, 120, x, 900), fill=60, width=14)
    d.line((0, 210, w, 230), fill=50, width=4)
    noise(im.filter(ImageFilter.GaussianBlur(1.1))).save(D / "train.png")


def playroom():
    w, h = 1400, 950
    im = Image.new("L", (w, h), 214)
    d = ImageDraw.Draw(im)
    for i in range(9):
        d.rectangle((i * 170, 0, i * 170 + 16, 520), fill=150)
    for i in range(4):
        d.rectangle((90 + i * 340, 70, 330 + i * 340, 260), fill=250, outline=120, width=8)
        d.line((210 + i * 340, 70, 210 + i * 340, 260), fill=120, width=6)
    d.rectangle((0, 520, w, h), fill=182)
    for i in range(24):
        d.line((i * 120 - 700, h, i * 70 - 100, 520), fill=164, width=3)
    d.polygon([(760, 250), (900, 250), (900, 800), (760, 800)], fill=120)
    for i in range(6):
        d.rectangle((772, 320 + i * 80, 888, 340 + i * 80), fill=70)
    d.polygon([(890, 255), (960, 255), (1350, 800), (1240, 820)], fill=236), d.line((890, 255, 1240, 820), fill=90, width=12), d.line((960, 255, 1350, 800), fill=90, width=12)
    for x, y, s in ((150, 760, 80), (240, 760, 80), (195, 680, 80), (330, 790, 60), (520, 830, 70)):
        d.polygon([(x, y), (x + s, y), (x + s, y + s), (x, y + s)], fill=205, outline=80, width=5)
        d.polygon([(x, y), (x + s * .3, y - s * .25), (x + s * 1.3, y - s * .25), (x + s, y)], fill=240, outline=80, width=4)
        d.polygon([(x + s, y), (x + s * 1.3, y - s * .25), (x + s * 1.3, y + s * .75), (x + s, y + s)], fill=140, outline=80, width=4)
    for x, y, s, c in ((420, 640, 1.0, 60), (620, 660, .9, 100), (1060, 440, .8, 45), (100, 610, .8, 235)):
        d.rounded_rectangle((x - 45 * s, y, x + 45 * s, y + 130 * s), int(30 * s), fill=c)
        d.line((x - 20 * s, y + 120 * s, x - 28 * s, y + 200 * s), fill=50, width=int(26 * s)), d.line((x + 20 * s, y + 120 * s, x + 28 * s, y + 200 * s), fill=50, width=int(26 * s))
        d.line((x + 35 * s, y + 25 * s, x + 95 * s, y - 25 * s), fill=195, width=int(20 * s))
        d.ellipse((x - 42 * s, y - 84 * s, x + 42 * s, y + 2 * s), fill=198), d.pieslice((x - 45 * s, y - 92 * s, x + 45 * s, y - 8 * s), 180, 360, fill=25)
    noise(im.filter(ImageFilter.GaussianBlur(1.3))).save(D / "playroom.png")


if __name__ == "__main__":
    library(), harbor(), charts(), comic(), basket(), mochi(), train(), playroom()
