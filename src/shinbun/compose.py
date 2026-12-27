"""原稿 → 面ごとの割り付け → PDF。"""
from __future__ import annotations
import math
import time
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageOps
from . import furniture as fu, guide, ink
from .ink import Font, Ink, find_font
from .layout import Item, Place, Solver
from .model import Article, Config, Edition, PageSpec, Table, load_ads
from .sections import Section, table as section_table
from .text import Body, fit_line, make_body, units, break_par

FONTS = {"mincho_b": "NotoSerifCJK-Bold.ttc", "mincho_h": "NotoSerifCJK-Black.ttc",
         "gothic": "NotoSansCJK-Medium.ttc", "gothic_b": "NotoSansCJK-Bold.ttc", "gothic_h": "NotoSansCJK-Black.ttc"}
SIDE = 7           # 題字まわりの幅(行)


@dataclass
class Fixed:
    """位置の決まった部品。a段目からk段、右からs行目〜e行目。"""
    kind: str          # masthead | side | column | editorial | comic | table
    a: int
    k: int
    s: int
    e: int
    data: object = None


class Unfinished(Exception):
    """決めた時間の中で、割り付けの案を比べ終えられなかった。"""


class Memo:
    """書きながら何度も組み直すときに、前に求めた割り付けを使い回す。

    割り付けは見出しと行数で決まるので、行数の変わらない直しでは探索がいらない。
    draftなら、案を比べずに前回と同じ形で素早く組む。そうでなければ、結果はMemoを使わないときと同じになる。
    """

    def __init__(self, size: int = 400):
        self.size, self.found, self.shape = size, {}, {}
        self.draft, self.until, self.settled = False, None, True

    def start(self, draft: bool = False, seconds: float | None = None):
        self.draft, self.settled = draft, True
        self.until = time.monotonic() + seconds if seconds else None

    def solve(self, key, make):
        if key in self.found:
            self.found[key] = self.found.pop(key)      # 使ったものほど長く残す
            return self.found[key]
        if self.until and time.monotonic() > self.until:
            raise Unfinished
        while len(self.found) >= self.size:
            self.found.pop(next(iter(self.found)))
        self.found[key] = make()
        return self.found[key]


@dataclass
class Page:
    no: int
    name: str
    st: Section
    cfg: Config
    items: list
    places: tuple
    rows: int          # 記事に使う段数
    fixed: list


@lru_cache(maxsize=None)
def _font(path: str, embed: bool) -> Font:
    return Font(path)


def load_fonts(cfg: Config) -> dict[str, Font]:
    names = {"mincho": cfg.body_font, **FONTS}
    path = {k: find_font(v, cfg.font_dir) for k, v in names.items()}
    miss = sorted({names[k] for k, v in path.items() if not v})
    if miss:
        raise FileNotFoundError(f"書体がありません: {', '.join(miss)}。`shinbun fonts` で取得できます")
    return {k: _font(v, bool(ink._libs)) for k, v in path.items()}


@lru_cache(maxsize=None)
def is_graphic(path: Path) -> bool:
    """図表なら切り抜かない。縁の大半が白なら図表とみなす。"""
    with Image.open(path) as im:
        g = im.convert("L").resize((60, 60))
    px = g.load()
    edge = [px[x, y] for i in range(60) for x, y in ((i, 59), (0, i), (59, i))]
    return sum(v > 244 for v in edge) > len(edge) * 0.7


def _item(a: Article, cfg: Config, base: Path) -> Item:
    asp = None
    if a.photo:
        with Image.open(base / a.photo.path) as im:
            w, h = ImageOps.exif_transpose(im).size
        asp = w / h
    return Item(a, make_body(a.body, cfg.chars, cfg.digits), asp)


def _page_cfg(cfg: Config, st: Section) -> Config:
    """型に合わせて段数を変える。版面の高さは変えず、1行の字数で合わせる。"""
    if not st.rows_delta:
        return cfg
    rows = max(7, cfg.rows + st.rows_delta)
    pitch = cfg.rows * cfg.row_pitch / rows
    return cfg.model_copy(update={"rows": rows, "row_pitch": pitch, "chars": int((pitch - 2.6) / cfg.char_h)})


def _split_long(a: Article, cfg: Config) -> tuple[Article, Article | None]:
    """1つの面に長すぎる記事は、段落の切れ目で次の面へ続ける。"""
    cap = int(cfg.rows * cfg.lines * 0.36)
    ps = [p for p in a.body.split("\n") if p.strip()]
    size = lambda t: make_body(t, cfg.chars, cfg.digits).nmax
    if size(a.body) <= cap or len(ps) < 2:
        return a, None
    i = 1
    while i < len(ps) - 1 and size("\n".join(ps[:i + 1])) < cap:
        i += 1
    tail = a.model_copy(update={
        "id": f"{a.id}+", "body": "\n".join(ps[i:]), "photo": None, "priority": max(2, a.priority),
        "headline": a.subheads[-1] if a.subheads else a.headline,
        "subheads": [f"「{a.headline.replace('　', ' ')}」の続き"]})
    return a.model_copy(update={"body": "\n".join(ps[:i]) + "\n(続きは別面)"}), tail


def table_size(t: Table, cfg: Config) -> tuple[int, int]:
    """表の (段数, 行数換算の幅)。"""
    grid = [t.columns, *t.rows] if t.columns else t.rows
    n = max(len(r) for r in grid)
    em = lambda x: sum(1 if ord(c) > 255 else .56 for c in x)
    w = sum(max(em(r[i]) if i < len(r) else 0 for r in grid) * 3.0 + 2.4 for i in range(n)) + 4
    w = max(w, em(t.title) * 3.6 + 6)
    k = min(4, math.ceil((9 + len(grid) * 4.6 + (4 if t.note else 0)) / cfg.row_pitch))
    return k, min(30, max(10, math.ceil(w / cfg.line_pitch)))


def _editorial(a: Article, cfg: Config, k: int = 3):
    b = make_body(a.body, cfg.chars, cfg.digits)
    return 3 + 3 + math.ceil(b.nmax / k), b


def _inner_fixed(name: str, ed: Edition, cfg: Config, left: list[Article]) -> tuple[list[Fixed], list[str]]:
    """面の型で位置が決まっている部品。左上に漫画、左下に表、右上に社説。"""
    W, out, done = cfg.lines, [], []
    if ed.comic and ed.comic.section == name:
        with Image.open(ed._base / ed.comic.path) as im:
            asp = im.width / im.height
        w = min(13, max(7, math.ceil(((4 * cfg.row_pitch - 9) * asp + 2) / cfg.line_pitch)))
        out.append(Fixed("comic", 0, 4, W - w, W, ed.comic))
    e = W
    ts = [t for t in ed.tables if t.section == name]
    for t in ts:
        k, w = table_size(t, cfg)
        if e - w < W * .4:
            raise ValueError(f"{name}面の表が多すぎて並びません(「{t.title}」)。列か表を減らしてください")
        out.append(Fixed("table", -k, k, e - w, e, t))
        e -= w
    for a in left:
        if a.kind == "editorial":
            w, b = _editorial(a, cfg)
            if w <= W * .62:
                out.append(Fixed("editorial", 0, 3, 0, w, (a, b)))
                done.append(a.id)
            break
    return out, done


def _front_fixed(ed: Edition, cfg: Config, cols: list[Article]) -> tuple[list[Fixed], list[str]]:
    W = cfg.lines
    side = 2 if len(ed.weather) >= 3 else 1
    out, done = [Fixed("masthead", 0, 3, 0, SIDE), Fixed("side", 3, side, 0, SIDE)], []
    if cols:
        ls = break_par(_column_units(cols[0], cfg), cfg.chars)
        w = 4 + math.ceil(len(ls) / 2)
        if w <= W - 12:
            out.append(Fixed("column", -2, 2, W - w if W - w >= 14 else 0, W, (cols[0], ls)))
            done.append(cols[0].id)
    return out, done


def _solve_page(no, name, st, left, ed, cfg, base, seed, memo) -> tuple[Page, list[Article]]:
    """1つの面を組み、(面, 残った記事) を返す。"""
    pc = _page_cfg(cfg, st)
    W, R, front = pc.lines, pc.rows, no == 1
    if front:
        fixed, done = _front_fixed(ed, pc, [a for a in left if a.kind == "column"])
    else:
        fixed, done = _inner_fixed(name, ed, pc, left)
    arts = [a for a in left if a.id not in done]
    arts = [a.model_copy(update={"kind": "box"}) if a.kind in ("column", "editorial") else a for a in arts]
    arts.sort(key=lambda a: (a.priority, a.kind == "box"))
    lead = next((i for i, a in enumerate(arts) if a.kind == "news"), None)
    if lead is not None:
        a = arts.pop(lead)
        arts.insert(0, a.model_copy(update={"priority": min(a.priority, st.lead)}))
    if not arts:                                   # 固定の部品だけの面。残りは広告になる
        r = max([f.k if f.a >= 0 else 0 for f in fixed] + [f.k for f in fixed if f.a < 0] + [2])
        arts = []
    orig = {a.id: a for a in arts}
    tails = {}
    items = []
    for a in arts:
        h, t = _split_long(a, pc)
        items.append(_item(h, pc, base))
        if t:
            tails[a.id] = t
    area = sum(f.k * (f.e - f.s) for f in fixed)
    need = area + sum(i.body.nmax + (12 if i.art.priority > 2 else 22) * st.head_scale ** 2 + (18 if i.aspect else 0) for i in items)
    if front:
        opts = [2, 3] if need > (R - 2) * W else [2, 3, 4]
    else:
        t = R - math.ceil(need / W)
        opts = sorted({max(st.min_ads, min(R - 2, t + d)) for d in (-1, 0, 1)})
    fits = not front and need <= (R - st.min_ads) * W * 1.02      # 残り全部がこの面に入りそうか

    sig = memo and repr([(i.art.kind, i.art.priority, i.art.headline, i.art.subheads, i.aspect,
                          [(len(a), len(b)) for a, b in i.body.alts]) for i in items] + [pc, seed, fits])

    def attempt(plan_):
        ad, scale, bonus = plan_
        sty = replace(st, head_scale=st.head_scale * scale, photo_bonus=st.photo_bonus + bonus)
        r = R - ad
        at = lambda f: f.a if f.a >= 0 else r + f.a
        fx = [Fixed(f.kind, at(f), f.k, f.s, f.e, f.data) for f in fixed]
        p0, lim = [0] * r, [W] * r
        for f in fx:
            if f.a < 0 or f.a + f.k > r:
                if f.kind != "side" or f.a >= r:
                    return None
                f.k = r - f.a
            for d in range(f.a, f.a + f.k):
                if f.s == 0:
                    p0[d] = max(p0[d], f.e)
                else:
                    lim[d] = min(lim[d], f.s)
        for i, f in enumerate(fx):
            for g in fx[:i]:
                if f.a < g.a + g.k and g.a < f.a + f.k and f.s < g.e and g.s < f.e:
                    return None                    # 部品どうしが重なる
        if any(0 < l - q < 6 or l < q for q, l in zip(p0, lim)):
            return None
        blocks = [(f.a, f.k, f.s, f.e) for f in fx]
        find = lambda: Solver(items, pc, r, p0, lim, blocks, sty, seed, last=fits).solve()
        s = memo.solve((sig, r, *p0, *lim, *blocks, repr(sty)), find) if memo else find()
        return s and (s[0] + 6 * abs(ad - 2) + 30 * (scale - 1) + 4 * bonus, s, r, fx, plan_)
    # 端数は小広告で埋める前に、見出しと写真の大きさで吸収する
    flex = [(1.0, 0), (1.12, 0), (1.25, 0)] + ([(1.0, 1), (1.12, 1)] if any(i.aspect for i in items) else [])
    plans = [(ad, *f) for ad in opts for f in flex]
    done_ = []
    if memo and memo.draft:                        # 前回の形、だめなら組める形を1つだけ使う
        was = memo.shape.get(no)
        done_ = [next((x for x in map(attempt, sorted(plans, key=lambda q: q != was)) if x), None)]
        done_, memo.settled = [x for x in done_ if x], False
    done_ = done_ or [x for x in map(attempt, plans) if x]
    if not done_:
        done_ = [x for x in (attempt((ad, 1.0, 0)) for ad in range(st.min_ads, R - 1) if ad not in opts) if x]
    if not done_:
        who = f"「{arts[0].headline}」を" if arts else ""
        raise ValueError(f"{who}{no}面({name})に置けません。見出しを短くするか、本文を段落に分けてください")
    _, sol, r, fx, shape = min(done_, key=lambda x: x[0])
    if memo:
        memo.shape[no] = shape
    rest = []
    for i, it in enumerate(items):
        if i not in sol[2]:
            rest.append(orig[it.art.id])
        elif it.art.id in tails:
            rest.append(tails[it.art.id])
    return Page(no, name, st, pc, items, sol[3], r, fx), rest


def plan(ed: Edition, cfg: Config, base: Path, seed: int = 0, memo: Memo | None = None) -> list[Page]:
    secs = section_table(cfg.sections)
    ed._base = base
    presets = {q.name: q.preset or q.name for q in ed.pages}
    for name, pre in presets.items():
        if pre not in secs:
            raise ValueError(f"面の型「{pre}」はありません。使えるもの: {'、'.join(secs)}")
    groups: dict[str, list[Article]] = {}
    for a in ed.articles:
        name = "1面" if a.section is None else a.section
        if name not in presets and name not in secs:
            raise ValueError(f"「{a.headline}」の面「{name}」はありません。使えるもの: {'、'.join(secs)}")
        groups.setdefault(name, []).append(a)
    front = groups.pop("1面", [])
    if all(a.kind in ("column", "editorial") for a in front):      # コラムしかなければ、それを記事として組む
        front = [a.model_copy(update={"kind": "news", "priority": 1}) for a in front or groups.pop(next(iter(groups)))]
    order = [q.name for q in ed.pages if q.name != "1面"]
    kind = lambda n: secs[presets.get(n, n)].kind
    for n in [*secs, *groups]:
        if n in groups and n not in order:
            order.append(n)
    if ed.tv and "テレビ" not in map(lambda n: presets.get(n, n), order):
        order.append("テレビ")

    page, rest = _solve_page(1, "1面", secs["1面"], front, ed, cfg, base, seed, memo)
    pages = [page]
    if rest:                                       # 1面に入らなかった記事は総合面へ
        groups["総合"] = rest + groups.get("総合", [])
        if "総合" not in order:
            order.insert(0, "総合")
    news = [n for n in order if kind(n) == "news" and groups.get(n)]
    for part in [*ed.tables, *([ed.comic] if ed.comic else [])]:
        if part.section not in news:               # 載せる面に記事がなければ、最後の記事面へ移す
            if not news:
                raise ValueError(f"「{part.title or '四コマ漫画'}」を載せる面がありません。{part.section}面の記事を足してください")
            part.section = news[-1]
    for n in order:
        st = secs[presets.get(n, n)]
        if st.kind != "news":
            if st.kind == "ad" or ed.tv:
                pages.append(Page(len(pages) + 1, n, st, cfg, [], (), cfg.rows, []))
            continue
        left, first = groups.get(n, []), True
        while left:
            if len(pages) >= cfg.max_pages:
                raise ValueError(f"{cfg.max_pages}面に収まりません。max_pages を増やすか記事を減らしてください")
            pg, left = _solve_page(len(pages) + 1, n, st, left, ed if first else ed.model_copy(update={"tables": [], "comic": None}),
                                   cfg, base, seed, memo)
            pages.append(pg)
            first = False
    return pages


def _column_units(a: Article, cfg: Config):
    ps = [p.strip().lstrip("　") for p in a.body.split("\n") if p.strip()]
    return [u for i, p in enumerate(ps) for u in units(("▼" if i else "　") + p, cfg.digits)]


class Painter:
    def __init__(self, ed, cfg: Config, base, out, fonts):
        self.ed, self.cfg, self.base = ed, cfg, base
        self.whole = cfg                       # 紙面全体の設定。cfgはページごとに入れ替わる
        self.k = Ink(out, cfg.page_w, cfg.page_h, fonts)
        self.x0 = (cfg.page_w - cfg.lines * cfg.line_pitch) / 2
        self.ads = fu.AdPool(ed, base, cfg.sample_ads, False, load_ads(base / cfg.ads_dir))
        self.notes = []

    def X(self, l): return self.x0 + (self.cfg.lines - l) * self.cfg.line_pitch
    def Y(self, d): return self.cfg.top + d * self.cfg.row_pitch

    def inset(self, a, k):
        """枠の内側に字を収めるための (上端, 段の高さ, 字の高さ)。必要なら字を平たくする。"""
        c = self.cfg
        pitch = (k * c.row_pitch - 7.2) / k
        return self.Y(a) + 3.6, pitch, min(c.char_h, (pitch - 1.8) / c.chars)

    def text(self, lines, starts, ends, a, shift=0.0, inset=None):
        c, i = self.cfg, 0
        y0, pitch, ch = inset or (self.Y(a), c.row_pitch, c.char_h)
        gap = pitch - c.chars * ch
        for d, (s, e) in enumerate(zip(starts, ends)):
            for l in range(s, e):
                if i >= len(lines):
                    return
                ln, last = lines[i]
                i += 1
                x = self.X(l + shift) - c.line_pitch / 2
                y = y0 + d * pitch + gap / 2
                for u, pos, adv in fit_line(ln, c.chars, last):
                    self.k.unit("mincho", u, x, y + pos * ch, c.char_w, ch, adv)

    def heads(self, q: Place, art: Article, style: int, y, av):
        """縦見出し。字は段の高さに合わせて長体・平体に変形する。"""
        k, hd = self.k, q.head
        wt = hd.w * self.cfg.line_pitch
        tot = sum(c[1] * 1.07 for c in hd.cols) + 1.0 * (len(hd.cols) - 1)
        x = self.X(q.s) - max(1.2, (wt - tot) * .6)
        pr = art.priority
        pair = {"gothic": [("gothic_h", "mincho_b")] * 2, "mincho": [("mincho_h", "gothic_b"), ("mincho_h", "mincho_b")]}
        mf, sf = pair.get(self.st.font, [("gothic_h", "mincho_b"), ("mincho_h", "gothic_b")])[(style + (pr == 2)) % 2]
        if pr == 4:
            mf = "gothic_b"
        rev = pr == 3 and style % 5 == 2
        mains = [units(s, self.cfg.digits) for s, _, m in hd.cols if m]
        nmax = max((sum(u.adv for u in m) for m in mains), default=1)
        nm = 0
        for s, w, main in hd.cols:
            cx = x - w * 1.07 / 2
            if main:
                if rev:
                    k.rect(cx - w * .58, y - .6, w * 1.16, av + 1.2, 0, 0)
                    k.gray(1)
                n = sum(u.adv for u in mains[nm])
                full = av if len(mains) == 1 else av * .93
                ln = full * max(n, nmax * .72) / nmax          # 2行は同じ大きさの字で組む
                off = av - ln if nm else 0                     # 2行目は下げて段差をつける
                k.vfit(mf, s, cx, y + off, ln, w, 1.3, self.cfg.digits, cap=full / nmax)
                k.gray(0)
                nm += 1
            else:
                k.vfit(sf, s, cx, y + av * .12, av * .88, w, 1.25, self.cfg.digits)
            x -= w * 1.07 + 1.0

    def photo(self, ph, art, inset=None):
        a, r, l, w = ph
        k = self.k
        x, y = self.X(l + w) + 1, self.Y(a) + 1.6
        W, H = w * self.cfg.line_pitch - 2, r * self.cfg.row_pitch - 3.2
        if inset:
            y, H = inset[0] + .6, r * inset[1] - 1.8
        cap = art.photo.caption
        ch = 0
        if cap:
            tw = k.f["gothic"].run(cap)[1] * 2.75
            ch = 4.0 if tw <= W * 1.15 else 7.4
        k.image(self.base / art.photo.path, x, y, W, H - ch, self.cfg.color, contain=is_graphic(self.base / art.photo.path))
        if cap:
            half = len(cap) if ch < 5 else math.ceil(len(cap) / 2)
            for i in range(0, len(cap), half):
                k.htext("gothic", cap[i:i + half], x, y + H - ch + .9 + (i // half) * 3.3, 2.75, "l", W)

    def news(self, q: Place, it: Item, style):
        k, c, art = self.k, self.cfg, it.art
        top = 0
        if q.head.banner:
            top = 1
            x1, x0 = self.X(q.s) - .8, self.X(q.s + q.head.banner) + .6
            y, h = self.Y(0) + 1.8, c.row_pitch - 3.4
            two = len(art.subheads) > 1
            bh = h * .70 if two else h
            k.rect(x0, y, x1 - x0, bh, 0, 0)
            k.gray(1)
            k.htext("gothic_h", art.headline.replace("　", " "), x0 + 3, y + bh * .1, bh * .8, "j", x1 - x0 - 6)
            k.gray(0)
            if two:
                k.htext("mincho_b", art.subheads[0].replace("　", " "), x0 + 2, y + bh + 1.6, h - bh - 2, "j", x1 - x0 - 4)
        y = self.Y(q.a + top) + 2.5
        self.heads(q, art, style, y, q.head.rows * c.row_pitch - 5)
        if q.photo:
            self.photo(q.photo, art)
        self.text(it.body.at(q.n), q.starts[top:], q.stops[top:], q.a + top)

    def frame(self, x0, y, x1, h):
        """二重枠。中身を描き終えてから呼び、線が隠れないようにする。"""
        self.k.rect(x0, y, x1 - x0, h, .45)
        self.k.rect(x0 + 1, y + 1, x1 - x0 - 2, h - 2, .12)

    def box(self, q: Place, it: Item, style):
        k, c = self.k, self.cfg
        x0, x1 = self.X(q.ends[0]) + 1, self.X(q.s) - 1
        y, h = self.Y(q.a) + 1, q.k * c.row_pitch - 2
        ins = self.inset(q.a, q.k)
        hw = q.head.w * c.line_pitch - 1.6                  # 見出しの地紋。内側の線から少し離す
        k.pattern(x1 - 1.6 - hw, y + 1.6, hw, h - 3.2, ("asanoha", "dots", "seigaiha")[style % 3], .72, 2.6)
        tot = sum(z[1] * 1.1 for z in q.head.cols)
        x = x1 - 1.6 - (hw - tot) / 2
        for s, w, main in q.head.cols:
            av = (h - 10) * (1 if main else .85)
            yy = y + h - 5 - av
            k.rect(x - w * 1.1, yy - 1, w * 1.1, av + 2, 0, 1)
            k.vfit("mincho_h" if main else "gothic_b", s, x - w * .55, yy, av, w * .96, 1.25, c.digits)
            x -= w * 1.1
        if q.photo:
            a, r, l, w = q.photo
            self.photo((a, r, l + .5, w), it.art, ins)
        self.text(it.body.at(q.n), q.starts, tuple(min(t, e - 1) for t, e in zip(q.stops, q.ends)), q.a, .5, ins)
        for d in range(1, q.k):
            yy = ins[0] + d * ins[1]
            left = self.X(q.photo[2] + .5) + 1 if q.photo and d < q.photo[1] else x0 + 2.4
            k.line(left, yy, self.X(q.starts[d] + .5), yy, .08)
        self.frame(x0, y, x1, h)

    def side(self, f, pages):
        idx = [(p.no, next((p.items[q.art].art.headline for q in p.places if q.art >= 0), p.name)) for p in pages[1:]]
        idx = idx or [(1, a.headline) for a in self.ed.articles[:3]]
        fu.side_panel(self.k, self.ed.weather, idx, self.X(f.e) + 1.2, self.Y(f.a) + .5,
                      f.e * self.cfg.line_pitch - 1.2, f.k * self.cfg.row_pitch - 1.5)

    def masthead(self, f, pages):
        fu.masthead(self.k, self.ed, self.X(f.e) + 1.2, self.Y(0) + 1, f.e * self.cfg.line_pitch - 1.2, f.k * self.cfg.row_pitch - 2)

    def _label(self, s, x0, x1, y, h):
        """コラム名や「社説」の札。"""
        k, tw = self.k, x1 - x0
        k.pattern(x0, y, tw, h, "asanoha", .6, 2.4)
        ph = min(h - 12, len(s) * 13)
        k.rect(x0 + tw * .16, y + (h - ph) / 2 - 2, tw * .68, ph + 4, .2, 1)
        k.vfit("mincho_h", s, x0 + tw / 2, y + (h - ph) / 2, ph, tw * .58, 1.2)
        k.rect(x0, y, tw, h, .2)

    def column(self, f, pages):
        c = self.cfg
        art, ls = f.data
        x0, x1 = self.X(f.e), self.X(f.s) - 1
        y, h = self.Y(f.a) + 1, f.k * c.row_pitch - 2
        tw = 2.6 * c.line_pitch
        self._label(art.headline, x1 - tw, x1, y, h)
        per = math.ceil(len(ls) / f.k)
        st = f.s + 3
        ins = self.inset(f.a, f.k)
        self.text([(l, i == len(ls) - 1) for i, l in enumerate(ls)], (st,) * f.k, (st + per,) * f.k, f.a,
                  (f.e - f.s - 3.5 - per) / 2, ins)
        for d in range(1, f.k):
            self.k.line(x0 + 2, ins[0] + d * ins[1], x1 - tw - 1.5, ins[0] + d * ins[1], .08)
        self.k.rect(x0, y, x1 - x0, h, .3)

    def editorial(self, f, pages):
        k, c = self.k, self.cfg
        art, body = f.data
        x0, x1 = self.X(f.e) + 1, self.X(f.s)
        y, h = self.Y(f.a) + 1, f.k * c.row_pitch - 2
        tw = 2.4 * c.line_pitch
        self._label("社説", x1 - tw, x1, y, h)
        k.vfit("mincho_h", art.headline, x1 - tw - 1.6 * c.line_pitch, y + 4, h - 8, 10.5, 1.2, c.digits)
        ins = self.inset(f.a, f.k)
        per = math.ceil(body.nmax / f.k)
        st = f.s + 5
        self.text(body.at(body.nmax), (st,) * f.k, (st + per,) * f.k, f.a, .5, ins)
        for d in range(1, f.k):
            k.line(x0 + 2, ins[0] + d * ins[1], self.X(st + .4), ins[0] + d * ins[1], .08)
        k.rect(x0, y, x1 - x0, h, .3)

    def comic(self, f, pages):
        m = f.data
        x, y = self.X(f.e), self.Y(f.a) + 1
        w, h = (f.e - f.s) * self.cfg.line_pitch - 2, f.k * self.cfg.row_pitch - 2
        fu._bar(self.k, m.title or "四コマ漫画", x, y, w, 6)
        foot = 4.5 if m.author else 0
        self.k.image(self.base / m.path, x, y + 6.6, w, h - 6.6 - foot, self.cfg.color, contain=True, border=False)
        if m.author:
            self.k.htext("gothic", m.author, x + w, y + h - 3.8, 3, "r")
        self.k.rect(x, y, w, h, .2)

    def table(self, f, pages):
        fu.data_table(self.k, f.data, self.X(f.e) + (0 if f.e == self.cfg.lines else 1), self.Y(f.a) + 1,
                      (f.e - f.s) * self.cfg.line_pitch - (1.5 if f.e == self.cfg.lines else 2.5), f.k * self.cfg.row_pitch - 2)

    def rules(self, pg: Page):
        """段罫と記事の境目。

        同じ記事の中の段罫は細く短く、記事どうしの境目は太めの線でひと続きに引いて、
        どこまでが1本の記事かを形で分かるようにする。
        """
        W, R = self.cfg.lines, pg.rows
        g = [[None] * W for _ in range(R)]

        def fill(a, k, s, e, v):
            for d in range(a, a + k):
                for l in range(max(0, s), min(W, e)):
                    g[d][l] = v
        for f in pg.fixed:
            fill(f.a, f.k, f.s, f.e, ("x", f.kind))
        for i, q in enumerate(pg.places):
            if q.kind != "news":
                fill(q.a, q.k, q.s, q.ends[0], ("x", i))
                continue
            t = 1 if q.head.banner else 0
            for d, (s, e) in enumerate(zip(q.starts, q.ends)):
                fill(q.a + d, 1, s, e, ("t", i))
            if t:
                fill(q.a, 1, q.s, q.ends[0], ("b", i))
            fill(q.a + t, q.head.rows, q.s, q.s + q.head.w, ("h", i))
            if q.photo:
                a, r, l, w = q.photo
                fill(a, r, l, l + w, ("p", i))
        k = self.k
        for d in range(1, R):
            run, kind = 0, None
            for l in range(W + 1):
                now = None
                if l < W:
                    u, v = g[d - 1][l], g[d][l]
                    if u and v and "x" not in (u[0], v[0]):
                        now = "edge" if u[1] != v[1] else "in" if u != v or u[0] == "t" else None
                if now != kind:
                    if kind == "edge":
                        k.line(self.X(run), self.Y(d), self.X(l), self.Y(d), .28)
                    elif kind == "in":
                        k.line(self.X(run) - 1.1, self.Y(d), self.X(l) + 1.1, self.Y(d), .07)
                    run, kind = l, now
        for d in range(R):
            for l in range(1, W):
                u, v = g[d][l - 1], g[d][l]
                if u and v and u[1] != v[1] and "x" not in (u[0], v[0]):
                    k.line(self.X(l), self.Y(d) - .14, self.X(l), self.Y(d + 1) + .14, .28)

    def page(self, pg: Page, pages):
        k, c, ed = self.k, self.cfg, self.ed
        W = c.lines * c.line_pitch
        k.gray(1)
        k.c.paint()
        k.gray(0)
        self.cfg, self.st = pg.cfg.model_copy(update={"color": self.whole.in_color(pg.no)}), pg.st
        self.ads.color = self.cfg.color
        self.ads.begin(pg.no, pg.name)
        c = pg.cfg
        fu.running_head(k, ed, pg.no, self.x0, c.top - 2, W, pg.name, pg.st.plate)
        if pg.st.kind == "tv":
            bad = fu.tv_page(k, ed.tv, self.x0, c.top + 1, W, c.rows * c.row_pitch - 1)
            if bad:
                self.notes.append(f"番組表: 枠が狭く、説明を省いた番組が{len(bad)}本あります: {'、'.join(bad[:5])}{' ほか' if len(bad) > 5 else ''}")
            return k.page()
        if pg.st.kind == "ad":
            self.ads.full(k, self.x0, c.top + 1, W, c.rows * c.row_pitch - 1)
            return k.page()
        self.rules(pg)
        for i, q in enumerate(pg.places):
            if q.kind == "fill":
                self.ads.small(k, self.X(q.ends[0]) + .8, self.Y(q.a) + 1, (q.ends[0] - q.s) * c.line_pitch - 1.6,
                               q.k * c.row_pitch - 2)
            else:
                getattr(self, q.kind)(q, pg.items[q.art], i + pg.no)
        for f in pg.fixed:
            getattr(self, f.kind)(f, pages)
        y = self.Y(pg.rows) + 1.2
        self.ads.strip(k, self.x0, y, W, self.Y(c.rows) - y, pg.no == 1, c.rows - pg.rows)
        k.page()


def _areas(pages: list[Page]) -> list[dict]:
    """記事ごとの場所。段ごとの四角を、紙面の幅と高さに対する割合で表す。題字のまわりはidが空。"""
    out = []
    for pg in pages:
        c = pg.cfg
        x0 = (c.page_w - c.lines * c.line_pitch) / 2

        def add(id_, a, s, ends):
            out.append({"id": id_, "page": pg.no, "rects": [
                [round(v, 4) for v in ((x0 + (c.lines - e) * c.line_pitch) / c.page_w, (c.top + (a + d) * c.row_pitch) / c.page_h,
                                       (e - s) * c.line_pitch / c.page_w, c.row_pitch / c.page_h)] for d, e in enumerate(ends)]})
        for q in pg.places:
            if q.art >= 0:
                add(pg.items[q.art].art.id, q.a, q.s, q.ends)
        for f in pg.fixed:
            if f.kind in ("column", "editorial"):
                add(f.data[0].id, f.a, f.s, [f.e] * f.k)
            elif f.kind in ("masthead", "side"):
                add("", f.a, f.s, [f.e] * f.k)
    return out


def build(ed: Edition, cfg: Config, base: Path, out: Path | None, seed: int = 0,
          memo: Memo | None = None, areas: bool = False) -> dict:
    """組んで結果を返す。outがNoneなら割り付けだけ(字数確認用)。"""
    for a in ed.articles:
        if a.photo and not (base / a.photo.path).exists():
            raise FileNotFoundError(f"写真がありません: {base / a.photo.path}")
    for ad in ed.ads:
        if ad.image and not (base / ad.image).exists():
            raise FileNotFoundError(f"広告画像がありません: {base / ad.image}")
    if ed.comic and not (base / ed.comic.path).exists():
        raise FileNotFoundError(f"漫画の画像がありません: {base / ed.comic.path}")
    ed = ed.model_copy(deep=True)
    pages = plan(ed, cfg, base, seed, memo)
    rep = {"pages": len(pages), "sections": [p.name for p in pages], "articles": [], "warnings": []}
    rep["ready"], rep["advice"] = guide.review(pages, cfg)
    if areas:
        rep["areas"] = _areas(pages)
    for pg in pages:
        for q in pg.places:
            if q.art >= 0:
                it = pg.items[q.art]
                rep["articles"].append({"id": it.art.id, "page": pg.no, "headline": it.art.headline,
                                        "row": q.a + 1, "rows": q.k, "headline_rows": q.head.rows,
                                        "lines": q.n, "squeezed_lines": max(0, it.body.nmax - q.n)})
                lost = len(it.art.subheads) - {1: 3, 2: 3, 3: 2, 4: 1}[it.art.priority] if q.kind == "news" else len(it.art.subheads) - 1
                if lost > 0:
                    rep["warnings"].append(f"「{it.art.headline}」の脇見出しを{lost}本省きました")
        for f in pg.fixed:
            if f.kind in ("column", "editorial"):
                n = len(f.data[1]) if f.kind == "column" else f.data[1].nmax
                rep["articles"].append({"id": f.data[0].id, "page": pg.no, "headline": f.data[0].headline,
                                        "row": f.a + 1, "rows": f.k, "lines": n})
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        pt = Painter(ed, cfg, base, out, load_fonts(cfg))
        for pg in pages:
            pt.page(pg, pages)
        pt.k.surface.finish()
        rep["pdf"] = str(out)
        rep["ads"] = pt.ads.log
        rep["ads_unused"] = [a.label for a in [*pt.ads.must, *pt.ads.fill] if id(a) not in pt.ads.uses]
        rep["warnings"] += pt.notes
        for a in pt.ads.must:
            if id(a) not in pt.ads.uses:
                rep["warnings"].append(f"必ず載せる広告「{a.label}」の枠がありませんでした")
        if pt.ads.used_sample:
            rep["warnings"].append(f"架空の見本広告を{pt.ads.used_sample}枠使いました(sample_ads=falseで無効)")
    return rep
