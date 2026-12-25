"""エージェント用の入口(MCP, stdio)。CLIと同じ処理を呼ぶだけ。"""
from __future__ import annotations
import os
from pathlib import Path
from mcp.server.mcpserver import MCPServer
from .cli import spec, to_png
from .compose import build
from .model import Edition, load_config, make_edition

mcp = MCPServer("shinbun", instructions=(
    "記事を渡すと日本の新聞のPDFを作る。手順: get_spec で必要な本数と字数を見る → 記事を書く → "
    "render_newspaper に渡す。割り付けや見出しの大きさは自動なので指示しなくてよい。"))
OUT = Path(os.environ.get("SHINBUN_OUT", Path.home() / "shinbun")).resolve()


@mcp.tool()
def get_spec(paper: str = "a3") -> dict:
    """原稿の書式と、紙面に必要な記事の本数・字数の目安を返す。paperは a3 か blanket。"""
    return spec(load_config(paper))


@mcp.tool()
def check_newspaper(edition: Edition, paper: str = "a3") -> dict:
    """PDFを作らずに、各記事が何面のどこに何行で入るかを返す。"""
    return build(make_edition(edition.model_dump(mode="json")), load_config(paper), OUT, None)


@mcp.tool()
def render_newspaper(edition: Edition, paper: str = "a3", variant: int = 0, preview: bool = False) -> dict:
    """新聞のPDFを作り、保存先と割り付け結果を返す。variantを変えると別案になる。"""
    ed = make_edition(edition.model_dump(mode="json"))
    out = OUT / f"{ed.date:%Y-%m-%d}-{paper}.pdf"
    rep = build(ed, load_config(paper), OUT, out, variant)
    if preview:
        rep["png"] = to_png(out, 80)
    return rep


def main():
    mcp.run()


if __name__ == "__main__":
    main()
