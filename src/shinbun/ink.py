"""Cairoへの描画。単位はmm、縦組みの字は横幅wと高さhを別々に指定して変形する。"""
from __future__ import annotations
import ctypes as C
import io
import os
import sys
from functools import lru_cache
from pathlib import Path
import uharfbuzz as hb
from PIL import Image, ImageOps
from .text import HALF_START, Unit, units

try:
    if os.environ.get("SHINBUN_PURE"):
        raise ImportError
    import cairo
except ImportError:                                  # ブラウザーなど。自前の書き出しで描く
    from . import pdfdraw as cairo

MM = 72 / 25.4


def _open_libs():
    """cairoとfreetypeを直接呼べれば (freetype, cairo) を返す。呼べない環境では None。

    書体をPDFに埋め込むにはこの2つが要る。Windowsのpycairoは外から呼べないので、字を輪郭で描く。
    """
    if os.environ.get("SHINBUN_OUTLINE") or sys.platform == "win32" or not hasattr(cairo, "version"):
        return None
    if sys.platform == "darwin":
        names = [[f"{d}{n}" for d in ("/opt/homebrew/lib/", "/usr/local/lib/", "")]
                 for n in ("libfreetype.6.dylib", "libcairo.2.dylib")]
    else:
        names = [["libfreetype.so.6"], ["libcairo.so.2"]]
    libs = []
    for cand in names:
        for n in cand:
            try:
                libs.append(C.CDLL(n))
                break
            except OSError:
                continue
        else:
            return None
    ft, co = libs
    co.cairo_ft_font_face_create_for_ft_face.restype = C.c_void_p
    co.cairo_ft_font_face_create_for_ft_face.argtypes = [C.c_void_p, C.c_int]
    co.cairo_set_font_face.argtypes = [C.c_void_p, C.c_void_p]
    return ft, co


_libs = _open_libs()
_lib = C.c_void_p()
if _libs:
    _libs[0].FT_Init_FreeType(C.byref(_lib))
FONT_HOME = Path(os.environ.get("SHINBUN_FONTS") or Path.home() / ".shinbun" / "fonts")      # shinbun fonts の保存先
FONT_DIRS = (str(FONT_HOME),) + {
    "win32": (os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Windows\Fonts"), os.path.expandvars(r"%WINDIR%\Fonts")),
    "darwin": ("~/Library/Fonts", "/Library/Fonts"),
}.get(sys.platform, ("/usr/share/fonts", "/usr/local/share/fonts", "~/.local/share/fonts", "~/.fonts"))


@lru_cache(maxsize=None)
def find_font(name: str, folder: str = "") -> str | None:
    """書体ファイルをファイル名で探す。置き場所はディストリビューションごとに違う。"""
    for d in [folder] if folder else FONT_DIRS:
        for p in sorted(Path(d).expanduser().rglob(name)):
            return str(p)
    return None


class _PycairoContext(C.Structure):
    _fields_ = [("base", C.c_byte * object.__basicsize__), ("ctx", C.c_void_p), ("o", C.c_void_p)]


def _load_face(path: str, index: int):
    """書体名でなくファイルから直接読む(名前指定だと太さが変わることがある)。"""
    _ft, _co = _libs
    face = C.c_void_p()
    if _ft.FT_New_Face(_lib, path.encode(), C.c_long(index), C.byref(face)):
        raise RuntimeError(f"書体を読めません: {path}")
    ptr = _co.cairo_ft_font_face_create_for_ft_face(face, 0)
    tmp = cairo.Context(cairo.ImageSurface(cairo.FORMAT_A8, 1, 1))
    _co.cairo_set_font_face(_PycairoContext.from_address(id(tmp)).ctx, ptr)
    return tmp.get_font_face()


class Font:
    def __init__(self, path: str, index: int = 0):
        f = hb.Face(hb.Blob.from_file_path(path), index)
        self.hb, self.upem = hb.Font(f), f.upem
        self.face = _load_face(path, index) if _libs else None

    @lru_cache(maxsize=None)
    def outline(self, g: int):
        """字の輪郭。1字=1、上が正の座標。"""
        out, u = [], self.upem
        f = hb.DrawFuncs()
        f.set_move_to_func(lambda x, y, d: out.append(("m", x / u, y / u)))
        f.set_line_to_func(lambda x, y, d: out.append(("l", x / u, y / u)))
        f.set_cubic_to_func(lambda a, b, c, d, x, y, _: out.append(("c", a / u, b / u, c / u, d / u, x / u, y / u)))
        f.set_close_path_func(lambda d: out.append(("z",)))
        self.hb.draw_glyph(g, f, None)
        return out

    @lru_cache(maxsize=None)
    def v(self, ch: str):
        b = hb.Buffer()
        b.add_str(ch)
        b.direction, b.script, b.language = "ttb", "Hani", "ja"
        hb.shape(self.hb, b, {"vert": True})
        i, p = b.glyph_infos[0], b.glyph_positions[0]
        return i.codepoint, p.x_offset / self.upem, -p.y_offset / self.upem

    @lru_cache(maxsize=None)
    def run(self, s: str):
        b = hb.Buffer()
        b.add_str(s)
        b.guess_segment_properties()
        hb.shape(self.hb, b, {"kern": True})
        x, out = 0.0, []
        for i, p in zip(b.glyph_infos, b.glyph_positions):
            out.append((i.codepoint, x + p.x_offset / self.upem))
            x += p.x_advance / self.upem
        return out, x


class Ink:
    def __init__(self, target, w: float, h: float, fonts: dict[str, Font]):
        self.surface = cairo.PDFSurface(target if hasattr(target, "write") else str(target), w * MM, h * MM)
        self.c = cairo.Context(self.surface)
        self.f = fonts
        self.c.scale(MM, MM)

    def page(self):
        self.c.show_page()

    def gray(self, g: float):
        self.c.set_source_rgb(g, g, g)

    # --- 文字 ---
    def glyphs(self, font, w, h, gs, path=False):
        """gsは (字の番号, x, y) の列。wとhは字の横と縦の大きさ。path=Trueなら輪郭を作るだけで塗らない。"""
        f, c = self.f[font], self.c
        if path or not f.face:
            c.new_path()
        if f.face:
            c.set_font_face(f.face)
            c.set_font_matrix(cairo.Matrix(xx=w, yy=h))
            (c.glyph_path if path else c.show_glyphs)([cairo.Glyph(*g) for g in gs])
            return
        if not path and hasattr(c, "outline_glyphs"):
            c.outline_glyphs(f, w, h, gs)
            return
        for g, x, y in gs:
            c.save()
            c.translate(x, y)
            c.scale(w, -h)
            for op, *a in f.outline(g):
                {"m": c.move_to, "l": c.line_to, "c": c.curve_to, "z": c.close_path}[op](*a)
            c.restore()
        if not path:
            c.fill()

    def unit(self, font, u: Unit, x, y, w, h, adv):
        """xは字の中心、yは上端。advは詰めた後の送り(全角=1)。"""
        f = self.f[font]
        if u.text == "　":
            return
        if u.kind == "char":
            g, dx, dy = f.v(u.text)
            gh = h
            if u.low > 0.6 and adv < 1:
                gh = h * adv                     # 仮名・漢字は平たく変形
            if u.text in HALF_START and adv < 1:
                y -= h * (1 - adv)               # 起こし括弧は前の空きを詰める
            self.glyphs(font, w, gh, [(g, x + dx * w, y + dy * gh)])
        elif u.kind == "tcy":
            gs, tw = f.run(u.text)
            sx = min(w * 1.0, w * 0.98 / tw)
            self.glyphs(font, sx, h, [(g, x - tw * sx / 2 + gx * sx, y + h * 0.87) for g, gx in gs])
        else:
            gs, tw = f.run(u.text)
            size = min(w, u.adv * h / tw)
            self.c.save()
            self.c.translate(x - size * 0.36, y + (u.adv * h - tw * size) / 2)
            self.c.rotate(1.5707963)
            self.glyphs(font, size, size, [(g, gx * size, 0) for g, gx in gs])
            self.c.restore()

    def vtext(self, font, s, x, y, w, h, pitch=None, digits="western"):
        us = units(s, digits) if isinstance(s, str) else s
        pitch = pitch or h
        for u in us:
            self.unit(font, u, x, y + (pitch - h) / 2, w, h, 1)
            y += u.adv * pitch
        return y

    def vfit(self, font, s, x, y, box, wmax, stretch=1.25, digits="western", cap=None):
        """高さboxに収まるよう、長体・平体をかけて字を並べる。使った字幅を返す。"""
        us = units(s, digits)
        n = sum(u.adv for u in us) or 1
        pitch = box / n
        w = min(wmax, (cap or pitch) * stretch)
        h = min((cap or pitch) * 0.985, w * 1.3)
        pitch = min(pitch, h * (1.05 if any(u.kind == "rot" for u in us) else 1.45))    # 英単語の前後だけ空くのを防ぐ
        self.vtext(font, us, x, y, w, h, pitch)
        return w

    def htext(self, font, s, x, y, size, align="l", width=None, sx=1.0):
        """yは字の上端。widthを超えるときは長体にして収める。"""
        gs, tw = self.f[font].run(s)
        w = size * sx
        if width and tw * w > width:
            w = width / tw
        if align == "j" and width:
            w = min(width / tw, size * 1.6)
            align = "l" if tw * w >= width * 0.99 else "c"
        x0 = x - {"l": 0, "c": tw * w / 2, "r": tw * w}[align] + (width / 2 if align == "c" and width else 0)
        self.glyphs(font, w, size, [(g, x0 + gx * w, y + size * 0.88) for g, gx in gs])
        return tw * w

    # --- 図形 ---
    def line(self, x0, y0, x1, y1, w=0.1):
        self.c.set_line_width(w)
        self.c.move_to(x0, y0)
        self.c.line_to(x1, y1)
        self.c.stroke()

    def rect(self, x, y, w, h, line=0.1, fill=None):
        self.c.rectangle(x, y, w, h)
        if fill is not None:
            self.c.save()
            self.gray(fill)
            self.c.fill_preserve() if line else self.c.fill()
            self.c.restore()
        if line:
            self.c.set_line_width(line)
            self.c.stroke()

    def pattern(self, *a, **k):
        """地紋。題字や見出しの背景に敷く。"""
        if hasattr(self.c, "keep"):                  # 線が多いので、同じ地紋は描いた結果を使い回す
            return self.c.keep(("pattern", *a, *sorted(k.items())), lambda: self._pattern(*a, **k))
        self._pattern(*a, **k)

    def _pattern(self, x, y, w, h, kind="asanoha", ink=0.55, step=3.2):
        import math
        c = self.c
        c.save()
        c.rectangle(x, y, w, h)
        c.clip()
        self.gray(ink)
        c.set_line_width(0.09)
        if kind == "seigaiha":
            r, row, yy = step, 0, y - step          # 上の列から描き、手前の波で奥の波を隠す
            while yy < y + h + r:
                xx = x - r + (r if row % 2 else 0)
                while xx < x + w + r:
                    c.new_path()
                    c.arc(xx, yy + r, r, 0, 2 * math.pi)
                    c.set_source_rgb(1, 1, 1)
                    c.fill()
                    self.gray(ink)
                    for q in (.97, .68, .38):
                        c.new_sub_path()
                        c.arc(xx, yy + r, r * q, 0, 2 * math.pi)
                    c.stroke()
                    xx += 2 * r
                yy += r / 2
                row += 1
        elif kind == "lines":
            yy = y
            while yy < y + h:
                c.move_to(x, yy)
                c.line_to(x + w, yy)
                yy += step / 6
            c.stroke()
        elif kind == "dots":
            yy, row = y, 0
            while yy < y + h + 1:
                xx = x + (step / 6 if row % 2 else 0)
                while xx < x + w:
                    c.new_sub_path()
                    c.arc(xx, yy, step / 22, 0, 6.3)
                    xx += step / 3
                yy += step / 6
                row += 1
            c.fill()
        else:
            s = step * 2
            hh = s * math.sqrt(3) / 2
            yy, row = y - hh, 0
            while yy < y + h + hh:
                xx = x - s + (s / 2 if row % 2 else 0)
                while xx < x + w + s:
                    a, b, d = (xx, yy), (xx + s, yy), (xx + s / 2, yy + hh)
                    e = (xx + s / 2, yy - hh)
                    for q in (d, e):
                        g = ((a[0] + b[0] + q[0]) / 3, (a[1] + b[1] + q[1]) / 3)
                        for p in (a, b, q):
                            c.move_to(*p)
                            c.line_to(*g)
                        c.move_to(*a)
                        c.line_to(*b)
                        c.line_to(*q)
                    xx += s
                yy += hh
                row += 1
            c.stroke()
        c.restore()

    def image(self, path: Path, x, y, w, h, color=False, contain=False, border=True, stretch=False):
        px = (max(1, round(w / 25.4 * 300)), max(1, round(h / 25.4 * 300)))
        s = _picture(str(path), path.stat().st_mtime_ns, px, color, contain, stretch)
        self.c.save()
        self.c.translate(x, y)
        self.c.scale(w / px[0], h / px[1])
        self.c.set_source_surface(s, 0, 0)
        self.c.paint()
        self.c.restore()
        if border:
            self.rect(x, y, w, h, 0.08)


@lru_cache(maxsize=24)
def _picture(path: str, stamp: int, px, color, contain, stretch):
    """刷る大きさに直した画像。stampは、同じ名前で中身が変わったときに作り直すためのもの。"""
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGBA")
    bg = Image.new("RGBA", im.size, "white")
    im = Image.alpha_composite(bg, im).convert("RGB")
    if stretch:                                  # 呼び出し側で比率を合わせてある
        im = im.resize(px, Image.LANCZOS)
    else:
        im = ImageOps.pad(im, px, color="white") if contain else ImageOps.fit(im, px, centering=(.5, .4))
    if not color:
        im = ImageOps.autocontrast(im.convert("L"), cutoff=0.5)
    im = im.convert("RGB")
    if hasattr(cairo.ImageSurface, "body"):           # 自前の描画は、画像をそのまま受け取れる
        return cairo.ImageSurface(im)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    buf.seek(0)
    return cairo.ImageSurface.create_from_png(buf)
