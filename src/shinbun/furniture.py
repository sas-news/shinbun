"""題字・欄外・天気・紙面案内・広告など、記事以外の部品。"""
from __future__ import annotations
import math
import re
from pathlib import Path
from .ink import Ink
from .model import Ad, Edition, Weather
from .text import units

WEEK = "月火水木金土日"

# 広告が足りないときの見本。すべて架空。
BOOKS = [
    Ad(title="風のとおる町", lead="話題の長編小説", body="港町の三世代を描く静かな感動作。", company="架空書房 一九八〇円"),
    Ad(title="冬の星座手帖", lead="今夜から使える", body="見つけ方を図解で。双眼鏡で楽しむ。", company="見本出版 一五四〇円"),
    Ad(title="台所の科学", lead="重版出来", body="なぜ煮物は冷めると味がしみるのか。", company="架空書房 一七六〇円"),
    Ad(title="古地図を歩く", lead="散歩が変わる", body="消えた川と坂道をたどる三十コース。", company="例文社 二二〇〇円"),
    Ad(title="はじめての俳句", lead="一日一句", body="季語の選び方から推敲まで。", company="見本出版 一三二〇円"),
    Ad(title="猫と暮らす家", lead="写真多数", body="間取りと工夫、実例四十二軒。", company="例文社 一八七〇円"),
    Ad(title="銀河鉄道の時刻表", lead="鉄道と文学", body="名作に登場する列車を読み解く。", company="架空書房 二四二〇円"),
    Ad(title="百年の献立", lead="永久保存版", body="家庭の食卓でたどる暮らしの歴史。", company="見本出版 二六四〇円"),
]
SAMPLES = [
    Ad(title="あたたかい冬を、足もとから。", lead="湯たんぽ・綿入り靴下", body="創業から変わらぬ手仕事。ご注文はお近くの取扱店へ。", company="架空綿業株式会社"),
    Ad(title="歳末感謝の市", lead="二十六日―三十日", body="鮮魚・青果・正月用品をそろえてお待ちしています。", company="見本中央市場"),
    Ad(title="眼鏡は、暮らしの道具です。", lead="無料調整 実施中", body="レンズ交換も即日承ります。", company="例文堂眼鏡店"),
    Ad(title="一杯の、深呼吸。", lead="新茶葉 限定入荷", body="山あいの茶園から直送。贈り物にも。", company="架空茶舗"),
    Ad(title="畳の張り替え", lead="年内施工 受付中", body="見積もり無料。一枚から伺います。", company="見本畳店"),
    Ad(title="おせち料理、残りわずか。", lead="三段重 三十日お渡し", body="板前が一品ずつ仕上げます。ご予約は店頭で。", company="料亭 見本や"),
    Ad(title="自転車、磨いて待ってます。", lead="冬の点検 半額", body="空気圧、ブレーキ、灯火まで十二項目を調べます。", company="架空輪業"),
    Ad(title="習字、もう一度。", lead="一月生 募集", body="大人の初心者を歓迎します。道具はお貸しします。", company="例文書道教室"),
    Ad(title="湯けむりの宿", lead="平日 素泊まり歓迎", body="海まで歩いて三分。冬の星空と露天風呂をどうぞ。", company="旅館 架空荘"),
    Ad(title="味噌は、時間がつくる。", lead="三年仕込み", body="蔵出しの量り売りは毎週土曜の朝九時から。", company="見本味噌醸造"),
    Ad(title="古本、買います。", lead="出張無料", body="段ボール一箱からお気軽に。", company="例文堂書店"),
    Ad(title="鍵の一〇〇番", lead="早朝・深夜も", body="交換・修理・合鍵作製。", company="例文ロック"),
]

FULL = Ad(title="ことしも一年、ありがとう。", lead="よいお年をお迎えください", style="full",
          body="朝いちばんに届く紙の音が、だれかの一日の始まりでありますように。来る年も、町の小さな出来事を大切にお届けします。",
          company="架空新聞販売店会")


def jp_date(d, week=True):
    s = f"{d.year}年(令和{d.year - 2018}年){d.month}月{d.day}日"
    return s + (f" {WEEK[d.weekday()]}曜日" if week else "")


def masthead(k: Ink, ed: Edition, x, y, w, h):
    info = 25
    th = h - info
    k.rect(x, y, w, h, 0.35)
    k.pattern(x + .9, y + .9, w - 1.8, th - 1.2, "seigaiha", 0.45, 3.4)
    k.rect(x + .9, y + .9, w - 1.8, th - 1.2, 0.12)
    us = units(ed.paper)
    pitch = (th - 9) / len(us)
    cw = min(w - 7, pitch * 1.35)
    ch = min(pitch * .97, cw * 1.25)
    f = k.f["mincho_h"]
    c = k.c
    for pas in (0, 1):
        for i, u in enumerate(us):
            g, dx, dy = f.v(u.text)
            k.glyphs("mincho_h", cw, ch, [(g, x + w / 2 + dx * cw, y + 4.5 + i * pitch + (pitch - ch) / 2 + dy * ch)], path=True)
            if pas == 0:
                c.set_source_rgb(1, 1, 1)
                c.set_line_width(1.8)
                c.set_line_join(1)
                c.stroke()
            else:
                k.gray(0)
                c.fill()
    yy = y + th + 1.2
    d = ed.date
    k.htext("gothic_b", f"{d.month}月{d.day}日", x + 1, yy, 6.4, "c", w - 2)
    k.htext("mincho", f"{WEEK[d.weekday()]}曜日  {d.year}年(令和{d.year - 2018}年)", x + 1, yy + 7.6, 2.9, "c", w - 2)
    k.line(x + 2, yy + 11.6, x + w - 2, yy + 11.6, 0.1)
    rows = [ed.edition + (f"  第{ed.number}号" if ed.number else "")]
    rows.append(f"発行 {ed.publisher}" if ed.publisher else f"発行 {ed.paper}")
    for i, s in enumerate(rows):
        k.htext("gothic", s, x + 1, yy + 13 + i * 4.4, 2.9, "c", w - 2)


def _sun(c, x, y, r):
    c.new_sub_path()
    c.arc(x, y, r * .5, 0, 7)
    c.fill()
    c.set_line_width(r * .13)
    for i in range(8):
        a = i * math.pi / 4
        c.move_to(x + math.cos(a) * r * .66, y + math.sin(a) * r * .66)
        c.line_to(x + math.cos(a) * r, y + math.sin(a) * r)
    c.stroke()


def _cloud(k, x, y, r, fill):
    c = k.c
    for g, e in ((0, .1 * r), (fill, 0)):
        k.gray(g)
        for dx, dy, q in ((-.5, .15, .38), (0, -.12, .5), (.5, .15, .38), (0, .2, .36)):
            c.new_sub_path()
            c.arc(x + dx * r, y + dy * r, q * r + e, 0, 7)
            c.fill()
    k.gray(0)


def _icon(k, sky, x, y, r):
    c = k.c
    if "雪" in sky:
        c.set_line_width(r * .15)
        for i in range(3):
            a = i * math.pi / 3 + .52
            c.move_to(x - math.cos(a) * r, y - math.sin(a) * r)
            c.line_to(x + math.cos(a) * r, y + math.sin(a) * r)
        c.stroke()
    elif "雨" in sky:                      # 傘
        c.new_path()
        c.arc(x, y + r * .1, r * .95, math.pi, 0)
        c.close_path()
        c.fill()
        c.set_line_width(r * .14)
        c.move_to(x, y)
        c.line_to(x, y + r * .75)
        c.arc(x - r * .2, y + r * .75, r * .2, 0, math.pi)      # 柄の先は下へ回して上向きに返す
        c.stroke()
    elif "晴" in sky:
        _sun(c, x, y, r)
    else:
        _cloud(k, x, y, r, .75)


def sky_icon(k, sky, x, y, r):
    for sep in ("のち", "時々", "一時"):
        if sep in sky:
            a, b = sky.split(sep, 1)
            _icon(k, a, x - r * .75, y, r * .72)
            if sep == "のち":
                k.c.move_to(x - r * .12, y - r * .22)
                k.c.line_to(x + r * .14, y)
                k.c.line_to(x - r * .12, y + r * .22)
                k.c.fill()
            else:
                k.line(x + r * .1, y - r * .5, x - r * .1, y + r * .5, .12)
            _icon(k, b, x + r * .85, y, r * .72)
            return
    _icon(k, sky, x, y, r)


def _bar(k, s, x, y, w, h=5.6):
    k.rect(x, y, w, h, 0, 0)
    k.gray(1)
    k.htext("gothic_b", s, x + 2, y + h * .18, h * .64, "c", w - 4)
    k.gray(0)


def side_panel(k: Ink, ws: list[Weather], index: list[tuple[int, str]], x, y, w, h):
    k.rect(x, y, w, h, 0.2)
    ih = 0
    if index:
        ih = h if not ws else min(8 + 7.4 * len(index), h * .42)
    if ws:
        wh = h - ih
        _bar(k, "きょうの天気", x, y, w)
        ws = ws[:max(1, int((wh - 6) / 8.5))]
        st = (wh - 6.4) / len(ws)
        for i, a in enumerate(ws):
            yy = y + 6 + i * st
            if i:
                k.line(x + 1.5, yy, x + w - 1.5, yy, .08)
            m = yy + st / 2
            k.htext("gothic_b", a.area, x + 1.4, m - 1.7, 3.3, "c", 9.2)
            sky_icon(k, a.sky, x + 16, m, min(3.3, st * .36))
            t = "/".join(str(v) if v is not None else "―" for v in (a.high, a.low))
            if a.high is not None or a.low is not None:
                k.htext("gothic_b", t + "℃", x + w - 1.4, m - (3.4 if a.rain is not None else 1.6), 3.2, "r", 13.5)
            if a.rain is not None:
                k.htext("gothic", f"降水{a.rain}%", x + w - 1.4, m + .4, 2.6, "r", 13.5)
    if index:
        y0 = y + h - ih
        _bar(k, "紙面から", x, y0, w)
        for i, (n, s) in enumerate(index[:max(1, int((ih - 7) / 7))]):
            yy = y0 + 7 + i * 7.2
            k.rect(x + 1.4, yy, 4.6, 4.6, 0, 0)
            k.gray(1)
            k.htext("gothic_b", str(n), x + 1.4, yy + .7, 3.4, "c", 4.6)
            k.gray(0)
            k.htext("gothic_b", s.replace("　", " "), x + 7, yy + .6, 3.3, "l", w - 8.4)


def running_head(k: Ink, ed: Edition, no: int, x, y, w, name: str, plate: str = ""):
    """欄外。yは罫線の位置。"""
    k.line(x, y, x + w, y, .45)
    k.line(x, y + .8, x + w, y + .8, .1)
    if no == 1:
        k.htext("mincho", jp_date(ed.date), x, y - 4.6, 3.3)
        s = ed.edition + (f"  第{ed.number}号" if ed.number else "")
        k.htext("mincho", s, x + w / 2, y - 4.6, 3.3, "c")
        k.htext("gothic_b", f"{ed.paper}  (1)", x + w, y - 4.8, 3.6, "r")
        return
    left = no % 2 == 0
    k.htext("gothic_b", str(no), x if left else x + w, y - 7.6, 7.2, "l" if left else "r")
    nw = k.f["mincho_h"].run(name)[1] * 6 + 8
    nx = x + 9 if left else x + w - 9 - nw
    if plate:                                                   # 地域面・くらし面などの面の題字
        k.pattern(nx, y - 9, nw, 8, plate, .5, 2)
        k.rect(nx, y - 9, nw, 8, .3)
        k.rect(nx + 2.4, y - 8.2, nw - 4.8, 6.4, 0, 1)
    k.htext("mincho_h", name, nx + nw / 2, y - 7.9 if plate else y - 6.8, 6, "c")
    k.htext("mincho_b", ed.paper, x + w / 2, y - 5.6, 4.4, "c")
    k.htext("mincho", jp_date(ed.date), x + (w if left else 0), y - 4.6, 3.1, "r" if left else "l")


def data_table(k: Ink, t, x, y, w, h):
    _bar(k, t.title, x, y, w, 6)
    grid = ([t.columns] if t.columns else []) + t.rows
    n = max(len(r) for r in grid)
    em = lambda s: sum(1 if ord(c) > 255 else .56 for c in s)
    ws = [max(em(r[i]) if i < len(r) else 0 for r in grid) + .9 for i in range(n)]
    ws = [a / sum(ws) * (w - 2) for a in ws]
    foot = 4 if t.note else 0
    st = min((h - 7 - foot) / len(grid), 6.4)
    size = min(3.3, st * .74)
    for j, r in enumerate(grid):
        yy, xx = y + 6.6 + j * st, x + 1
        head = j == 0 and bool(t.columns)
        if head:
            k.rect(x + .6, yy, w - 1.2, st, 0, .87)
        elif j:
            k.line(x + 1, yy, x + w - 1, yy, .06)
        for i in range(n):
            s = r[i] if i < len(r) else ""
            num = s and s[0] in "0123456789+-△▲" and not head
            f = "gothic_b" if head or i == 0 else "gothic"
            if s:
                k.htext(f, s, xx + (ws[i] - .8 if num and i else .8 if not head or i == 0 else 0), yy + (st - size) / 2, size,
                        "r" if num and i else "c" if head and i else "l", None if num and i else ws[i] - (1.2 if not head or i == 0 else 0))
            xx += ws[i]
    if t.note:
        k.htext("mincho", t.note, x + w - 1.5, y + h - 3.6, 2.6, "r", w - 3)
    k.rect(x, y, w, h, .3)


_MARK = re.compile(r"\[(.)\]")


def _tv_tokens(s):
    """文字列を (字, 種類) に。[字][再][新] のような1字は黒地の記号にする。"""
    out, i = [], 0
    while i < len(s):
        m = _MARK.match(s, i)
        out.append((m[1], "mark") if m else (s[i], ""))
        i += 3 if m else 1
    return out


def _tv_wrap(k, font, toks, width, first):
    """字送りで折り返す。1行目はfirstだけ下げる。"""
    lines, cur, x = [], [], first
    for ch, kind in toks:
        w = 1.08 if kind else k.f[font].run(ch)[1]
        if x + w > width and cur and ch not in "、。":
            lines.append(cur)
            cur, x = [], 0.0
        cur.append((ch, kind, x, w))
        x += w
    if cur:
        lines.append(cur)
    return lines


def _tv_line(k, font, line, x, y, size, sx):
    for ch, kind, dx, w in line:
        if kind:
            k.rect(x + dx * size * sx, y + size * .05, size * sx, size * .95, 0, 0)
            k.gray(1)
            k.htext("gothic_b", ch, x + (dx + .06) * size * sx, y + size * .11, size * .84, "l", None, sx)
            k.gray(0)
        else:
            k.htext(font, ch, x + dx * size * sx, y, size, "l", None, sx)


TV_SIZES = (3.2, 3.0, 2.8, 2.6)          # 番組表の字の大きさ。最後の値より小さくはしない
TV_WIDTHS = (1, .9, .8, .72)             # 長体の度合い


def _tv_set(k, title, detail, w, size, sx):
    """番組1つを折り返し、(番組名の行, 説明の行, 要る高さ) を返す。"""
    ew = (w - 1.8) / (size * sx) - .15
    a = _tv_wrap(k, "gothic_b", title, ew, 1.45)
    b = _tv_wrap(k, "mincho", detail, ew / .93, 0) if detail else []
    return a, b, len(a) * size * 1.06 + len(b) * size * .93 * 1.06 + .5


def _tv_cell(k, p, minute, x, y, w, h):
    """番組1つ。入りきらないときは説明を後ろの項目から省く。全部入れば True。"""
    title, parts = _tv_tokens(p.title), p.detail.split("▽") if p.detail else []
    fits = None
    for n in range(len(parts), -1, -1):
        detail = _tv_tokens("▽".join(parts[:n]))
        for size in TV_SIZES if n == len(parts) else TV_SIZES[-1:]:
            for sx in TV_WIDTHS:
                a, b, need = _tv_set(k, title, detail, w, size, sx)
                if need <= h:
                    fits = (size, sx, a, b)
                    break
            if fits:
                break
        if fits:
            break
    if not fits:                                    # 番組名だけでも2行になる短い枠。1行に縮める
        n, a = 0, _tv_wrap(k, "gothic_b", title, 999, 1.45)
        size = max(1.8, min(TV_SIZES[-1], h * .86))
        fits = (size, min(1, (w - 1.8) / ((a[0][-1][2] + 1.2) * size)), a, [])
    size, sx, a, b = fits
    k.htext("gothic", f"{minute:02d}", x + .5, y + .35, size * .92, "l", None, sx)
    yy = y + .3
    for font, ls, z in (("gothic_b", a, 1), ("mincho", b, .93)):
        for ln in ls:
            _tv_line(k, font, ln, x + .7, yy, size * z, sx)
            yy += size * z * 1.06
    return n == len(parts)


def tv_page(k: Ink, channels, x, y, w, h) -> list[str]:
    """番組表。横が放送局、縦が時刻。文字の多い時間帯ほど縦に広く取る。"""
    def mins(t):
        a, b = t.split(":")
        return int(a) * 60 + int(b)
    chans = [(c, sorted(c.programs, key=lambda p: mins(p.time))) for c in channels]
    t0 = min(mins(ps[0].time) for _, ps in chans) // 60 * 60
    t1 = max(mins(ps[-1].time) for _, ps in chans) // 60 * 60 + 60
    hours = (t1 - t0) // 60
    tw, top = 5.6, 8
    cw = (w - 2 * tw) / len(chans)
    # 番組の始まりで縦を区切り、字の入りきらない番組の区間へ、余った高さを少しずつ回す
    marks = sorted({t0 + 60 * i for i in range(hours + 1)} | {mins(p.time) for _, ps in chans for p in ps})
    at = {m: i for i, m in enumerate(marks)}
    cells = []
    for _, ps in chans:
        for p, q in zip(ps, [*ps[1:], None]):
            need = _tv_set(k, _tv_tokens(p.title), _tv_tokens(p.detail), cw, TV_SIZES[-1], TV_WIDTHS[0])[2]
            cells.append((at[mins(p.time)], at[mins(q.time) if q else t1], min(need + .15, (h - top) * .12)))      # 1本だけ長くても、ほかを押しつぶさない
    seg = [(b - a) * (h - top) / (t1 - t0) for a, b in zip(marks, marks[1:])]
    for _ in range(80):
        grow = [1.0] * len(seg)
        for a, b, need in cells:
            r = min(1.3, need / max(.1, sum(seg[a:b])))
            for i in range(a, b):
                grow[i] = max(grow[i], r)
        seg = [v * g for v, g in zip(seg, grow)]
        z = (h - top) / sum(seg)
        seg = [v * z for v in seg]
    acc = [y + top]
    for v in seg:
        acc.append(acc[-1] + v)
    Y = lambda m: acc[at[m]]
    for i in range(hours):
        m, hr = t0 + i * 60, t0 // 60 + i
        for xx in (x, x + w - tw):
            k.rect(xx, Y(m), tw, Y(m + 60) - Y(m), .15, .87 if hr % 2 else 1)
            if hr in (t0 // 60, 12, 24):
                k.htext("gothic", "午前" if hr < 12 else "午後" if hr == 12 else "深夜", xx + .4, Y(m) + 5.4, 2.4, "l", tw - .8)
            k.htext("gothic_h", str(hr if hr <= 12 else hr - 12 if hr <= 24 else hr - 24), xx + .4, Y(m) + .7, 4.6, "c", tw - .8)
    small = []
    for i, (c, ps) in enumerate(chans):
        cx = x + tw + i * cw
        k.rect(cx, y, cw, top, .3, 0)
        k.gray(1)
        k.htext("gothic_h", c.name, cx + 1.5, y + 1.7, 4.8, "c", cw - 3)
        k.gray(0)
        for p, q in zip(ps, [*ps[1:], None]):
            a, b = mins(p.time), mins(q.time) if q else t1
            ya, ph = Y(a), Y(b) - Y(a)
            k.rect(cx, ya, cw, ph, .14)
            if not _tv_cell(k, p, a % 60, cx, ya, cw, ph):
                small.append(f"{c.name} {p.time}「{p.title}」")
        k.line(cx, y, cx, y + h, .35)
    k.rect(x, y, w, h, .5)
    return small


# --- 広告 -----------------------------------------------------------------
def book_ad(k: Ink, ad: Ad, x, y, w, h, i):
    k.rect(x, y, w, h, .12)
    if i % 4 == 1:
        k.rect(x + w * .52, y + 1, w * .48 - 1, h - 2, 0, 0)
        k.gray(1)
    font = ("mincho_h", "gothic_b", "mincho_b", "gothic_h")[i % 4]
    k.vfit(font, ad.title, x + w * .76, y + 2.5, h - 5, w * .42, 1.1)
    k.gray(0)
    k.vfit("gothic_b", ad.lead, x + w * .42, y + 2.5, h * .42, 3.4, 1.1)
    k.vfit("mincho", ad.company, x + w * .42, y + h * .50, h * .46, 3.0, 1.1)
    us = units(ad.body)
    size = min(2.9, w * .12)
    per = max(4, int((h - 5) / size))
    for j in range(0, min(len(us), per * 2), per):
        k.vtext("mincho", us[j:j + per], x + w * .24 - (j // per) * size * 1.35, y + 2.5, size, size)


SNUG = .05         # 縦横比の差がこれ以下なら、枠いっぱいに伸ばしても気にならない
MIN_AD = 24        # 画像の横や下に、別の広告を組める最小の幅と高さ(mm)
MIN_IMAGE = 1500   # 画像広告の最小の面積(mm2)
AD_GAP = 1.2


def image_fit(asp, w, h):
    """画像の比率を保って枠に置く。(幅, 高さ, 収まり方)。

    snug は枠いっぱい。split は残りに別の広告を組める。loose は半端な空きが残る。
    """
    iw, ih = min(w, h * asp), min(h, w / asp)
    if abs(math.log(asp * h / w)) <= SNUG:
        return w, h, "snug"
    rest = max(w - iw, h - ih) - AD_GAP
    return iw, ih, "split" if rest >= MIN_AD else "loose"


def image_ad(k: Ink, ad: Ad, base: Path, x, y, w, h, color=False):
    """枠いっぱいに置く。形が合わないときは、余りを白く残さず地紋で埋める。"""
    iw, ih, how = image_fit(ad.aspect(base), w, h)
    if how != "snug":
        k.pattern(x, y, w, h, "seigaiha", .72, 3.4)
    k.image(base / ad.image, x + (w - iw) / 2, y + (h - ih) / 2, iw, ih, color, stretch=True)
    k.rect(x, y, w, h, .2)


def text_ad(k: Ink, ad: Ad, x, y, w, h, i):
    st = i % 3
    k.rect(x, y, w, h, .5 if st == 0 else .2)
    if st == 0:                                                 # 二重枠。中身は内側の枠より内に置く
        k.rect(x + 1, y + 1, w - 2, h - 2, .1)
        x, y, w, h = x + 1.7, y + 1.7, w - 3.4, h - 3.4
    if w < h * .75 or w < min(48, h * 1.3):                     # 縦長か、横組みでは字が小さくなる枠
        tw = w * .36
        if st == 1:
            k.rect(x + w - tw - 2, y, tw + 2, h, 0, 0)
            k.gray(1)
        k.vfit(("mincho_h", "gothic_h", "mincho_b")[st], ad.title, x + w - tw / 2 - 1.5, y + 3, h - 6, tw * .86, 1.15)
        k.gray(0)
        k.vfit("gothic_b", ad.lead or ad.body, x + w * .42, y + 3, h * .62, w * .17, 1.1)
        k.vfit("mincho_b", ad.company, x + w * .17, y + h * .25, h * .7, w * .18, 1.1)
        return
    # 横長: 片側に紋、反対側に文句、下に社名の帯
    foot = min(h * .24, 15)
    top = h - foot
    pw = min(w * .30, top * .95)
    k.pattern(x + 2, y + 2, pw - 2, top - 3, ("seigaiha", "asanoha", "dots")[st], .62, 3)
    r = min(pw, top) * .34
    cx, cy = x + pw / 2 + 1, y + top / 2 + .5
    for q, g in ((r, 1), (r * .93, 0), (r * .84, 1)):
        k.gray(g)
        k.c.new_path()
        k.c.arc(cx, cy, q, 0, 7)
        k.c.fill()
    k.gray(0)
    mark = next((c for c in ad.company if c not in "株式会社"), "◆")
    k.htext("mincho_h", mark, cx, cy - r * .52, r * 1.04, "c")
    tx, tw = x + pw + 5, w - pw - 9
    f = ("mincho_h", "gothic_h", "mincho_b")[st]
    title = [ad.title]
    if k.f[f].run(ad.title)[1] * top * .2 > tw and "、" in ad.title:
        i = ad.title.index("、") + 1
        title = [ad.title[:i], ad.title[i:].strip()]
    size = min(top * (.34 if len(title) == 1 else .25), 26,
               tw / max(k.f[f].run(t)[1] for t in title) * 1.35)
    ls = min(top * .13, size * .62, 9)
    bs = max(2.7, min(top * .08, size * .36, 5))
    per = max(6, int(tw / bs))
    if len(ad.body) % per == 1:                                 # 句点だけの行を作らない
        per += 1
    nb = math.ceil(len(ad.body) / per)
    used = lambda n: len(title) * size * 1.14 + ls * 2.4 + n * bs * 1.5
    if used(nb) > top - 3:                                      # 入りきらない説明文は載せない
        nb = 0
    yy = y + max(2, (top - used(nb)) / 2)                       # 天地の中央に置く
    for t in title:
        k.htext(f, t, tx, yy, size, "l", tw)
        yy += size * 1.14
    yy += ls * .4
    lw = k.f["gothic_b"].run(ad.lead)[1] * ls
    if ad.lead:
        k.rect(tx, yy, min(lw + 4, tw), ls * 1.45, .2)
        k.htext("gothic_b", ad.lead, tx + 2, yy + ls * .2, ls, "l", tw - 4)
        yy += ls * 2.0
    cut = 0
    while nb and cut < len(ad.body):
        end = cut + per
        while end < len(ad.body) and ad.body[end] in "、。」":      # 行頭に句読点を置かない
            end += 1
        k.htext("mincho", ad.body[cut:end], tx, yy, bs, "l", tw)
        yy += bs * 1.5
        cut = end
    k.rect(x, y + top, w, foot, 0, 0 if st != 0 else .9)
    k.gray(1 if st != 0 else 0)
    k.htext("gothic_h", ad.company, x + 2, y + top + foot * .2, foot * .58, "c", w - 4)
    k.gray(0)
    if st:
        k.rect(x, y, w, h, .3)


def full_ad(k: Ink, ad: Ad, base: Path, x, y, w, h, color=False):
    """全面広告。画像がなければ、大きな縦の文句で組む。"""
    if ad.image:
        image_ad(k, ad, base, x, y, w, h, color)
        return
    foot = 34
    k.pattern(x, y, w, h - foot, "seigaiha", .72, 7)
    parts = [q for q in ad.title.replace("、", "、\n").split("\n") if q]
    size = min(46, (h - foot - 90) / max(len(units(q)) for q in parts), w * .62 / len(parts) / 1.25)
    bw, bh = size * 1.25 * len(parts) + 20, h - foot - 44
    bx, by = x + w * .60 - bw / 2 + 12, y + 22
    k.rect(bx, by, bw, bh, .6, 1)
    k.rect(bx + 2, by + 2, bw - 4, bh - 4, .15)
    for i, q in enumerate(parts):
        k.vtext("mincho_h", q, bx + bw - 10 - size * 1.25 * (i + .5), by + 14 + i * size * .9, size, size)
    if ad.lead:
        k.rect(x + 16, by, 20, bh * .62, 0, 0)
        k.gray(1)
        k.vfit("gothic_h", ad.lead, x + 26, by + 6, bh * .62 - 12, 13, 1.1)
        k.gray(0)
    us, bs = units(ad.body), 6.4
    per = int(bh * .5 / bs)
    n = math.ceil(len(us) / per)
    if us:
        k.rect(x + 42, by + bh * .44, n * bs * 1.7 + 6, bh * .56, 0, 1)
    for i in range(n):
        k.vtext("mincho_b", us[i * per:(i + 1) * per], x + 45 + (n - i - .5) * bs * 1.7, by + bh * .47, bs, bs)
    k.rect(x, y + h - foot, w, foot, 0, 0)
    k.gray(1)
    k.htext("gothic_h", ad.company, x + w / 2, y + h - foot + 8, 18, "c")
    k.gray(0)
    k.rect(x, y, w, h, .5)


class AdPool:
    """広告の棚。枠の形・面・使った回数を見て、最も合うものを選ぶ。

    must(必ず載せる)は紙面下の広告枠へ先に入れる。fill(空いたら載せる)は載らなくてもよい。
    日付で始まりの位置をずらすので、毎日同じ広告ばかりにはならない。
    """

    def __init__(self, ed: Edition, base: Path, sample: bool, color: bool, stock=()):
        self.base, self.color, self.sample = base, color, sample
        self.must = [a for a in [*ed.ads, *stock] if a in ed.ads or a.use == "must"]
        fill = [a for a in stock if a.use != "must"]
        t = ed.date.toordinal()
        turn = lambda q: q[t % len(q):] + q[:t % len(q)] if q else []
        self.fill, self.sam = turn(fill), turn(SAMPLES)
        self.uses, self.onpage, self.log = {}, set(), []
        self.i = self.no = self.used_sample = 0
        self.section = ""

    def begin(self, no, section):
        self.no, self.section, self.onpage = no, section, set()

    def _ok(self, a, style):
        return a.style == style and (not a.sections or self.section in a.sections)

    def _miss(self, a, w, h):
        """枠と画像の形の合わなさ。文字の広告はどの形にも組める。"""
        if not a.image:
            return .25
        asp = a.aspect(self.base)
        iw, ih, how = image_fit(asp, w, h)
        if a.style == "normal" and iw * ih < MIN_IMAGE:      # 小さすぎて読めない
            return 9
        if how == "snug":
            return 0
        if how == "split":                      # 残りは別の広告で埋まる。小さくなりすぎる枠は避ける
            return .2 + .4 * (1 - iw * ih / (w * h)) if a.style == "normal" else abs(math.log(asp * h / w))
        return 2 + abs(math.log(asp * h / w))

    def pick(self, w, h, style="normal", strip=True):
        if strip:
            q = [a for a in self.must if id(a) not in self.uses and self._ok(a, style)]
            if q:
                return min(q, key=lambda a: self._miss(a, w, h))
        best = None
        limit = 1 if style == "normal" else .5
        for tier, q in ((0, self.fill), (6, self.sam if self.sample and style == "normal" else [])):
            for n, a in enumerate(q):
                m = self._miss(a, w, h)
                if not self._ok(a, style) or m > limit:
                    continue
                c = tier + self.uses.get(id(a), 0) * 3 + m * 4 + n * .05 + (30 if id(a) in self.onpage else 0)
                if best is None or c < best[0]:
                    best = (c, a)
        return best and best[1]

    def note(self, a, w, h):
        self.uses[id(a)] = self.uses.get(id(a), 0) + 1
        self.onpage.add(id(a))
        smp = any(a is b for b in (*SAMPLES, *BOOKS, FULL))
        self.used_sample += smp
        self.log.append({"page": self.no, "ad": a.label, "size_mm": [round(w), round(h)]} | ({"sample": True} if smp else {}))

    def put(self, k, x, y, w, h, strip=True):
        self.i += 1
        a = self.pick(w, h, strip=strip)
        if not a:
            k.pattern(x, y, w, h, "seigaiha", .72, 3.4)
            k.rect(x, y, w, h, .2)
            return
        if not a.image:
            text_ad(k, a, x, y, w, h, self.i)
            self.note(a, w, h)
            return
        iw, ih, how = image_fit(a.aspect(self.base), w, h)
        if how != "split":
            image_ad(k, a, self.base, x, y, w, h, self.color)
            self.note(a, w, h)
            return
        # 画像は比率のまま右上に寄せ、残った左か下に別の広告を組む
        image_ad(k, a, self.base, x + w - iw, y, iw, ih, self.color)
        self.note(a, iw, ih)
        if w - iw > h - ih:
            self.put(k, x, y, w - iw - AD_GAP, h, strip)
        else:
            self.put(k, x, y + ih + AD_GAP, w, h - ih - AD_GAP, strip)

    def full(self, k, x, y, w, h):
        a = self.pick(w, h, "full") or (FULL if self.sample else None)
        if a:
            full_ad(k, a, self.base, x, y, w, h, self.color)
            self.note(a, w, h)
        else:
            k.pattern(x, y, w, h, "seigaiha", .72, 7)

    def strip(self, k, x, y, w, h, front, rows):
        gap = AD_GAP
        waiting = [a for a in self.must if id(a) not in self.uses and self._ok(a, "normal")]
        if front and not waiting:                              # 三八つ(書籍広告の8分割)
            books = [a for a in [*self.must, *self.fill] if self._ok(a, "book") and not a.image]
            books = (books + (BOOKS if self.sample else []))[:8]
            if len(books) == 8:
                u = w / 8
                for i, a in enumerate(books):
                    book_ad(k, a, x + w - (i + 1) * u, y, u, h, i)
                    self.note(a, u, h)
                return
        tiers = max(1, round(h / 72))                           # 1つの枠が縦に間延びしない高さに分ける
        th = (h - gap * (tiers - 1)) / tiers
        for t in range(tiers):
            split = [[1], [.5, .5], [.62, .38]][(t + (0 if front else 1)) % 3]
            if len(waiting) >= 2 and (front or len(waiting) > 2 * tiers):
                split = [1 / 3] * 3 if len(waiting) > 2 else [.5, .5]
            xx = x + w
            for r in split:
                ww = w * r - gap * (len(split) - 1) / len(split)
                self.put(k, xx - ww, y + t * (th + gap), ww, th)
                xx -= ww + gap

    def small(self, k, x, y, w, h):
        """記事の間にできた枠。棚の fill から選ぶ。"""
        if w < 14:
            k.pattern(x + 1, y, w - 2, h, "seigaiha", .5, 2.2)
            k.rect(x + 1, y, w - 2, h, .1)
        else:
            self.put(k, x, y, w, h, strip=False)
