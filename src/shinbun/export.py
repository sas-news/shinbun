"""できたPDFからの書き出し。画像と、貼り合わせ用の分割PDF。"""
from __future__ import annotations
import io
import math
from pathlib import Path
import pypdfium2 as pdfium
from .ink import MM, Font, Ink
from .model import Config

SHEETS = {"a4": (210, 297), "a3": (297, 420)}
MARGIN = 4.5        # 家庭用プリンターが刷れない縁(mm)
LAP = (3, 8)        # となりの紙と同じ絵柄を重ねて刷る幅の下限と上限(mm)


def to_images(pdf: Path, dpi: int, kind: str = "png", cfg: Config | None = None) -> list[str]:
    """1ページを1枚の画像にする。前回の同名の画像は消す。白黒のページは白黒で保存する。"""
    for old in pdf.parent.glob(f"{pdf.stem}-[0-9]*.{kind}"):
        old.unlink()
    out = []
    with pdfium.PdfDocument(pdf) as doc:
        for i in range(len(doc)):
            p = pdf.with_name(f"{pdf.stem}-{i + 1:0{len(str(len(doc)))}}.{kind}")
            im = doc[i].render(scale=dpi / 72).to_pil().convert("RGB" if cfg and cfg.in_color(i + 1) else "L")
            im.save(p, dpi=(dpi, dpi), **({"quality": 90} if kind == "jpg" else {}))
            out.append(str(p))
    return out


def tiles(length: float, start: float, sheet: float) -> tuple[list[float], list[float]]:
    """1方向の分け方。(各紙の刷り始めの位置, 継ぎ目の位置)。位置は元の紙面のmm。"""
    p = sheet - 2 * MARGIN
    n = 1 if length <= p else math.ceil((length - LAP[0]) / (p - LAP[0]))
    lap = min(LAP[1], (n * p - length) / (n - 1)) if n > 1 else 0
    first = start - (n * p - (n - 1) * lap - length) / 2
    at = [first + i * (p - lap) for i in range(n)]
    return at, [x + lap / 2 for x in at[1:]]


def split_pdf(pdf: Path, sheet: str, cfg: Config, fonts: dict[str, Font]) -> dict:
    """紙面を原寸のまま小さい紙に分ける。右上から、上から下、右から左の順に並ぶ。"""
    w = cfg.lines * cfg.line_pitch + 1
    x0, y0, h = (cfg.page_w - w) / 2, cfg.top - 11.5, cfg.rows * cfg.row_pitch + 12
    best = None
    for size in (SHEETS[sheet], SHEETS[sheet][::-1]):
        xs, ys = tiles(w, x0, size[0]), tiles(h, y0, size[1])
        if best is None or len(xs[0]) * len(ys[0]) < best[0]:
            best = (len(xs[0]) * len(ys[0]), size, xs, ys)
    n, (sw, sh), (xs, xcut), (ys, ycut) = best
    if n == 1:
        raise ValueError(f"この紙面は{sheet.upper()}1枚に収まるので、分割は要りません")
    order = [(c, r) for c in reversed(range(len(xs))) for r in range(len(ys))]
    out = pdf.with_name(f"{pdf.stem}-{sheet}.pdf")
    marks = io.BytesIO()
    with pdfium.PdfDocument(pdf) as src, pdfium.PdfDocument.new() as dst:
        k = Ink(marks, sw, sh, fonts)
        for no in range(1, len(src) + 1):
            for i, (c, r) in enumerate(order):
                _marks(k, f"{no}ページ {i + 1}/{n}", (sw, sh), (x0, y0, w, h), xs[c], ys[r],
                       xcut, ycut, c, r)
                k.page()
        k.surface.finish()
        with pdfium.PdfDocument(marks.getvalue()) as mk:
            # 1回でまとめて取り込み、書体を共有させる。紙ごとに、見える範囲だけを変える
            dst.import_pages(src, [no for no in range(len(src)) for _ in order])
            for i in range(len(dst)):
                c, r = order[i % n]
                x, y = (xs[c] - MARGIN) * MM, (cfg.page_h - ys[r] + MARGIN - sh) * MM
                page = dst[i]
                for f in (page.set_mediabox, page.set_cropbox):
                    f(x, y, x + sw * MM, y + sh * MM)
                ob = mk.page_as_xobject(i, dst).as_pageobject()
                ob.set_matrix(pdfium.PdfMatrix().translate(x, y))
                page.insert_obj(ob)
                page.gen_content()
            dst.save(out)
    return {"pdf": str(out), "sheet": sheet.upper(), "orientation": "横" if sw > sh else "縦", "sheets_per_page": n}


def booklet_order(pages: int) -> list[tuple[int, int]]:
    """右開きの冊子の面付け。1枚ずつ、外側・内側の順に (左, 右) のページ番号を返す。

    重ねて折ると、1ページ目が表紙、最後が裏表紙になる。足りないページは末尾の白紙になる。
    """
    n = math.ceil(pages / 4) * 4
    return [side for s in range(0, n // 2, 2) for side in ((s + 1, n - s), (n - s - 1, s + 2))]


def booklet_pdf(pdf: Path, cfg: Config) -> dict:
    """A3横の両面に4ページを並べる。折るとA4の新聞になる。"""
    w, h = SHEETS["a3"][::-1]
    out = pdf.with_name(f"{pdf.stem}-booklet.pdf")
    with pdfium.PdfDocument(pdf) as src, pdfium.PdfDocument.new() as seq:
        n = len(src)
        order = [q for side in booklet_order(n) for q in side]
        seq.import_pages(src, [q - 1 for q in order if q <= n])
        for i, q in enumerate(order):
            if q > n:
                seq.new_page(cfg.page_w * MM, cfg.page_h * MM, i)
        raw = pdfium.raw.FPDF_ImportNPagesToOne(seq, w * MM, h * MM, 2, 1)
        if not raw:
            raise RuntimeError("冊子のPDFを作れませんでした")
        with pdfium.PdfDocument(raw) as dst:
            dst.save(out)
    return {"pdf": str(out), "sheets": len(order) // 4, "blank_pages": len(order) - n}


def _marks(k: Ink, name, size, box, tx, ty, xcut, ycut, c, r):
    """紙面の外側の余白に、継ぎ目の印と貼り方を書く。"""
    x0, y0, w, h = box
    X, Y = lambda x: x - tx + MARGIN, lambda y: y - ty + MARGIN
    left, right, top = X(x0), X(x0 + w), Y(y0)
    k.gray(.35)
    for j, y in enumerate(ycut):
        if j not in (r - 1, r):
            continue
        for a, b in ((left - 6, left - 1), (right + 1, right + 6)):
            k.line(a, Y(y), b, Y(y), .2)
        s = "この線で切る" if j == r else "前の紙をこの線に合わせて貼る"
        lx = left - 3.5 if left - 6 >= 0 else right + 3.5
        if 0 < lx < size[0]:
            k.vtext("gothic", s, lx, Y(y) - len(s) * 2.7 - 1 if j == r else Y(y) + 1.2, 2.5, 2.5, 2.7)
    for j, x in enumerate(xcut):                       # 右の紙が先。左の紙はその下に入る
        if j not in (c - 1, c):
            continue
        for a in (top - 6, Y(y0 + h) + 1):
            k.line(X(x), a, X(x), a + 5, .2)
        if top - 6 >= 0:
            k.htext("gothic", "この線で切る" if j == c - 1 else "右の紙をこの線に合わせて貼る", X(x) + (1.2 if j == c - 1 else -1.2),
                    top - 5, 2.5, "l" if j == c - 1 else "r")
    if 0 < right + 3.5 < size[0]:
        k.vtext("gothic", name, right + 3.5, size[1] / 2 - 12, 2.5, 2.5, 2.7)
    k.gray(0)
