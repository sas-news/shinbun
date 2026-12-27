"""コマンド。--json を付けると機械向けの結果だけを標準出力に出す。"""
from __future__ import annotations
import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path
from . import guide
from .model import PRESETS, Config, Edition, load_config, load_edition
from .sections import table as section_table

TEMPLATE = """---
題字: 日日新聞
号数: 1
天気: 東京 晴れのち曇り 11 3 10
---
# [トップ] ここに主見出し
## ここに脇見出し
前文。いつ、どこで、誰が、何をしたかを書きます。トップは550〜750字が目安です。

改行で段落が分かれます。詳しい中身、背景、関係者の声、これからの予定と続けます。

# [準トップ] 二番目の記事
## 脇見出し
本文(280〜420字)。

# [記事] 三番目の記事
## 脇見出し
本文(200〜300字)。

# [短信] 短い記事
本文(60〜120字)。

# [コラム] 題名
本文(230〜300字)。
"""


def spec(cfg: Config) -> dict:
    """原稿を書く側が知りたいこと(目安の本数と字数、書式)。"""
    return {
        **guide.lengths(cfg),
        "headline_chars": [8, 12], "subhead_chars": [8, 16],
        "notes": ["入りきらない記事は自動で次の面へ回る。本文が無断で削られることはない",
                  "本文は常体。重要なことから書き、100字前後で改行して段落を分ける",
                  "短い記事を多く並べるより、主な記事を長くするほうが新聞らしい",
                  "書く前に手引き(shinbun guide / get_guide)を読む。checkの ready が true になるまで直す",
                  "字数は目安。過不足は写真・見出し・詰め・広告で自動調整する"],
        "kinds": {"news": "ふつうの記事", "box": "囲み記事", "column": "1面下のコラム", "editorial": "社説(オピニオン面)"},
        "sections": {n: x.about for n, x in section_table(cfg.sections).items()},
        "markdown_example": TEMPLATE,
        "json_schema": Edition.model_json_schema(),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(prog="shinbun", description="Shinbun: 記事を渡すと日本の新聞のPDFを作る")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--paper", choices=PRESETS, default="a3", help="判型")
        p.add_argument("--color", metavar="all|1,8", help="写真をカラーにする。ページ番号でも選べる(省くと白黒)")
        p.add_argument("--config", help="設定ファイル(TOML)")
        p.add_argument("--set", action="append", default=[], metavar="名前=値", help="設定を1つ変える。例: --set chars=13")
        p.add_argument("--json", action="store_true", help="結果をJSONで出す")
    b = sub.add_parser("build", help="PDFを作る")
    c = sub.add_parser("check", help="PDFを作らず、どこに何行で入るかを調べる")
    for p in (b, c):
        p.add_argument("edition", help="原稿(.md / .json)")
        p.add_argument("--variant", type=int, default=0, help="別案の番号。0が最良案")
        common(p)
    b.add_argument("-o", "--out", default="out/shinbun.pdf")
    b.add_argument("--png", type=int, nargs="?", const=100, metavar="DPI", help="ページごとのPNG画像も出す(省くと100dpi)")
    b.add_argument("--jpg", type=int, nargs="?", const=150, metavar="DPI", help="ページごとのJPEG画像も出す(省くと150dpi)")
    b.add_argument("--split", choices=["a4", "a3"], help="原寸のまま小さい紙に分けた、貼り合わせ用のPDFも出す")
    b.add_argument("--booklet", action="store_true", help="A3の両面に4ページずつ並べ、折るとA4の新聞になるPDFも出す")
    common(sub.add_parser("spec", help="必要な本数・字数・書式を表示する"))
    common(sub.add_parser("sections", help="面の型(プリセット)を一覧する"))
    sub.add_parser("guide", help="紙面づくりの手引き(分量、記事と見出しの書き方、点検)を読む")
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
        if a.cmd == "guide":
            print(guide.text())
            return 0
        if a.cmd == "new":
            p = Path(a.path)
            if p.exists():
                raise FileExistsError(f"すでにあります: {p}")
            p.write_text(TEMPLATE, encoding="utf-8")
            print(f"{p} を作りました。書き方は shinbun guide 、書き終えたら shinbun build {p}")
            return 0
        cfg = load_config(a.paper, a.config, a.set + ([f"color={a.color}"] if a.color else []))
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
        from .compose import build, load_fonts
        from .export import booklet_pdf, split_pdf, to_images
        ed, base = load_edition(a.edition)
        out = Path(a.out) if a.cmd == "build" else None
        rep = build(ed, cfg, base, out, a.variant)
        for kind in ("png", "jpg"):
            if out and getattr(a, kind):
                rep[kind] = to_images(out, getattr(a, kind), kind, cfg)
        if out and a.split:
            rep["split"] = split_pdf(out, a.split, cfg, load_fonts(cfg))
        if out and a.booklet:
            rep["booklet"] = booklet_pdf(out, cfg)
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
    for w in rep["advice"]:
        print("手直し:", w)
    for w in rep["warnings"]:
        print("注意:", w)
    if out:
        print(f"{rep['pages']}ページ → {out}")
        if a.split:
            t = rep["split"]
            print(f"貼り合わせ用 1ページあたり{t['sheet']}{t['orientation']}{t['sheets_per_page']}枚 → {t['pdf']}")
        if a.booklet:
            t = rep["booklet"]
            blank = f"、末尾に白紙{t['blank_pages']}ページ" if t["blank_pages"] else ""
            print(f"冊子 A3両面{t['sheets']}枚{blank} → {t['pdf']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
