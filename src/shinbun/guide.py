"""記事を用意する側への助言。分量の目安と、足りない紙面への具体的な直し方。"""
from __future__ import annotations
import math
from pathlib import Path
from .model import Config
from .text import units


def text() -> str:
    return Path(__file__).with_name("guide.md").read_text("utf-8")


def lengths(cfg: Config) -> dict:
    """本数と字数の目安。A3で見本を組んだ実測値を、紙面の広さに合わせて伸ばす。"""
    s = (cfg.rows - 2) * cfg.lines * cfg.chars / 4284
    n = lambda *v: [round(x * s / 10) * 10 for x in v]
    return {
        "front_page_guide": [
            {"role": "トップ", "priority": 1, "count": 1, "body_chars": n(550, 750), "photo": "推奨"},
            {"role": "準トップ", "priority": 2, "count": 1, "body_chars": n(280, 420)},
            {"role": "記事", "priority": 3, "count": "1〜2", "body_chars": n(200, 300)},
            {"role": "短信", "priority": 4, "count": "1〜2", "body_chars": [60, 120]},
            {"role": "コラム", "kind": "column", "count": 1, "body_chars": [230, 300]}],
        "front_page_total_chars": n(1500, 1800),
        "inner_page_guide": [
            {"role": "トップか準トップ", "priority": "1か2", "count": 1, "body_chars": n(500, 650), "photo": "推奨"},
            {"role": "記事", "priority": 3, "count": "2〜3", "body_chars": n(280, 420)},
            {"role": "小さな記事か囲み", "priority": 3, "count": "1〜2", "body_chars": [130, 250]},
            {"role": "短信", "priority": 4, "count": "2〜3", "body_chars": [40, 80]}],
        "inner_page_total_chars": n(1700, 2000),
    }


def review(pages, cfg: Config) -> tuple[bool, list[str]]:
    """割り付けの結果から、(このまま出してよいか, 直し方) を返す。"""
    ready, out = True, []
    size = lambda a: len(a.body.replace("\n", ""))
    front_min = lengths(cfg)["front_page_guide"][0]["body_chars"][0]
    for pg in pages:
        if pg.st.kind != "news":
            continue
        c = pg.cfg
        arts = [pg.items[q.art].art for q in pg.places if q.art >= 0]
        fill = sum((q.ends[0] - q.s) * q.k for q in pg.places if q.kind == "fill")
        free = max(0, c.rows - pg.rows - math.ceil(c.rows / 3)) * c.lines + fill      # 紙面下の広告は1/3まで普通
        news = [a for a in arts if a.kind == "news"]
        lead = max(news, key=size, default=None)
        if free > c.lines * .65:
            add = max(100, round(free * c.chars * .65, -2))                          # 見出しの分を差し引く
            s = f"{pg.no}面({pg.name}): 記事が足りず、広告が多くなっています。本文をあと約{add:.0f}字足してください"
            if lead:
                s += f"。まず「{lead.headline}」(今は{size(lead)}字)に、経緯、比較、影響、今後の予定を足すのがよいです"
            if pg.no > 1:
                s += "。材料がなければ、この面をなくして記事をほかの面へ移してください"
            out.append(s)
            ready &= free <= c.lines * 1.65
        if pg.no == 1 and news and size(news[0]) < front_min * .7:
            ready = False
            out.append(f"1面のトップ「{news[0].headline}」が{size(news[0])}字と短く、見出しばかりが目立ちます。"
                       f"{front_min}字以上を目安に書き足すか、材料の多い記事と入れ替えてください")
        if len(news) >= 4 and size(lead) < 250:
            ready = False
            out.append(f"{pg.no}面({pg.name}): 短い記事ばかりです。1本を選んで{front_min}字前後まで厚くしてください")
        for a in news:
            if sum(u.adv for u in units(a.headline)) > 20:
                out.append(f"「{a.headline}」は見出しが長すぎます。8〜12字(2行なら16字まで)にし、残りを脇見出しへ移してください")
    return bool(ready), out
