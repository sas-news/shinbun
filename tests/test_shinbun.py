import asyncio
import json
import os
from pathlib import Path
import pytest
from shinbun import cli, compose
from shinbun.model import load_config, load_edition, make_edition
from shinbun.text import NO_END, NO_START, fit_line, make_body

SAMPLE = Path(__file__).parent.parent / "examples/aohama.md"
LONG = "市は25日、「新しい図書館」を来春に開くと発表した。総額は1200万円で、カフェーも備える。" * 6


def used(ed, cfg, seed=0):
    return compose.plan(ed, cfg, SAMPLE.parent, seed)


def check_pages(pages):
    """重なりとすき間がなく、本文が全部入る。"""
    for pg in pages:
        if pg.st.kind != "news":
            continue
        g, W = {}, pg.cfg.lines

        def put(d, a, b):
            for l in range(a, b):
                assert 0 <= l < W and 0 <= d < pg.rows
                assert (d, l) not in g, "重なり"
                g[d, l] = 1
        for f in pg.fixed:
            for d in range(f.a, f.a + f.k):
                put(d, f.s, f.e)
        for q in pg.places:
            t = 1 if q.head and q.head.banner else 0
            cap = 0
            for d, (s, e) in enumerate(zip(q.starts, q.ends)):
                put(q.a + d, s, e)
                if q.kind == "fill":
                    continue
                cap += 0 if t and d == 0 else e - s - (q.kind == "box")
                if q.kind == "box" or d < t + q.head.rows:
                    if not (t and d == 0):
                        put(q.a + d, q.s, s)
                        assert s - q.s == q.head.w                # 本文は必ず見出しの隣から始まる
                if q.photo and q.photo[0] <= q.a + d < q.photo[0] + q.photo[1]:
                    assert q.photo[2] + q.photo[3] == e - (q.kind == "box") and q.photo[2] >= s
                    cap -= q.photo[3]
            if q.art >= 0:
                n = len(pg.items[q.art].body.at(q.n))
                assert n <= q.n <= cap <= q.n + 4, "本文があふれる"
        assert len(g) == pg.rows * W, "すき間"


def ids(pages):
    return sorted([p.items[q.art].art.id for p in pages for q in p.places if q.art >= 0]
                  + [f.data[0].id for p in pages for f in p.fixed if f.kind in ("column", "editorial")])


@pytest.mark.parametrize("n", [11, 12, 13])
def test_line_breaking(n):
    b = make_body(LONG, n, "western")
    for size in (b.nmax, b.nmin):
        ls = b.at(size)
        src = "".join(u.text for u in sum((l for l, _ in ls), []))
        assert src == "".join(u.text for u in sum((l for l, _ in b.at(b.nmax)), []))
        for i, (l, last) in enumerate(ls):
            assert i == 0 or l[0].text not in NO_START
            assert last or l[-1].text not in NO_END
            u, y, a = fit_line(l, n, last)[-1]
            assert y + a <= n + 1e-6
            if not last:
                assert not (l[-1].text in "０１２３４５６７８９" and ls[i + 1][0][0].text in "０１２３４５６７８９")


@pytest.mark.parametrize("paper,seed,sets", [("a3", 0, []), ("a3", 3, []), ("blanket", 0, []), ("a3", 0, ["chars=13"])])
def test_sample_layout(paper, seed, sets):
    ed, _ = load_edition(str(SAMPLE))
    cfg = load_config(paper, None, sets)
    pages = used(ed, cfg, seed)
    check_pages(pages)
    assert ids(pages) == sorted(a.id for a in ed.articles)


@pytest.mark.parametrize("arts", [
    [dict(headline="短い記事", body="一行だけ。")],
    [dict(headline="とても長い見出しがついた記事をそのまま渡した場合の動作を確かめる", body=LONG)],
    [dict(headline="長文の記事", subheads=["続きは次の面へ"], body="\n".join([LONG] * 14)), dict(headline="もう一本", body=LONG)],
    [dict(headline=f"記事その{i}", body=LONG[:150 + i * 20], priority=1 + i % 4) for i in range(18)],
    [dict(headline="潮風", body=LONG, kind="column")],
])
def test_odd_input(arts, tmp_path):
    ed, cfg = make_edition({"articles": arts}), load_config()
    pages = used(ed, cfg)
    check_pages(pages)
    if len(arts) == 2:                       # 長文は分割されても文章が欠けない
        parts = [p.items[q.art].art for p in pages for q in p.places if q.art >= 0]
        n = sum(a.body.count("図書館") for a in parts)
        assert n == sum(a["body"].count("図書館") for a in arts)


def test_all_sections():
    ed, _ = load_edition(str(SAMPLE.parent / "full.md"))
    pages = used(ed, load_config())
    check_pages(pages)
    assert ids(pages) == sorted(a.id for a in ed.articles)
    by = {p.name: p for p in pages}
    kinds = lambda n: {f.kind for f in by[n].fixed}
    assert kinds("社会") == {"comic"} and kinds("オピニオン") == {"editorial"}
    assert kinds("経済") == kinds("スポーツ") == {"table"}
    assert by["オピニオン"].cfg.rows < by["経済"].cfg.rows and pages[-1].name == "テレビ"


def test_switch_presets():
    art = [dict(headline=f"記事{i}の見出し", body=LONG, section=x) for i, x in enumerate(["うみ", "うみ", "社会", None])]
    d = {"articles": art, "pages": [{"name": "社会"}, {"name": "うみ", "preset": "スポーツ"}, {"name": "全面広告"}]}
    pages = used(make_edition(d), load_config())
    check_pages(pages)
    assert [(p.name, p.st.font) for p in pages[1:3]] == [("社会", "gothic"), ("うみ", "gothic")]
    assert pages[2].st.head_scale == 1.35 and pages[3].st.kind == "ad"
    d["pages"][1]["preset"] = "なし"
    with pytest.raises(ValueError, match="面の型"):
        used(make_edition(d), load_config())


def test_box_text_stays_inside_frame():
    """囲みの字が二重枠の内側の線にかからない。"""
    for paper in ("a3", "blanket"):
        cfg = load_config(paper)
        pt = compose.Painter.__new__(compose.Painter)
        pt.cfg = cfg
        for k in (2, 3, 5):
            y0, pitch, ch = pt.inset(1, k)
            gap = pitch - cfg.chars * ch
            assert y0 + gap / 2 > pt.Y(1) + 1 + 1 + .5
            assert y0 + k * pitch - gap / 2 < pt.Y(1 + k) - 1 - 1 - .5


def test_cli_json(tmp_path, capsys):
    out = tmp_path / "a.pdf"
    assert cli.main(["build", str(SAMPLE), "-o", str(out), "--json"]) == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["pages"] == 2 and out.read_bytes()[:4] == b"%PDF"
    bad = tmp_path / "b.md"
    bad.write_text(encoding="utf-8", data="# 見出し\n![x](nai.png)\n本文。\n")
    assert cli.main(["check", str(bad), "--json"]) == 1
    assert "写真がありません" in json.loads(capsys.readouterr().out)["error"]


def test_mcp_tools(tmp_path, monkeypatch):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    import sys

    async def go():
        p = StdioServerParameters(command=sys.executable, args=["-m", "shinbun.mcp_server"], env={"SHINBUN_OUT": str(tmp_path), **{k: v for k, v in os.environ.items() if k == "SHINBUN_FONTS"}})
        async with stdio_client(p) as (r, w), ClientSession(r, w) as s:
            await s.initialize()
            assert {t.name for t in (await s.list_tools()).tools} == {"get_guide", "get_spec", "check_newspaper", "render_newspaper"}
            res = await s.call_tool("render_newspaper", {"edition": {"articles": [{"headline": "試験の記事", "body": LONG}]}})
            assert not res.is_error, res.content
            return json.loads(res.content[0].text)
    assert Path(asyncio.run(go())["pdf"]).exists()


def test_short_articles_use_one_row(tmp_path, capsys):
    cli.main(["build", str(SAMPLE.parent / "men.md"), "-o", str(tmp_path / "o.pdf"), "--json"])
    rep = json.loads(capsys.readouterr().out)
    assert sum(a.get("rows") == 1 for a in rep["articles"]) >= 10
    assert "onsen" in [a["ad"] for a in rep["ads"]]


def test_ad_shelf(tmp_path):
    from PIL import Image
    from shinbun import furniture as fu
    from shinbun.model import load_ads
    d = tmp_path / "ads"
    d.mkdir()
    Image.new("L", (300, 200), 128).save(d / "photo.png")
    (d / "a.toml").write_text(encoding="utf-8", data='[[ads]]\nuse = "must"\ntitle = "必ず"\ncompany = "甲"\n'
                              '[[ads]]\ntitle = "文化だけ"\ncompany = "乙"\nsections = ["文化"]\n')
    ads = load_ads(d)
    assert [a.label for a in ads] == ["必ず", "文化だけ", "photo"]
    pool = fu.AdPool(make_edition({"articles": [{"headline": "見出し", "body": "本文。"}]}), d, False, False, ads)
    pool.begin(1, "1面")
    assert pool.pick(150, 100).label == "必ず"                       # 必ず載せる広告が先
    assert pool.pick(150, 100, strip=False).label == "photo"         # 面の条件が合わない広告は出ない
    assert pool.pick(30, 40, strip=False) is None                    # 小さくて読めない枠には入れない
    pool.begin(2, "文化")
    assert pool.pick(30, 200, strip=False).label == "文化だけ"
    (d / "b.toml").write_text(encoding="utf-8", data='[[ads]]\nimage = "nai.png"\n')
    with pytest.raises(FileNotFoundError):
        load_ads(d)


@pytest.mark.parametrize("w,h", [(136, 127), (136, 62), (273, 84), (60, 170), (150, 100), (140, 100)])
def test_image_ads_leave_no_blank(w, h):
    """画像広告は比率を保ち、余りには別の広告を組めるだけの大きさがある。"""
    from shinbun import furniture as fu
    for asp in (1.5, 1.0, .6):
        iw, ih, how = fu.image_fit(asp, w, h)
        assert iw <= w + 1e-6 and ih <= h + 1e-6
        if how == "split":
            assert abs(iw / ih - asp) < 1e-6 and max(w - iw, h - ih) >= fu.MIN_AD
        elif how == "snug":
            assert (iw, ih) == (w, h) and abs(w / h / asp - 1) < .06


def test_advice(tmp_path, capsys):
    """薄い紙面は ready にならず、直す記事が分かる。見本はそのまま出せる。"""
    thin = {"articles": [dict(headline=f"短い記事その{i}", body=LONG[:120], priority=min(i, 4)) for i in range(1, 7)]}
    rep = compose.build(make_edition(thin), load_config(), tmp_path, None)
    assert rep["ready"] is False and "短い記事その1" in " ".join(rep["advice"])
    ed, base = load_edition(str(SAMPLE.parent / "full.md"))
    assert compose.build(ed, load_config(), base, None)["ready"] is True
    assert cli.main(["guide"]) == 0
    assert "分量の目安" in capsys.readouterr().out


@pytest.mark.parametrize("paper,sheet,n,size", [("a3", "a4", 2, (297, 210)), ("blanket", "a4", 4, (210, 297)), ("blanket", "a3", 2, (420, 297))])
def test_split_sheets(tmp_path, paper, sheet, n, size):
    """原寸のまま、どの紙も刷れる範囲に収まり、紙面全体を重なり付きで覆う。"""
    import pypdfium2
    from shinbun import export
    cfg = load_config(paper)
    out = tmp_path / "a.pdf"
    ed = make_edition({"articles": [dict(headline="見出しの文字", body=LONG)]})
    compose.build(ed, cfg, tmp_path, out)
    rep = export.split_pdf(out, sheet, cfg, compose.load_fonts(cfg))
    assert rep["sheets_per_page"] == n
    with pypdfium2.PdfDocument(out) as a, pypdfium2.PdfDocument(rep["pdf"]) as b:
        assert len(b) == n * len(a)
        assert [round(v / 72 * 25.4) for v in b[0].get_size()] == list(size)
    for length, start, s in ((cfg.lines * cfg.line_pitch + 1, 11, size[0]), (cfg.rows * cfg.row_pitch + 12, 9, size[1])):
        at, cuts = export.tiles(length, start, s)
        p = s - 2 * export.MARGIN
        assert at[0] <= start + 1e-6 and at[-1] + p >= start + length - 1e-6
        assert all(y + export.LAP[0] <= x + p + 1e-6 for x, y in zip(at, at[1:]))
    if paper == "a3":
        with pytest.raises(ValueError, match="分割は要りません"):
            export.split_pdf(out, "a3", cfg, compose.load_fonts(cfg))


@pytest.mark.parametrize("n", [1, 4, 7, 8])
def test_booklet_order(n):
    """重ねて折り、右開きでめくると、ページが順に並ぶ。"""
    from shinbun.export import booklet_order
    sides = booklet_order(n)
    total = len(sides) * 2
    assert total % 4 == 0 and total - n < 4
    outer, inner = sides[::2], sides[1::2]
    # 表紙側の半分: 外側の左の裏は、内側の右。裏表紙側はその逆順
    front = [q for o, i in zip(outer, inner) for q in (o[0], i[1])]
    back = [q for o, i in reversed(list(zip(outer, inner))) for q in (i[0], o[1])]
    assert front + back == list(range(1, total + 1))


def test_booklet_pdf(tmp_path, capsys):
    import pypdfium2
    out = tmp_path / "a.pdf"
    assert cli.main(["build", str(SAMPLE), "-o", str(out), "--booklet", "--json"]) == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["pages"] == 2 and rep["booklet"]["sheets"] == 1 and rep["booklet"]["blank_pages"] == 2
    with pypdfium2.PdfDocument(rep["booklet"]["pdf"]) as d:
        assert len(d) == 2 and [round(v / 72 * 25.4) for v in d[0].get_size()] == [420, 297]

        def dark(i, right):                     # 外側は左に1ページ、内側は右に2ページ。残りは白紙
            im = d[i].render(scale=.5).to_pil().convert("L")
            half = im.crop((im.width // 2 * right, 0, im.width // 2 * (1 + right), im.height))
            return sum(half.histogram()[:128]) > 500
        assert [dark(0, 0), dark(0, 1), dark(1, 0), dark(1, 1)] == [True, False, False, True]


def test_memo_keeps_result(tmp_path):
    """書きながら組み直しても、仕上がりは最初から組んだときと同じになる。"""
    ed, base = load_edition(SAMPLE)
    cfg, memo = load_config(), compose.Memo()
    places = lambda pages: [p.places for p in pages]
    lay = lambda e, m=None: compose.plan(e.model_copy(deep=True), cfg, base, 0, m)
    assert places(lay(ed, memo)) == places(lay(ed))
    ed.articles[0].body += "\n" + "段落を足して行数を変える。" * 8
    memo.start(draft=True)
    lay(ed, memo)
    assert not memo.settled
    n = 0
    while True:                                    # 時間を区切っても、続きから進んで終わる
        memo.start(seconds=.2)
        n += 1
        try:
            got = lay(ed, memo)
            break
        except compose.Unfinished:
            assert n < 200
    assert n > 1 and places(got) == places(lay(ed))


def test_areas_cover_articles():
    ed, base = load_edition(SAMPLE)
    rep = compose.build(ed, load_config(), base, None, areas=True)
    assert {a["id"] for a in rep["articles"]} <= {a["id"] for a in rep["areas"]}
    assert all(0 <= x and 0 <= y and x + w <= 1 and y + h <= 1 for a in rep["areas"] for x, y, w, h in a["rects"])


def test_pure_drawing_matches_cairo(tmp_path):
    """Cairoを使わない書き出しでも、同じ紙面になる。"""
    import subprocess
    import sys
    import pypdfium2
    from PIL import ImageChops, ImageStat
    im = []
    for pure in ("", "1"):
        out = tmp_path / f"p{pure}.pdf"
        subprocess.run([sys.executable, "-m", "shinbun.cli", "build", str(SAMPLE), "-o", str(out)], check=True,
                       capture_output=True, env={**os.environ, "SHINBUN_PURE": pure})
        with pypdfium2.PdfDocument(out) as d:
            im.append([d[i].render(scale=1.5).to_pil().convert("L") for i in range(len(d))])
    assert len(im[0]) == len(im[1]) == 2
    for a, b in zip(*im):
        assert ImageStat.Stat(ImageChops.difference(a, b)).mean[0] < 6


def test_color_pages(tmp_path, capsys):
    """既定は白黒。選んだページの写真だけがカラーになる。"""
    from PIL import Image
    Image.new("RGB", (300, 200), (220, 40, 40)).save(tmp_path / "p.png")
    src = tmp_path / "a.md"
    src.write_text(encoding="utf-8", data=f"# [トップ] 見出しの文字\n![](p.png)\n{LONG}\n\n# [社会/トップ] 二つ目の記事\n![](p.png)\n{LONG}\n")

    def red(*args):
        assert cli.main(["build", str(src), "-o", str(tmp_path / "o.pdf"), "--jpg", "40", "--json", *args]) == 0
        return [max(r - g for _, (r, g, b) in Image.open(f).convert("RGB").getcolors(1 << 20)) > 80
                for f in json.loads(capsys.readouterr().out)["jpg"]]
    assert red() == [False, False]
    assert red("--color", "2") == [False, True]
    assert red("--color", "all") == [True, True]
    assert cli.main(["check", str(src), "--color", "赤", "--json"]) == 1


def test_headline_keeps_words():
    from shinbun.layout import split_headline
    assert not any(x.endswith("MiniCP") or x.startswith("-o") for x in split_headline("MiniCPM-o 5.5公開", 38, 17))


def test_tv_reports_dropped_details(tmp_path, capsys):
    src = tmp_path / "tv.md"
    long = "▽".join(["とても長い説明" * 9] * 40)
    src.write_text(encoding="utf-8", data="---\n題字: 試\n日付: 2026-12-27\n面: テレビ\n---\n# [トップ] 見出し\n本文です。\n\n" + "".join(
        f"# [テレビ] {c}局\n5:00 朝の番組 | 説明\n5:55 {n} | {d}\n6:00 次の番組\n23:00 夜の番組\n\n"
        for c, n, d in [("甲", "短い番組", long), *((x, "普通", "") for x in "乙丙丁戊己")]))
    cli.main(["build", str(src), "-o", str(tmp_path / "o.pdf"), "--json"])
    w = " ".join(json.loads(capsys.readouterr().out)["warnings"])
    assert "説明を省いた番組が1本" in w and "短い番組" in w


def test_outline_drawing(tmp_path, monkeypatch):
    """書体を埋め込めない環境(Windowsなど)では、字を輪郭で描く。"""
    from PIL import Image
    from shinbun import ink
    if ink._libs:
        monkeypatch.setattr(ink, "_libs", None)
    out = tmp_path / "o.pdf"
    src = tmp_path / "a.md"
    src.write_text(encoding="utf-8", data="# [トップ] 見出しの文字\n" + LONG + "\n")
    assert cli.main(["build", str(src), "-o", str(out), "--png", "50"]) == 0
    assert b"/FontFile" not in out.read_bytes()
    im = Image.open(tmp_path / "o-1.png").convert("L")
    dark = sum(im.histogram()[:128]) / (im.width * im.height)
    assert 0.03 < dark < 0.5
