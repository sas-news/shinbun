"""コマンド。--json を付けると機械向けの結果だけを標準出力に出す。"""
from __future__ import annotations
import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path
from .model import PRESETS, Config, Edition, load_config, load_edition
from .sections import table as section_table

TEMPLATE = """---
題字: 日日新聞
号数: 1
天気: 東京 晴れのち曇り 11 3 10
---
# [トップ] ここに主見出し
## ここに脇見出し
本文をここに書きます。

改行で段落が分かれます。

# [準トップ] 二番目の記事
## 脇見出し
本文。

# [短信] 短い記事
本文。

# [コラム] 題名
本文。
"""


def spec(cfg: Config) -> dict:
    """原稿を書く側が知りたいこと(目安の本数と字数、書式)。"""
    cells = (cfg.rows - 2) * cfg.lines * cfg.chars
    s = cells / 4284            # A3を1とした広さ
    n = lambda v: round(v * s / 10) * 10
    return {
        "front_page_guide": [
            {"role": "トップ", "priority": 1, "count": 1, "body_chars": [n(650), n(900)], "photo": "推奨"},
            {"role": "準トップ", "priority": 2, "count": 1, "body_chars": [n(400), n(600)]},
            {"role": "記事", "priority": 3, "count": "1〜2", "body_chars": [250, 450]},
            {"role": "短信", "priority": 4, "count": "1〜3", "body_chars": [80, 160]},
            {"role": "コラム", "kind": "column", "count": 1, "body_chars": [380, 520]}],
        "inner_page_guide": [
            {"role": "トップか準トップ", "priority": "1か2", "count": 1, "body_chars": [n(500), n(700)], "photo": "推奨"},
            {"role": "記事", "priority": 3, "count": "3〜4", "body_chars": [250, 450]},
            {"role": "囲みか小さな記事", "priority": 3, "count": "1〜2", "body_chars": [120, 200]},
            {"role": "短信", "priority": 4, "count": "2〜3", "body_chars": [50, 100]}],
        "inner_page_total_chars": n(2300),
        "headline_chars": [8, 13], "subhead_chars": [8, 16],
        "notes": ["入りきらない記事は自動で次の面へ回る。本文が無断で削られることはない",
                  "本文は常体。重要なことから書き、100字前後で改行して段落を分ける",
                  "短い記事を多く並べるより、主な記事を長くするほうが新聞らしい。中面は1面あたり7〜10本",
                  "字数は目安。過不足は写真・見出し・詰め・広告で自動調整する"],
        "kinds": {"news": "ふつうの記事", "box": "囲み記事", "column": "1面下のコラム", "editorial": "社説(オピニオン面)"},
        "sections": {n: x.about for n, x in section_table(cfg.sections).items()},
        "markdown_example": TEMPLATE,
        "json_schema": Edition.model_json_schema(),
    }


def to_png(pdf: Path, dpi: int) -> list[str]:
    import pypdfium2
    for old in pdf.parent.glob(f"{pdf.stem}-[0-9]*.png"):
        old.unlink()
    out = []
    with pypdfium2.PdfDocument(pdf) as doc:
        for i in range(len(doc)):
            p = pdf.with_name(f"{pdf.stem}-{i + 1:0{len(str(len(doc)))}}.png")
            doc[i].render(scale=dpi / 72).to_pil().save(p)
            out.append(str(p))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="shinbun", description="記事を渡すと日本の新聞のPDFを作る")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--paper", choices=PRESETS, default="a3", help="判型")
        p.add_argument("--config", help="設定ファイル(TOML)")
        p.add_argument("--set", action="append", metavar="名前=値", help="設定を1つ変える。例: --set chars=13")
        p.add_argument("--json", action="store_true", help="結果をJSONで出す")
    b = sub.add_parser("build", help="PDFを作る")
    c = sub.add_parser("check", help="PDFを作らず、どこに何行で入るかを調べる")
    for p in (b, c):
        p.add_argument("edition", help="原稿(.md / .json)")
        p.add_argument("--variant", type=int, default=0, help="別案の番号。0が最良案")
        common(p)
    b.add_argument("-o", "--out", default="out/shinbun.pdf")
    b.add_argument("--png", type=int, nargs="?", const=100, metavar="DPI", help="確認用の画像も出す")
    common(sub.add_parser("spec", help="必要な本数・字数・書式を表示する"))
    common(sub.add_parser("sections", help="面の型(プリセット)を一覧する"))
    n = sub.add_parser("new", help="原稿のひな形を作る")
    n.add_argument("path")
    sub.add_parser("fonts", help="足りない書体(Noto CJK)を取得する")
    for f in (sys.stdout, sys.stderr):                # Windowsでも日本語をそのまま出す
        if hasattr(f, "reconfigure"):
            f.reconfigure(encoding="utf-8")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "fonts":
            from .fonts import fetch
            got = fetch()
            print(f"{len(got)}個の書体を取得しました" if got else "書体はそろっています")
            return 0
        if a.cmd == "new":
            p = Path(a.path)
            if p.exists():
                raise FileExistsError(f"すでにあります: {p}")
            p.write_text(TEMPLATE, encoding="utf-8")
            print(f"{p} を作りました。書き終えたら: shinbun build {p}")
            return 0
        cfg = load_config(a.paper, a.config, a.set)
        if a.cmd == "sections":
            t = section_table(cfg.sections)
            if a.json:
                print(json.dumps({n: asdict(x) for n, x in t.items()}, ensure_ascii=False, indent=2))
            else:
                for n, x in t.items():
                    print(f"{n}{'　' * (6 - len(n))}{x.about}")
            return 0
        if a.cmd == "spec":
            print(json.dumps(spec(cfg), ensure_ascii=False, indent=2))
            return 0
        from .compose import build
        ed, base = load_edition(a.edition)
        out = Path(a.out) if a.cmd == "build" else None
        rep = build(ed, cfg, base, out, a.variant)
        if out and a.png:
            rep["png"] = to_png(out, a.png)
    except Exception as e:                      # 入口なので、利用者向けの短い説明に変えて返す
        if getattr(a, "json", False):
            print(json.dumps({"error": str(e)}, ensure_ascii=False))
        else:
            print(f"エラー: {e}", file=sys.stderr)
        return 1
    if a.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0
    for r in rep["articles"]:
        sq = f"(詰め{r['squeezed_lines']}行)" if r.get("squeezed_lines") else ""
        print(f"{r['page']}面 {r['row']}段目から{r['rows']}段 {r['lines']:>3}行{sq}  {r['headline']}")
    for w in rep["warnings"]:
        print("注意:", w)
    if out:
        print(f"{rep['pages']}ページ → {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
