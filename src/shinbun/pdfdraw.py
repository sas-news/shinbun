"""Cairoが無い環境(ブラウザーなど)で使う、小さなPDF書き出し。

pycairoのうち、このツールが使う命令だけを同じ名前で用意する。字は輪郭で描く。
"""
from __future__ import annotations
import io
import math
import zlib
from functools import cached_property, lru_cache
from PIL import Image, ImageChops

_KEPT = {}          # 描いた結果の控え
LINE_JOIN_ROUND = 1
FORMAT_A8 = 2


def _n(*v) -> str:
    return " ".join(f"{x:.3f}".rstrip("0").rstrip(".") if x else "0" for x in v)


def _stream(d: str, data: bytes, packed=False) -> bytes:
    if not packed:
        data, d = zlib.compress(data, 6), d + "/Filter/FlateDecode"
    return f"<<{d}/Length {len(data)}>>stream\n".encode() + data + b"\nendstream"


class PDFSurface:
    def __init__(self, target, w: float, h: float):
        self.target, self.w, self.h = target, w, h
        self.pages, self.ops, self.objs, self.forms = [], [], [], {}

    def add(self, body: bytes) -> int:
        self.objs.append(body)
        return len(self.objs)

    def form(self, key, make) -> str:
        """同じ字や画像は1度だけ書き、名前で使い回す。"""
        if key not in self.forms:
            self.forms[key] = self.add(make())
        return f"/X{self.forms[key]}"

    def show_page(self):
        self.pages.append(self.add(_stream("", "\n".join(self.ops).encode())))
        self.ops = []

    def finish(self):
        res = self.add(("<</XObject<<" + "".join(f"/X{i} {i} 0 R" for i in self.forms.values()) + ">>>>").encode())
        root = len(self.objs) + len(self.pages) + 1
        kids = [self.add(f"<</Type/Page/Parent {root} 0 R/MediaBox[0 0 {_n(self.w, self.h)}]/Resources {res} 0 R/Contents {p} 0 R>>".encode())
                for p in self.pages]
        self.add(f"<</Type/Pages/Count {len(kids)}/Kids[{' '.join(f'{k} 0 R' for k in kids)}]>>".encode())
        cat = self.add(f"<</Type/Catalog/Pages {root} 0 R>>".encode())
        out, at = bytearray(b"%PDF-1.5\n%\xe2\xe3\xcf\xd3\n"), []
        for i, b in enumerate(self.objs, 1):
            at.append(len(out))
            out += b"%d 0 obj\n" % i + b + b"\nendobj\n"
        x = len(out)
        out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(at) + 1) + b"".join(b"%010d 00000 n \n" % a for a in at)
        out += b"trailer\n<</Size %d/Root %d 0 R>>\nstartxref\n%d\n%%%%EOF\n" % (len(at) + 1, cat, x)
        if hasattr(self.target, "write"):
            self.target.write(bytes(out))
        else:
            with open(self.target, "wb") as f:
                f.write(out)


class ImageSurface:
    def __init__(self, im):
        self.im = im

    @cached_property
    def body(self) -> bytes:
        im, w, h = self.im, *self.im.size
        r, g, b = im.split()
        d = f"/Type/XObject/Subtype/Image/Width {w}/Height {h}/BitsPerComponent 8/ColorSpace"
        if not ImageChops.difference(r, g).getbbox() and not ImageChops.difference(g, b).getbbox():
            return _stream(d + "/DeviceGray", r.tobytes())
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=92, subsampling=0)
        return _stream(d + "/DeviceRGB/Filter/DCTDecode", buf.getvalue(), packed=True)


class Context:
    """位置はすぐに紙面の座標へ直してためておき、塗るときに書き出す。"""

    def __init__(self, surface: PDFSurface):
        self.s = surface
        self.m = (1, 0, 0, 1, 0, 0)
        self.src, self.lw, self.join = (0, 0, 0), 2.0, 0
        self.path, self.cur, self.start = [], None, None
        self.stack, self.sent = [], {}

    # --- 状態 ---
    def save(self):
        self.stack.append((self.m, self.src, self.lw, self.join, dict(self.sent)))
        self.s.ops.append("q")

    def restore(self):
        self.m, self.src, self.lw, self.join, self.sent = self.stack.pop()
        self.s.ops.append("Q")

    def show_page(self):
        self.s.show_page()
        self.sent = {}

    def _mul(self, a, b, c, d, e, f):
        A, B, C, D, E, F = self.m
        self.m = (a * A + b * C, a * B + b * D, c * A + d * C, c * B + d * D, e * A + f * C + E, e * B + f * D + F)

    def scale(self, x, y): self._mul(x, 0, 0, y, 0, 0)
    def translate(self, x, y): self._mul(1, 0, 0, 1, x, y)
    def rotate(self, t): self._mul(math.cos(t), math.sin(t), -math.sin(t), math.cos(t), 0, 0)
    def set_source_rgb(self, r, g, b): self.src = (r, g, b)
    def set_source_surface(self, s, x, y): self.src = s
    def set_line_width(self, w): self.lw = w
    def set_line_join(self, j): self.join = j

    # --- 線の組み立て ---
    def _p(self, x, y):
        a, b, c, d, e, f = self.m
        return a * x + c * y + e, self.s.h - (b * x + d * y + f)

    def new_path(self): self.path, self.cur, self.start = [], None, None
    def new_sub_path(self): self.cur = None

    def move_to(self, x, y):
        self.cur = self.start = self._p(x, y)
        self.path.append(_n(*self.cur) + " m")

    def line_to(self, x, y):
        if self.cur is None:
            return self.move_to(x, y)
        self.cur = self._p(x, y)
        self.path.append(_n(*self.cur) + " l")

    def curve_to(self, *v):
        q = [self._p(*v[i:i + 2]) for i in (0, 2, 4)]
        self.cur = q[2]
        self.path.append(_n(*q[0], *q[1], *q[2]) + " c")

    def close_path(self):
        if self.cur is not None:
            self.path.append("h")
            self.cur = self.start

    def rectangle(self, x, y, w, h):
        self.move_to(x, y)
        self.line_to(x + w, y)
        self.line_to(x + w, y + h)
        self.line_to(x, y + h)
        self.close_path()

    def arc(self, x, y, r, a, b):
        while b < a:
            b += 2 * math.pi
        self.line_to(x + r * math.cos(a), y + r * math.sin(a))
        n = max(1, math.ceil((b - a) / (math.pi / 2) - 1e-9))
        t = (b - a) / n
        k = 4 / 3 * math.tan(t / 4) * r
        for _ in range(n):
            c0, s0, c1, s1 = math.cos(a), math.sin(a), math.cos(a + t), math.sin(a + t)
            self.curve_to(x + r * c0 - k * s0, y + r * s0 + k * c0, x + r * c1 + k * s1, y + r * s1 - k * c1,
                          x + r * c1, y + r * s1)
            a += t

    # --- 描画 ---
    def _set(self, key, op):
        if self.sent.get(key) != op:
            self.sent[key] = op
            self.s.ops.append(op)

    def _color(self, stroke=False):
        r, g, b = self.src
        gray = r == g == b
        self._set("S" if stroke else "F", _n(r) + (" G" if stroke else " g") if gray else _n(r, g, b) + (" RG" if stroke else " rg"))

    def _emit(self, op, keep=False):
        if self.path:
            self.s.ops += [*self.path, op]
        if not keep:
            self.new_path()

    def fill(self, keep=False):
        self._color()
        self._emit("f", keep)

    def fill_preserve(self): self.fill(True)

    def stroke(self):
        a, b, c, d, *_ = self.m
        self._color(True)
        self._set("w", _n(self.lw * math.sqrt(abs(a * d - b * c))) + " w")
        self._set("j", f"{self.join} j")
        self._emit("S")

    def keep(self, key, draw):
        """描いた結果を控え、次に同じものを同じ場所へ描くときはそのまま書き出す。"""
        key = (key, self.m, self.s.h)
        if key not in _KEPT:
            if len(_KEPT) >= 32:
                _KEPT.clear()
            at, sent, self.sent = len(self.s.ops), self.sent, {}
            self.s.ops.append("q")
            draw()
            self.s.ops.append("Q")
            _KEPT[key], self.sent = "\n".join(self.s.ops[at:]), sent
            del self.s.ops[at:]
        self.s.ops.append(_KEPT[key])

    def clip(self): self._emit("W n")

    def paint(self):
        if not isinstance(self.src, ImageSurface):
            self._color()
            self.s.ops.append(f"0 0 {_n(self.s.w, self.s.h)} re f")
            return
        im = self.src
        w, h = im.im.size
        name = self.s.form(im, lambda: im.body)
        a, b, c, d, e, f = self.m
        x, y = self._p(0, h)
        self.s.ops.append(f"q {_n(a * w, -b * w, -c * h, d * h, x, y)} cm {name} Do Q")

    def outline_glyphs(self, font, w, h, gs):
        """字の輪郭を部品として1度だけ書き、位置と大きさを変えて並べる。"""
        self._color()
        a, b, c, d, *_ = self.m
        for g, x, y in gs:
            if not font.outline(g):
                continue
            name = self.s.form((font, g), lambda: _glyph(font, g))
            px, py = self._p(x, y)
            self.s.ops.append(f"q {a * w / 1000:.6f} {-b * w / 1000:.6f} "
                              f"{-c * h / 1000:.6f} {d * h / 1000:.6f} {_n(px, py)} cm {name} Do Q")


@lru_cache(maxsize=None)
def _glyph(font, g) -> bytes:
    out = []
    for op, *v in font.outline(g):
        out.append(" ".join(str(round(x * 1000)) for x in v) + " " + {"m": "m", "l": "l", "c": "c", "z": "h"}[op])
    return _stream("/Type/XObject/Subtype/Form/BBox[-2000 -2000 4000 3000]", ("\n".join(out) + " f").encode())
