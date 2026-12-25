"""記事の自動割り付け。

紙面を「段 × 行」のマス目とみなし、各段で右からどこまで埋まったか(p)を状態として、
記事を右上から順に置く。1本の記事は段ごとに違う位置で終われるので、
次の記事の見出しが食い込む新聞特有の「流し組み」になる。
候補を多数作り、禁じ手(腹切り・煙突・尻もち・泣き別れ等)を減点して選ぶ。
"""
from __future__ import annotations
import math
import random
import re
from dataclasses import dataclass, field
from functools import lru_cache
from .model import Article, Config
from .sections import Section
from .text import Body, units

TARGET = {1: 17.0, 2: 12.5, 3: 9.0, 4: 6.0}      # 主見出しの字幅(mm)
HEAD_ROWS = {1: (4, 3), 2: (3, 2), 3: (2,), 4: (1,)}
MAX_ROWS = {1: 7, 2: 6, 3: 5, 4: 3}
FLOOR = {1: 18, 2: 12, 3: 8, 4: 4}               # 本文がごく短くても確保する行数
CARRY = {1: 1000, 2: 120, 3: 9, 4: 3}            # 次の面へ送るときの減点


@dataclass(frozen=True)
class Head:
    rows: int            # 縦見出しの段数
    w: int               # 行数換算の幅
    banner: int = 0      # 横見出しの幅(行数)。0なら無し
    cols: tuple = ()     # ((文字列, 字幅mm, 主見出しか), ...) 右から左


@dataclass(frozen=True)
class Place:
    art: int             # 記事番号。-1は埋め草
    kind: str            # news | box | fill
    a: int
    k: int
    s: int
    head: Head | None
    starts: tuple
    ends: tuple
    n: int
    photo: tuple | None = None   # (段, 段数, 行位置, 幅)
    cost: float = 0

    @property
    def stops(self) -> tuple:
        """段ごとの本文の終わり。写真は文章の後ろ(左端)に付くので、その手前で折り返す。"""
        if not self.photo:
            return self.ends
        a, r, l, _ = self.photo
        return tuple(l if a <= self.a + d < a + r else e for d, e in enumerate(self.ends))


@dataclass
class Item:
    art: Article
    body: Body
    aspect: float | None      # 写真の横/縦
    heads: list = field(default_factory=list)
    ends: dict = field(default_factory=dict)

    def par_ends(self, n):
        if n not in self.ends:
            self.ends[n] = {i + 1 for i, (_, e) in enumerate(self.body.at(n)) if e}
        return self.ends[n]


_WORD = re.compile(r"[A-Za-z0-9.\-]")
ONE_ROW = 16         # 本文がこの行数以下なら、ふつうの記事でも1段で組める


def split_headline(s: str, avail: float, target: float) -> list[str]:
    """長い見出しは空白か、つながりの切れ目で2行に割る。"""
    n = sum(u.adv for u in units(s))
    if avail / max(n, 1) >= target * 0.62:
        return [s.replace("　", " ")]
    if "　" in s:
        a, b = s.split("　", 1)
        return [a, b.replace("　", " ")]
    mid, best = len(s) // 2, None
    for i in range(2, len(s) - 1):
        soft = s[i - 1] in "をにはがでと、へも" or s[i] in "「『"
        bad = (s[i] in "ー」』、。・っゃゅょ" or s[i - 1] in "「『・" or s[i - 1].isdigit()
               or _WORD.match(s[i - 1]) and _WORD.match(s[i]))          # 英単語や型番の途中で割らない
        c = abs(i - mid) - (1.5 if soft else 0) - (2 if s[i - 1] == "、" else 0) + (99 if bad else 0)
        if best is None or c < best[0]:
            best = (c, i)
    return [s[:best[1]], s[best[1]:]] if best else [s]


def make_heads(a: Article, cfg: Config, width: int, st: Section, nlines: int = 99) -> list[Head]:
    out = []
    pr = a.priority
    size = TARGET[pr] * st.head_scale
    subs = [x for x in a.subheads if x][:3 if pr < 3 else 2 if pr == 3 else 1]

    def vertical(rows, main, subs, target):
        av = rows * cfg.row_pitch - 5
        cols = []
        if main:
            for x in split_headline(main, av, target):
                p = av / sum(u.adv for u in units(x))
                cols.append((x, round(min(target, p * 1.3), 2), True))
        lead = cols[0][1] if cols else target
        for x in subs:
            p = av * 0.88 / sum(u.adv for u in units(x))
            cols.append((x, round(min(lead * 0.62 if main else target * 0.62, p * 1.25), 2), False))
        w = sum(c[1] * 1.07 for c in cols) + 1.0 * (len(cols) - 1) + 3.0
        return Head(rows, math.ceil(w / cfg.line_pitch), 0, tuple(cols))

    for r in HEAD_ROWS[pr]:
        out.append(vertical(r, a.headline, subs, size))
    if pr == 3 and nlines <= ONE_ROW and len(subs) < 2:            # 短い記事は1段見出しでも組める
        out.append(vertical(1, a.headline, subs, TARGET[4] * 1.12 * st.head_scale))
    n = sum(u.adv for u in units(a.headline))
    if st.banner and pr == 1 and 5 <= n <= 14 and subs:
        b = min(math.ceil(n * 17 / cfg.line_pitch), int(width * 0.72))
        if b * cfg.line_pitch / n >= 10:
            for r in (3, 2):
                h = vertical(r, "", subs[1:] or subs, TARGET[1] * 1.15)   # 1本目は横見出しに添える
                out.append(Head(r, h.w, b, h.cols))
    return out


def _photo_opts(it: Item, cfg: Config, maxrows: int):
    if not it.aspect:
        return [None]
    out = []
    for r in range(1, maxrows + 1):
        h = r * cfg.row_pitch - 8.5
        w0 = h * it.aspect / cfg.line_pitch
        for w in range(max(5, math.floor(w0 * 0.88)), math.ceil(w0 * 1.12) + 1):
            if w <= 34:
                out.append((r, w))
    return out or [None]


def _levels(starts, k, lims, n, save, free_ok):
    """段ごとの終わり位置の候補。上側m段と下側で終わりをずらす。"""
    lo, hi = max(starts), min(lims)
    same = lims.count(lims[0]) == k
    tot = sum(starts)

    def solve(need, rows, st):
        # 行数needをrows段に割る。(終わり, 空き, 詰め)
        q, r = divmod(need + st, rows)
        if r == 0:
            return [(q, 0, 0)]
        o = []
        if rows - r <= 2:
            o.append((q + 1, rows - r, 0))
        if r <= save:
            o.append((q, 0, r))
        return o

    for e, bl, sq in solve(n, k, tot):
        if e >= lo + 3 and e <= hi:
            yield (e,) * k, bl, sq
    for m in range(1, k):
        up, dn = starts[:m], starts[m:]
        l1, l2 = min(lims[:m]), min(lims[m:])
        su = sum(up)
        mu = max(up)
        for e1 in range(mu + 3, l1 + 1):
            c1 = e1 * m - su
            if c1 > n:
                break
            for e2, bl, sq in solve(n - c1, k - m, sum(dn)):
                if e2 < max(dn) + 3 or e2 > l2 or abs(e1 - e2) < 4:
                    continue
                yield (e1,) * m + (e2,) * (k - m), bl, sq


class Solver:
    def __init__(self, items: list[Item], cfg: Config, rows: int, p0, lim, blocks, st: Section,
                 seed: int = 0, beam: int = 50, last: bool = False):
        self.items, self.cfg, self.R = items, cfg, rows
        self.p0, self.lim, self.blocks, self.st = tuple(p0), tuple(lim), blocks, st
        self.rng = random.Random(seed)
        self.jit = 22.0 if seed else 0
        self.beam = beam
        self.carry = 200 if last else 0                       # 最後の面で記事を余らせない
        for it in items:
            it.heads = make_heads(it.art, cfg, max(lim) - min(p0), st, it.body.nmax)
        self.gen = lru_cache(maxsize=None)(self._gen)

    def _gen(self, i, a, run, p):
        it, out = self.items[i], []
        art, body = it.art, it.body
        R, lim = self.R, self.lim
        s = p[a]
        short = body.nmax <= ONE_ROW
        n, save = max(body.nmax, FLOOR[4 if short and art.priority == 3 else art.priority]), body.nmax - body.nmin
        if art.kind == "box":
            return self._gen_box(i, a, run, p)
        for hd in it.heads:
            top = 1 if hd.banner else 0
            hr = hd.rows + top
            if hr > run or (hd.banner and a != 0):
                continue
            for ph in _photo_opts(it, self.cfg, min(hd.rows, 3)):
                pw = ph[1] if ph else 0
                for k in range(max(hr, 2 if hd.rows > 1 else 1), min(R - a, MAX_ROWS[art.priority]) + 1):
                    if any(p[a + d] > s + hd.w or p[a + d] >= lim[a + d] for d in range(hr, k)):
                        break
                    rows = range(top, k)
                    st = []
                    for d in rows:
                        x = p[a + d] if d >= hr else s + hd.w
                        st.append(x)
                    lims = [lim[a + d] for d in rows]
                    if max(st) + 3 > min(lims) and max(st) >= max(lims):
                        continue
                    area = pw * ph[0] if ph else 0
                    for ends, bl, sq in _levels(tuple(st), k - top, lims, n + area, save, True):
                        stops = ends
                        if ph:                                 # 写真は本文の後ろ。見出しの隣から読み始められる
                            r = ph[0]
                            room = ends[0] - pw - st[0]
                            if len(set(ends[:r])) > 1 or room < 0 or 0 < room < 4 or r == k - top and not room:
                                continue
                            stops = (ends[0] - pw,) * r + ends[r:]
                        full = ((s + hd.banner,) if top else ()) + ends
                        if top and (s + hd.banner > lim[a] or abs(ends[0] - full[0]) not in (0, *range(4, 99))):
                            continue
                        bad = 0
                        for d, e in enumerate(full):
                            g = lim[a + d] - e
                            if 0 < g < 6:
                                bad = 1
                                break
                        if bad:
                            continue
                        # 前の記事の文章と直接隣り合う段は、境目が分かりにくいので減らす
                        cost = bl * 1.0 + sq * 0.3 + 1.5 * sum(p[a + d] > self.p0[a + d] for d in range(hr, k))
                        for x, e in zip(st, stops):
                            w = e - x
                            if not w:
                                cost += 2                      # 写真の段に文章がなく、下の段から始まる
                                continue
                            cost += 0.35 * max(0, w - 22) + (1.2 if w < 5 else 0)
                        cost += 0.15 * abs(ends[0] - ends[-1])
                        if ph:
                            want = min(3, {1: 2, 2: 2, 3: 1, 4: 1}[art.priority] + self.st.photo_bonus)
                            cost += 2.0 * abs(ph[0] - want)
                        if hd.rows == 1 and not top:
                            cost += 2.5 * (k - 1)                  # 1段見出しの記事は1段で終えるのが基本
                        elif art.priority == 3 and short:
                            cost += 6                              # 短い記事に2段見出しは大きすぎる
                        if art.priority == 1:
                            cost += (0 if hd.banner else 5) + (3 if hd.rows == 3 and not hd.banner else 0)
                        used = n - sq
                        c, pe = 0, it.par_ends(used)
                        for x, e in zip(st[:-1], stops[:-1]):
                            c += e - x
                            cost += 1.5 if c in pe else 0
                        out.append(Place(i, "news", a, k, s, hd, ((s,) if top else ()) + tuple(st), full, used,
                                         (a + top, ph[0], stops[0], pw) if ph else None, cost))
        return self._best(out)

    def _best(self, out):
        """似た形ばかり残らないよう、終わり方ごとに最良のものを残す。"""
        d = {}
        for q in out:
            key = (q.a, q.k, q.ends)
            if key not in d or q.cost < d[key].cost:
                d[key] = q
        return sorted(d.values(), key=lambda q: q.cost)[:90]

    def _gen_box(self, i, a, run, p):
        it, out, s = self.items[i], [], p[a]
        art, body = it.art, it.body
        n, save = max(body.nmax, FLOOR[art.priority]), body.nmax - body.nmin
        lm = self.lim
        for k in range(2, min(run, 5) + 1):
            av = k * self.cfg.row_pitch - 9
            cols = []
            for x in split_headline(art.headline, av, 9.5):
                cols.append((x, round(min(9.5, av / sum(u.adv for u in units(x)) * 1.3), 2), True))
            for x in art.subheads[:1]:
                cols.append((x, round(min(5.6, av * .85 / sum(u.adv for u in units(x)) * 1.2), 2), False))
            hw = math.ceil((sum(c[1] * 1.1 for c in cols) + 4.5) / self.cfg.line_pitch)
            for ph in _photo_opts(it, self.cfg, min(k, 2)):
                area = ph[0] * ph[1] if ph else 0
                for tw, sq in {(math.ceil((n + area) / k), 0), ((n + area) // k, (n + area) % k)}:
                    bl = tw * k - n - area + sq
                    if sq > save or bl > 3 or tw < (ph[1] + 3 if ph and ph[0] < k else 4):
                        continue
                    e = s + hw + tw + 1
                    if any(e > lm[a + d] or 0 < lm[a + d] - e < 6 for d in range(k)):
                        continue
                    st = (s + hw,) * k
                    out.append(Place(i, "box", a, k, s, Head(k, hw, 0, tuple(cols)), st, (e,) * k, n - sq,
                                     (a, ph[0], e - 1 - ph[1], ph[1]) if ph else None,
                                     bl + sq * .3 + 1.0 * abs(k - 3) + .2 * max(0, tw - 24)))
        return self._best(out)

    def _heads_cost(self, q: Place, placed):
        """見出しどうしの位置関係の減点。"""
        c = 0.0
        if not q.head:
            return c
        top = q.a + (1 if q.head.banner else 0)
        x0, x1 = q.s, q.s + max(q.head.w, q.head.banner)
        bot = top + q.head.rows
        if q.kind == "news" and bot == self.R and q.head.rows > 1:
            c += 7                                            # 尻もち
        for o in placed:
            if not o.head:
                continue
            ot = o.a
            ob = o.a + (1 if o.head.banner else 0) + o.head.rows
            ox1 = o.s + max(o.head.w, o.head.banner)
            if o.photo and o.photo[2] == o.s + o.head.w:
                ox1 = max(ox1, o.photo[2] + o.photo[3])
            if min(x1, ox1) - max(x0, o.s) > 1 and (ob == q.a or bot == ot):
                c += 9                                        # 煙突
            if min(bot, ob) > max(q.a, ot) and 0 <= x0 - ox1 < 4:
                c += 9 - 2 * (x0 - ox1)                       # 見出しの並列
            if q.k == o.k == 1 and q.a == o.a and o.ends[0] == q.s:
                c -= 4                                        # 1段の記事は横に続けて並べる
            elif ot == q.a and ob == bot and q.kind == o.kind == "news" and q.head.rows > 1:
                c += 5                                        # 同じ高さに同じ大きさが並ぶ
        return c

    def solve(self):
        start = (0.0, self.p0, frozenset(), ())
        states, done = [start], []
        N = len(self.items)
        for _ in range(60):
            nxt = {}
            for cost, p, used, places in states:
                mn = min((p[d] for d in range(self.R) if p[d] < self.lim[d]), default=None)
                if mn is None:
                    left = sum(CARRY[self.items[i].art.priority] + self.carry for i in range(N) if i not in used)
                    done.append((cost + left + self._cut(places), p, used, places))
                    continue
                first = not places                       # その面のトップ記事は必ず右上
                a = 0 if first else next(d for d in range(self.R) if p[d] == mn and p[d] < self.lim[d])
                mn = p[a]
                run = 1
                while a + run < self.R and p[a + run] == mn and self.lim[a + run] > mn:
                    run += 1
                rest = [i for i in range(N) if i not in used]
                cand = rest[:1] if first else self._choices(rest)
                for i in cand:
                    skip = sum(1 for j in rest if j < i and self.items[j].art.priority < self.items[i].art.priority)
                    for q in self.gen(i, a, run, p):
                        c = cost + q.cost + 2.0 * skip + self._heads_cost(q, places)
                        np = list(p)
                        for d, e in enumerate(q.ends):
                            np[a + d] = e
                        np = tuple(np)
                        c += self._sky(np)
                        if self.jit:
                            c += self.rng.random() * self.jit
                        key = (np, used | {i})
                        if key not in nxt or c < nxt[key][0]:
                            nxt[key] = (c, np, used | {i}, places + (q,))
                if not first or not rest:
                    for q in self._fills(a, run, p, bool(rest)):
                        np = list(p)
                        for d in range(q.k):
                            np[a + d] = q.ends[d]
                        np = tuple(np)
                        c = cost + q.cost + self._heads_cost(q, places)
                        key = (np, used)
                        if key not in nxt or c < nxt[key][0]:
                            nxt[key] = (c, np, used, places + (q,))
            if not nxt:
                break
            free = lambda p: sum(l - x for x, l in zip(p, self.lim))
            states = sorted(nxt.values(), key=lambda t: t[0] + 0.12 * free(t[1]))[:self.beam]
        return min(done, key=lambda t: t[0]) if done else None

    def _choices(self, rest):
        """重要度の高い順に候補を絞りつつ、種類の違う記事も必ず候補に入れる。"""
        out = rest[:3]
        for want in (lambda x: x.art.priority == 4, lambda x: x.art.kind == "box", lambda x: x.body.nmax < 14):
            out += [i for i in rest if i not in out and want(self.items[i])][:2]
        return out

    def _sky(self, p):
        c, r = 0.0, 1
        for d in range(1, self.R + 1):
            if d < self.R and p[d] == p[d - 1]:
                r += 1
                continue
            if p[d - 1] < self.lim[d - 1] and r == 1:
                c += 2.0
            r = 1
        return c

    def _fills(self, a, run, p, rest):
        s, lim = p[a], min(self.lim[a:a + run])
        nb = [p[d] for d in (a - 1, a + run) if 0 <= d < self.R and p[d] > s]
        out = []
        for e in {lim, *[min(x, lim) for x in nb], *[s + w for w in (6, 8, 10, 14)]}:
            w = e - s
            if e > lim or w <= 0 or 0 < lim - e < 6:
                continue
            for k in {run, min(run, 2), 1}:
                cells = w * k
                c = 12 + 1.6 * cells + (14 if w < 4 else 0)
                out.append(Place(-1, "fill", a, k, s, None, (s,) * k, (e,) * k, 0, None, c))
        return out

    def _cut(self, places):
        """腹切り: 段罫が端から端まで通っていないか。"""
        spans = list(self.blocks)
        for q in places:
            if q.kind != "news":
                spans.append((q.a, q.k, q.s, q.ends[0]))
                continue
            t = 1 if q.head.banner else 0
            spans.append((q.a + t, q.head.rows, q.s, q.s + q.head.w))
            if q.photo:
                spans.append((q.photo[0], q.photo[1], q.photo[2], q.photo[2] + q.photo[3]))
        c = 0.0
        W = self.cfg.lines
        for d in range(1, self.R):
            cov = sorted((x0, x1) for a, k, x0, x1 in spans if a < d < a + k)
            x = g = 0
            for x0, x1 in cov:
                g = max(g, x0 - x)
                x = max(x, x1)
            g = max(g, W - x)
            c += 25 if g >= W * 0.97 else 14 * max(0, g / W - 0.62)
        return c
