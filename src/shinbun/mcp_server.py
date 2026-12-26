"""エージェント用の入口(MCP, stdio)。CLIと同じ処理を呼ぶだけ。"""
from __future__ import annotations
import os
from pathlib import Path
from typing import Literal
from mcp.server.mcpserver import MCPServer
from . import guide
from .cli import spec
from .compose import build, load_fonts
from .export import booklet_pdf, split_pdf, to_images
from .model import Edition, load_config, make_edition

mcp = MCPServer("shinbun", instructions=(
    "記事を渡すと日本の新聞のPDFを作る。手順: get_guide で紙面づくりの手引きを読む → get_spec で書式を見る → "
    "材料を集めて記事を書く → check_newspaper の ready が true になるまで advice に従って直す → render_newspaper に渡す。"
    "短い要約を並べただけでは広告だらけの紙面になる。材料が足りないときは面を減らし、事実を作らない。"
    "割り付けや見出しの大きさは自動なので指示しなくてよい。"))
OUT = Path(os.environ.get("SHINBUN_OUT", Path.home() / "shinbun")).resolve()


@mcp.tool()
def get_guide() -> str:
    """紙面づくりの手引き。必要な分量、記事と見出しの書き方、手順、点検項目。記事を書く前に必ず読む。"""
    return guide.text()


@mcp.tool()
def get_spec(paper: str = "a3") -> dict:
    """原稿の書式と、紙面に必要な記事の本数・字数の目安を返す。paperは a3 か blanket。"""
    return spec(load_config(paper))


@mcp.tool()
def check_newspaper(edition: Edition, paper: str = "a3") -> dict:
    """PDFを作らずに、各記事が何面のどこに何行で入るかを返す。readyがfalseなら、adviceに従って記事を直してもう一度呼ぶ。"""
    return build(make_edition(edition.model_dump(mode="json")), load_config(paper), OUT, None)


@mcp.tool()
def render_newspaper(edition: Edition, paper: str = "a3", variant: int = 0, preview: bool = False,
                     color: bool | list[int] = False, split: Literal["a4", "a3"] | None = None,
                     image: Literal["png", "jpg"] | None = None, dpi: int = 150,
                     booklet: bool = False) -> dict:
    """新聞のPDFを作り、保存先と割り付け結果を返す。variantを変えると別案になる。

    preview: 確認用の粗いPNGも出す。color: 写真をカラーにする。trueで全ページ、[1, 8]でそのページだけ。
    split: 小さい紙に原寸で分けた、貼り合わせ用のPDFも出す。image: ページごとの画像をdpiの細かさで出す。
    booklet: A3の両面に4ページずつ並べ、折るとA4の新聞になる右開きのPDFも出す。
    """
    ed = make_edition(edition.model_dump(mode="json"))
    out = OUT / f"{ed.date:%Y-%m-%d}-{paper}.pdf"
    cfg = load_config(paper).model_copy(update={"color": color})
    rep = build(ed, cfg, OUT, out, variant)
    if preview and image != "png":
        rep["png"] = to_images(out, 80, "png", cfg)
    if image:
        rep[image] = to_images(out, dpi, image, cfg)
    if split:
        rep["split"] = split_pdf(out, split, cfg, load_fonts(cfg))
    if booklet:
        rep["booklet"] = booklet_pdf(out, cfg)
    return rep


def main():
    mcp.run()


if __name__ == "__main__":
    main()
