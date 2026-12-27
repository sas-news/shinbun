"""Webデモの配布物を out/site に作る。

    uv run --with fonttools python web/build.py

ツール本体(wheel)、字を絞った書体、見本を1か所に集める。置くだけで動く静的なサイトになる。
"""
from __future__ import annotations
import json
import shutil
import subprocess
from pathlib import Path
from fontTools import subset
from PIL import Image
from shinbun import guide
from shinbun.compose import FONTS, build
from shinbun.export import to_images
from shinbun.ink import find_font
from shinbun.model import Config, load_config, make_edition, parse_markdown
from shinbun.sections import SECTIONS

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "out" / "site"


def jis() -> set[int]:
    """JIS第1・第2水準の漢字と、かな、記号、英数字。"""
    out = set(range(0x20, 0x7F)) | set(map(ord, "髙﨑①②③④⑤⑥⑦⑧⑨⑩−–—‐・℃㎡"))
    for a in range(0xA1, 0xFF):
        for b in range(0xA1, 0xFF):
            try:
                out.add(ord(bytes([a, b]).decode("euc_jp")))
            except (UnicodeDecodeError, TypeError):
                pass
    return out


def fonts(to: Path):
    chars = jis()
    for name in sorted({Config().body_font, *FONTS.values()}):
        src = find_font(name)
        if not src:
            raise SystemExit(f"書体がありません: {name}。先に shinbun fonts を実行してください")
        o = subset.Options()
        o.layout_features, o.hinting, o.font_number = ["vert", "vrt2", "kern", "liga"], False, 0
        f = subset.load_font(src, o, dontLoadGlyphNames=True)
        s = subset.Subsetter(o)
        s.populate(unicodes=chars)
        s.subset(f)
        f.save(to / (Path(name).stem + ".otf"))


def sample(to: Path):
    """見本は examples/full.md の1面だけを使う。"""
    d = parse_markdown((ROOT / "examples/full.md").read_text("utf-8"))
    d = {k: d[k] for k in ("paper", "date", "number", "publisher", "weather") if k in d} | {
        "articles": [a for a in d["articles"] if a["section"] is None]}
    for a in d["articles"]:
        if a.get("photo"):
            p = Path(a["photo"]["path"])
            Image.open(ROOT / "examples" / p).save(to / f"{p.stem}.jpg", quality=88)
            a["photo"]["path"] = f"{p.stem}.jpg"
    (to / "sample.json").write_text(json.dumps(d, ensure_ascii=False), "utf-8")
    cfg = load_config()
    pdf = to / "sample.pdf"
    build(make_edition(d), cfg, to, pdf)
    Path(to_images(pdf, 110, "jpg", cfg)[0]).rename(to / "sample-page.jpg")
    pdf.unlink()


def main():
    shutil.rmtree(SITE, ignore_errors=True)
    for d in ("fonts", "sample"):
        (SITE / d).mkdir(parents=True)
    for f in ("index.html", "style.css", "app.js", "worker.js", "bridge.py"):
        shutil.copy(ROOT / "web" / f, SITE)
    subprocess.run(["uv", "build", "--wheel", "-q", "-o", str(SITE)], cwd=ROOT, check=True)
    (SITE / ".gitignore").unlink(missing_ok=True)
    fonts(SITE / "fonts")
    sample(SITE / "sample")
    info = {"wheel": next(SITE.glob("*.whl")).name, "fonts": sorted(p.name for p in (SITE / "fonts").iterdir()),
            "guide": guide.text(), "lengths": guide.lengths(load_config()),
            "sections": {n: s.about for n, s in SECTIONS.items() if s.kind == "news"}}
    (SITE / "info.json").write_text(json.dumps(info, ensure_ascii=False), "utf-8")
    print(f"{SITE}  {sum(p.stat().st_size for p in SITE.rglob('*') if p.is_file()) / 1e6:.1f}MB")


if __name__ == "__main__":
    main()
