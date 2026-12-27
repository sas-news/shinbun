"""ブラウザーの中で、画面とツール本体をつなぐ。"""
import json
from pathlib import Path
from shinbun.compose import Memo, Unfinished, build, load_fonts
from shinbun.export import booklet_pdf, split_pdf, to_images
from shinbun.model import load_config, make_edition, parse_markdown

WORK = Path("/work")
WORK.mkdir(exist_ok=True)
PDF = WORK / "shinbun.pdf"
last, drawn, memo = None, b"", Memo()


def _config(opt):
    return load_config(opt["paper"], None, [f"color={'all' if opt['color'] else 'none'}", f"sample_ads={opt['ads']}"])


def render(edition: str, option: str) -> str:
    """紙面を組む。draftなら前と同じ形で素早く組み、そうでなければ少しずつ案を比べて仕上げる。

    仕上げが終わらなければ {"later": true} を返す。同じ中身でもう一度呼ぶと、続きから進む。
    """
    global last, drawn
    opt = json.loads(option)
    last = _config(opt)
    memo.start(opt["draft"], None if opt["draft"] else .4)
    try:
        rep = build(make_edition(json.loads(edition)), last, WORK, PDF, opt["variant"], memo, areas=True)
    except Unfinished:
        return json.dumps({"later": True})
    data = PDF.read_bytes()
    rep["same"], drawn = data == drawn, data
    rep["images"] = [] if rep["same"] else to_images(PDF, 110 if opt["paper"] == "a3" else 85, "jpg", last)
    return json.dumps(rep, ensure_ascii=False)


def export(kind: str) -> str:
    """直前に組んだ紙面を書き出し、できたファイルの場所を返す。"""
    if kind == "a4":
        out = [split_pdf(PDF, "a4", last, load_fonts(last))["pdf"]]
    elif kind == "booklet":
        out = [booklet_pdf(PDF, last)["pdf"]]
    elif kind == "jpg":
        out = to_images(PDF, 200, "jpg", last)
    else:
        out = [str(PDF)]
    return json.dumps(out)


def parse(text: str) -> str:
    return json.dumps(parse_markdown(text.replace("\r\n", "\n").lstrip("\ufeff")), ensure_ascii=False, default=str)
