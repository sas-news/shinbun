# shinbun

記事を渡すと、日本の新聞の紙面に組んでPDFにするツールです。

![1面、スポーツ面、社会面の作例](docs/images/pages.png)

記事の配置、見出しの大きさ、罫線、写真の寸法、余白を埋める広告まで自動で決まります。人やAIエージェントが用意するのは、見出しと本文だけです。

*Turn plain articles into a Japanese newspaper PDF, with automatic vertical layout. CLI and MCP server included.*

## できること

- **縦組みの紙面を自動で割り付け**: 記事を右上から段をまたいで流し、段の罫線が紙面を横切る「腹切り」などの悪い割り付けを避けます。
- **新聞らしい文字**: 平たい本文、縦長や横長に変形した見出し、縦中横、禁則処理、行の詰めに対応しています。
- **面ごとの型**: 1面、経済、オピニオン、スポーツ、社会、テレビなど13種類あり、自分の型も足せます。
- **使い道に合わせた出力**: A3と実物大のPDF、A4に分けて貼り合わせるPDF、PNGとJPEGの画像を作れます。写真は白黒とカラーを選べます。
- **紙面の小物**: 題字、天気、コラム、社説、四コマ漫画、市況や記録の表、番組表、広告を組めます。
- **エージェントから操作**: MCPサーバーと、JSONで結果を返すコマンドがあります。

![題字、横見出し、本文の拡大](docs/images/closeup.png)

## 導入

Linux、macOS、Windowsで動きます。先に [uv](https://docs.astral.sh/uv/) を入れてください。Windowsは、ほかに必要なものはありません。

Debian / Ubuntu:

```bash
sudo apt install build-essential pkg-config libcairo2-dev libfreetype6
```

Arch Linux:

```bash
sudo pacman -S --needed base-devel cairo freetype2
```

macOS:

```bash
brew install cairo freetype pkgconf
```

続いて、このリポジトリを取得します。

```bash
git clone https://github.com/sas-news/shinbun.git
```

```bash
cd shinbun
```

書体(Noto CJK)がなければ取得します。配布元から約140MBを `~/.shinbun/fonts` に保存します。すでに入っている書体はそのまま使います。

```bash
uv run shinbun fonts
```

## 使ってみる

付属の見本を組みます。

```bash
uv run shinbun build examples/full.md -o out/full.pdf --png
```

自分の新聞は、ひな形から始められます。

```bash
uv run shinbun new kyou.md
```

原稿はMarkdownで書きます。

```markdown
---
題字: 青浜日報
日付: 2026-12-26
天気: 青浜 晴れのち曇り 11 3 10
---
# [トップ] 新図書館　来春開館へ
## 学習室やカフェー併設
![完成した新図書館](library.png)
青浜市は25日、新しい市立図書館を来年4月1日に開くと発表した。

# [スポーツ/トップ] 青浜高　八年ぶり頂点
本文。

# [短信] 市長、4日に年頭会見
本文。
```

```bash
uv run shinbun build kyou.md -o out/kyou.pdf --png
```

写真は原稿と同じフォルダーに置きます。上の例は、`library.png` を用意するか写真の行を消すと試せます。書式の詳細は [原稿の書き方](docs/manuscript.md) にあります。

### 新聞らしく仕上げるこつ

短い記事ばかりだと、見出しと広告だけが目立ちます。A3の1面なら、550字以上のトップを含む5〜6本、合わせて1500〜1800字が目安です。分量、記事と見出しの書き方、点検項目は [紙面づくりの手引き](src/shinbun/guide.md) にまとめています。

組んだあとに「手直し」と出たら、足りない字数と、どの記事に何を足すとよいかが分かります。

| したいこと | コマンド |
|---|---|
| 手引きを読む | `uv run shinbun guide` |
| 必要な記事の本数と字数を知る | `uv run shinbun spec` |
| PDFを作らず収まりを見る | `uv run shinbun check kyou.md` |
| 別の割り付け案にする | `uv run shinbun build kyou.md --variant 1` |
| 実物大(406×546mm、12段)で作る | `uv run shinbun build kyou.md --paper blanket` |
| 1行の字数を変える | `uv run shinbun build kyou.md --set chars=13` |
| A4の紙に分けて印刷し、貼り合わせる | `uv run shinbun build kyou.md --split a4` |
| 画像にする | `uv run shinbun build kyou.md --jpg` |
| 写真をカラーにする | `uv run shinbun build kyou.md --color all` |
| 結果をJSONで受け取る | `build` か `check` に `--json` を付ける |

既定の判型はA3です。

## 印刷と画像

### A4の紙で貼り合わせる

![A3の紙面を、重なりを付けてA4横2枚に分けたところ](docs/images/split.png)

`--split a4` を付けると、いつものPDFのほかに `kyou-a4.pdf` ができます。A3の紙面は、文字の大きさを変えずにA4横2枚に分かれます。

1. 印刷の設定で「実際のサイズ」か「100%」を選び、片面で刷ります。「用紙に合わせる」にすると継ぎ目がずれます。
2. 1枚目を「この線で切る」の印で切ります。
3. 2枚目の印に合わせて上から重ね、のりで貼ります。紙は約1.5cm重なります。

実物大(`--paper blanket`)は、`--split a4` でA4縦4枚に、`--split a3` でA3横2枚に分かれます。

貼り合わせずにA4の1枚で読むなら、分割していないPDFを、印刷の設定の「用紙に合わせる」で縮小します。本文の字は約7割の大きさになります。

### 画像にする

`--png` か `--jpg` で、1ページを1枚の画像にします。細かさは `--jpg 200` のように、1インチあたりの点の数で変えられます。スマートフォンで読む、SNSに載せるといった用途には `--jpg`、画像を加工するなら `--png` が向いています。

### 白黒とカラー

写真、漫画、画像の広告は、カラーのファイルを渡しても白黒に変わります。カラーにする方法は2つあります。

- すべてのページ: `--color all`
- 選んだページだけ: `--color 1,8`(1ページと8ページ)

文字、罫線、文字だけの広告は、いつも黒で刷ります。

## 面の型

![オピニオン面、地域面、番組表の作例](docs/images/pages2.png)

見出しに `[スポーツ/トップ]` のように面の名前を付けると、その面の型で組まれます。

| 型 | 特徴 |
|---|---|
| 1面 | 題字、天気、コラム、書籍広告、黒地の横見出し |
| 総合・政治・国際 | 標準の型 |
| 経済 | 左下に市況の表 |
| オピニオン | 右上に社説、1行の長いゆったり組み |
| スポーツ | 特大の見出しと写真、記録表 |
| 地域 | 小さめの見出しで記事を多く |
| くらし・文化 | ゆったり組み、大きな写真 |
| 社会 | 左上に四コマ漫画 |
| テレビ・全面広告 | 1ページまるごと |

型は、公開資料で分かる一般的な配置をもとに独自に設計したものです。特定の新聞の複製ではありません。

## 広告の棚

原稿と同じ場所の `ads/` フォルダーに画像を置いておくと、記事を組んで余った場所に自動で入ります。枠がなければ載りません。文字だけの広告、必ず載せる広告、載せる面の指定もできます。書き方は [広告の棚](docs/manuscript.md#広告の棚) を見てください。

棚の広告が足りないと、架空の見本広告が入ります。`--set sample_ads=false` で止められます。

## AIエージェントから使う

MCP(標準入出力)に対応したエージェントなら、次の設定でつながります。

```json
{
  "mcpServers": {
    "shinbun": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/shinbun", "shinbun-mcp"]
    }
  }
}
```

| 道具 | 働き |
|---|---|
| `get_guide` | 記事の分量、書き方、手順の手引きを返す |
| `get_spec` | 原稿の書式と、必要な本数・字数を返す |
| `check_newspaper` | PDFを作らずに、記事の収まりと、分量が足りない所の直し方を返す |
| `render_newspaper` | PDFを作り、保存先と割り付け結果を返す。カラー、画像、A4分割も選べる |

PDFは `~/shinbun` に保存されます。環境変数 `SHINBUN_OUT` で変えられます。画像の相対パスと `ads/` も、このフォルダーを基準に探します。

コマンドを実行できるエージェントなら、`shinbun guide` で書き方を、`shinbun spec` で書式を調べ、`shinbun build 原稿.json --json` で組めます。

エージェントには、次のように頼むと分量のそろった紙面になりやすくなります。

> 先に手引き(`get_guide`)を読み、集めた材料で書ける面数を決めてください。`check_newspaper` の `ready` が `true` になるまで記事を直してから、PDFにしてください。事実が足りないときは、作らずに面を減らしてください。

## 知っておくこと

- 本文は無断で削りません。入りきらない記事は次の面へ回します。番組表の説明や脇見出しを省いたときは、結果に警告が出ます。
- 天気や日付などの事実は、渡された値をそのまま載せます。
- 記事が少ない面は広告が多くなります。足りない字数と直し方が結果に出ます。
- Windowsでは字を輪郭で描くため、PDFの文字を検索やコピーできません。見た目は同じです。
- LinuxとmacOSでも、PDFの文字を選んでコピーすると、順序が乱れることがあります。
- 記事、写真、広告は、利用の権利があるものを使ってください。

## 開発

```bash
uv run pytest -n auto
```

コードの構成と約束ごとは [AGENTS.md](AGENTS.md) にまとめています。

## ライセンス

[MIT](LICENSE)。見本の記事、人物、会社、広告はすべて架空です。書体は同梱していません。`shinbun fonts` で取得するNoto CJKは、SIL Open Font Licenseで配布されています。
