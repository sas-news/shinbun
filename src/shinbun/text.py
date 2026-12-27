"""文字列を縦組みの「字」に分け、禁則と詰めを効かせて行にする。"""
from __future__ import annotations
import re
from functools import lru_cache
from dataclasses import dataclass

NO_START = set("、。，．」』）】〕〉》・：；？！ー々ゝゞぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮヵヶ％")
NO_END = set("「『（【〔〈《")
HALF_END = set("、。，．」』）】〕〉》")   # 後ろ半分が空きの約物
HALF_START = NO_END                        # 前半分が空きの約物
_DIG = set("０１２３４５６７８９")
KANJI = "〇一二三四五六七八九"
_MAP = {"!": "！", "?": "？", "(": "（", ")": "）", "%": "％", ":": "：", ",": "、", "&": "＆",
        "+": "＋", "/": "／", "~": "〜", "-": "－", "~": "〜", "\"": "”", "'": "’", "=": "＝"}


@dataclass(slots=True, frozen=True)
class Unit:
    kind: str      # char | tcy(縦中横) | rot(横倒し)
    text: str
    adv: float = 1.0
    low: float = 1.0   # 詰められる下限


def _full(ch: str) -> str:
    if ch in _MAP:
        return _MAP[ch]
    return chr(ord(ch) + 0xFEE0) if "!" <= ch <= "~" else ch


def _char(ch: str) -> Unit:
    if ch in HALF_END or ch in HALF_START:
        return Unit("char", ch, 1.0, 0.5)
    if ch == "・":
        return Unit("char", ch, 1.0, 0.6)
    return Unit("char", ch, 1.0, 0.92)


_TOKEN = re.compile(r"\d[\d,]*(?:\.\d+)?|[A-Za-z][A-Za-z0-9.'&\-]*(?: [A-Za-z][A-Za-z0-9.'&\-]*)*|.", re.S)


def units(s: str, digits: str = "western") -> list[Unit]:
    s = s.translate({0xFF10 + i: str(i) for i in range(10)})
    s = "".join(chr(ord(c) - 0xFEE0) if "Ａ" <= c <= "ｚ" and c.isalpha() else c for c in s)
    out: list[Unit] = []
    for m in _TOKEN.finditer(s):
        t = m.group()
        if t[0].isdigit() and t[0].isascii():
            t = t.replace(",", "")
            if digits == "kanji":
                out += [_char("・" if c == "." else KANJI[int(c)]) for c in t]
            elif len(t) == 2:
                out.append(Unit("tcy", t))
            else:
                out += [_char("・" if c == "." else _full(c)) for c in t]
        elif t[0].isascii() and t[0].isalpha():
            if t.isupper() and len(t) <= 5 and t.isalnum():
                out += [_char(_full(c)) for c in t]
            else:
                for i in range(0, len(t), 16):
                    p = t[i:i + 16]
                    n = max(1.0, round(len(p) * 0.52 * 2 + 0.4) / 2)
                    out.append(Unit("rot", p, n, n))
        elif t == " ":
            if out and out[-1].text != "　":
                out.append(Unit("char", "　", 0.5, 0.3))
        elif t not in "\r\n\t":
            out.append(_char(_full(t)))
    return out


def _ok_break(us: list[Unit], j: int) -> bool:
    if j >= len(us):
        return True
    a, b = us[j - 1].text, us[j].text
    if b in _DIG and (a in _DIG or a == "・" and j > 1 and us[j - 2].text in _DIG):
        return False                                  # 数字の途中では改行しない
    return not (b in NO_START or a in NO_END)


def break_par(us: list[Unit], n: int, tight: bool = False) -> list[list[Unit]]:
    lines, i = [], 0
    while i < len(us):
        j, s = i, 0.0
        while j < len(us) and s + us[j].adv <= n + 1e-6:
            s += us[j].adv
            j += 1
        j = max(j, i + 1)
        if j < len(us) and (tight or us[j].text in NO_START):   # 追い込み
            for c in (j + 2, j + 1):
                if c <= len(us) and sum(u.low for u in us[i:c]) <= n and _ok_break(us, c):
                    j = c
                    break
        k = j                                                    # 追い出し
        while k > i + 1 and not _ok_break(us, k):
            k -= 1
        if _ok_break(us, k):
            j = k
        lines.append(us[i:j])
        i = j
    return lines


def fit_line(line: list[Unit], n: int, last: bool) -> list[tuple[Unit, float, float]]:
    """(字, 位置, 送り) を返す。長ければ約物から詰め、短ければ字間を空ける。"""
    adv = [u.adv for u in line]
    over = sum(adv) - n
    if over > 1e-6:
        for pick in (lambda u: u.low <= 0.6, lambda u: 0.6 < u.low < u.adv):
            room = [(u.adv - u.low) if pick(u) else 0 for u in line]
            tot = sum(room)
            if tot > 0 and over > 1e-6:
                r = min(1, over / tot)
                adv = [a - x * r for a, x in zip(adv, room)]
                over -= tot * r
    elif not last and len(line) > 1 and over < -1e-6:
        g = -over / (len(line) - 1)
        out, y = [], 0.0
        for u, a in zip(line, adv):
            out.append((u, y, a))
            y += a + g
        return out
    out, y = [], 0.0
    for u, a in zip(line, adv):
        out.append((u, y, a))
        y += a
    return out


@dataclass
class Body:
    """本文。詰めて減らせる行数(save)を持ち、割り付け側が必要なだけ使う。"""
    lines: list            # [(line, 段落末か)]
    alts: list             # 段落ごとの (通常, 詰め)

    @property
    def nmax(self): return sum(len(a) for a, _ in self.alts)

    @property
    def nmin(self): return sum(min(len(a), len(b)) for a, b in self.alts)

    def at(self, n: int) -> list[tuple[list[Unit], bool]]:
        need, out = self.nmax - n, []
        for a, b in self.alts:
            use = a
            if need > 0 and len(b) < len(a):
                use, need = b, need - (len(a) - len(b))
            out += [(l, i == len(use) - 1) for i, l in enumerate(use)]
        return out


@lru_cache(maxsize=512)
def make_body(text: str, n: int, digits: str) -> Body:
    alts = []
    for p in re.split(r"\n+", text.strip()):
        p = p.strip().lstrip("　")
        if not p:
            continue
        us = ([] if p[0] in "▽▼◇■●" else [Unit("char", "　")]) + units(p, digits)
        alts.append((break_par(us, n), break_par(us, n, True)))
    return Body([], alts)
