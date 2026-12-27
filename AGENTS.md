# 開発の手引き

Shinbunは、原稿を新聞のPDFに組むPythonのツール。CLIとMCPは同じ処理を呼ぶ薄い入口。

## 確かめ方

```bash
uv run pytest -n auto
```

紙面の見た目は試験だけでは分からない。割り付けや描画を変えたら `uv run shinbun build examples/full.md -o out/full.pdf --png` で画像を出し、目で見る。`examples/men.md` で残りの面と番組表を確かめる。

## 構成(`src/shinbun/`)

| ファイル | 役割 |
|---|---|
| `model.py` | 原稿と設定の型、Markdownの読み込み、広告の棚の読み込み |
| `text.py` | 縦中横、禁則、行の詰め |
| `sections.py` | 面の型 |
| `guide.md` / `guide.py` | 紙面づくりの手引き、分量の目安、足りない紙面への助言。割り付けを変えたら目安を測り直す |
| `layout.py` | 1面分の割り付けの探索と採点 |
| `compose.py` | 記事の面への振り分け、描画、結果の報告 |
| `furniture.py` | 題字、欄外、天気、表、番組表、広告 |
| `ink.py` | 書体の読み込みとCairoでの描画 |
| `export.py` | 画像、貼り合わせ用の分割PDF、冊子の書き出し |
| `pdfdraw.py` | Cairoの代わりの小さなPDF書き出し。ブラウザーで使う(`SHINBUN_PURE=1` で試せる)。Cairoの命令を新しく使うときは、ここにも足す |
| `fonts.py` | 書体の取得 |
| `cli.py` / `mcp_server.py` | 入口 |

流れは、原稿 → `compose.plan`(割り付け) → `compose.Painter`(描画) → PDFと報告。

## Webデモ(`web/`)

ツールを紹介するためのデモ。本体をブラウザーの中(Pyodide)で動かす静的なサイトで、詳しい説明はGitHubの文書へつなぐ。`build.py` が配布物を `out/site` に作る。

```bash
uv run --with fonttools python web/build.py
```

```bash
python3 -m http.server 8123 --directory out/site
```

画面は `index.html` と `app.js`、組版は `worker.js` から `bridge.py` を通して呼ぶ。書くたびに `compose.Memo` で割り付けを使い回して素早く組み(draft)、手が止まったら案を比べて仕上げる。仕上がりは、Memoを使わないときと同じ紙面にする。原稿と写真を外へ送らない。

## 約束ごと

- 名前の表記は「Shinbun」。コマンド、パッケージ、URLは小文字の `shinbun`。
- 紙面は「段×行×字」のマス目で考える。寸法の単位はmmで、値は `Config` に置く。
- 本文を無断で削らない。何かを省いたら、報告の `warnings` に出す。
- 同じ原稿と設定からは、同じ紙面を作る。
- 見本に実在の新聞、会社、人物、記事を使わない。
- 書体は `ink.find_font` で探す。パスを直接書かない。
- Linux、macOS、Windowsで動かす。ファイルの読み書きにはUTF-8を明示し、外部コマンドに頼らない。
- 字は `Ink.glyphs` で描く。書体を埋め込めない環境では輪郭になる(`SHINBUN_OUTLINE=1` で試せる)。
- 自動実行と印刷は、このツールでは扱わない。
- 新しい入口を足すときも、`compose.build` と `model.make_edition` を使う。
