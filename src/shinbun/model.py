"""原稿と設定の形。ここがエージェントと人の共通の入口になる。"""
from __future__ import annotations
import datetime as dt
import json
import re
import tomllib
from pathlib import Path
from typing import Literal
from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, ValidationError, field_validator, model_validator


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Photo(_M):
    path: str
    caption: str = ""


class Article(_M):
    id: str = ""
    headline: str = Field(description="主見出し。8〜12字が目安(全角空白で2行に分けるなら16字まで)")
    subheads: list[str] = Field(default=[], description="脇見出し。各8〜16字、2本まで")
    body: str = Field(description="本文。改行で段落。常体で、重要なことから書く")
    priority: int = Field(default=3, ge=1, le=4, description="1=トップ 2=準トップ 3=普通 4=短信")
    kind: Literal["news", "box", "column", "editorial"] = Field(
        default="news", description="box=囲み記事 column=一面コラム editorial=社説")
    section: str | None = Field(default=None, description="載せる面の名前(総合・経済・スポーツ・社会など)。省くと1面から順に入る")
    photo: Photo | None = None
    sources: list[str] = []


class Weather(_M):
    area: str
    sky: str = Field(description="例: 晴れ / 晴れのち曇り / 雨 / 雪")
    high: int | None = None
    low: int | None = None
    rain: int | None = Field(default=None, description="降水確率%")


class Ad(_M):
    image: str | None = Field(default=None, description="画像があれば枠いっぱいに載せる")
    title: str = ""
    lead: str = ""
    body: str = ""
    company: str = ""
    use: Literal["fill", "must"] = Field(default="fill", description="fill=枠が空いたら載せる must=必ず載せる")
    style: Literal["normal", "book", "full"] = Field(
        default="normal", description="book=1面下の書籍広告(8枠) full=全面広告")
    sections: list[str] = Field(default=[], description="載せてよい面。空ならどこでも")

    @property
    def label(self):
        return self.title or Path(self.image or "").stem

    def aspect(self, base: Path) -> float:
        """画像の横÷縦。向きの情報も反映する。"""
        with Image.open(base / self.image) as im:
            w, h = ImageOps.exif_transpose(im).size
        return w / h


class Table(_M):
    """市況や試合結果などの表。"""
    title: str
    section: str = "総合"
    columns: list[str] = []
    rows: list[list[str]]
    note: str = ""


class Comic(_M):
    path: str = Field(description="縦長1枚の四コマ漫画の画像")
    title: str = ""
    author: str = ""
    section: str = "社会"


class Program(_M):
    time: str = Field(description="開始時刻。例 19:00(深夜は25:30のように書く)")
    title: str
    detail: str = ""


class Channel(_M):
    name: str
    programs: list[Program] = Field(min_length=1)


class PageSpec(_M):
    name: str = Field(description="面の名前(欄外に出る)")
    preset: str | None = Field(default=None, description="使う型。省くと名前と同じ型")


class Edition(_M):
    paper: str = Field(default="日日新聞", description="題字(新聞の名前)")
    date: dt.date = Field(default_factory=dt.date.today)
    number: int | None = Field(default=None, description="号数")
    edition: str = Field(default="朝刊")
    publisher: str = ""
    articles: list[Article]
    weather: list[Weather] = []
    ads: list[Ad] = []
    tables: list[Table] = []
    comic: Comic | None = None
    tv: list[Channel] = Field(default=[], description="番組表。最終面になる")
    _base: Path = PrivateAttr(default=Path())
    pages: list[PageSpec] = Field(default=[], description="1面より後の面の順番と型。省くと自動")


class Config(_M):
    """寸法はすべてmm。段数・字数・大きさはここだけで変えられる。"""
    page_w: float = 297
    page_h: float = 420
    rows: int = Field(default=9, description="段数")
    chars: int = Field(default=12, description="1行の字数")
    lines: int = Field(default=51, description="1段の行数")
    char_h: float = 3.3
    char_w: float = 3.75
    row_pitch: float = 42.6
    line_pitch: float = 5.35
    top: float = 20
    digits: Literal["western", "kanji"] = "western"
    color: bool | list[int] = Field(default=False, description="写真・漫画・画像広告をカラーにする。[1, 8] のようにページも選べる")
    ads_dir: str = Field(default="ads", description="広告の棚。原稿と同じ場所から見たフォルダー")
    sample_ads: bool = Field(default=True, description="広告が足りない枠を架空の見本広告で埋める")
    font_dir: str = Field(default="", description="書体のフォルダー。空なら標準の場所から探す")
    body_font: str = "NotoSerifCJK-Medium.ttc"
    max_pages: int = 24
    sections: dict[str, dict] = Field(default={}, description="面の型の上書き・追加")

    @field_validator("color", mode="before")
    @classmethod
    def _color(cls, v):
        """コマンドからは all や 1,8 の形でも受け取る。"""
        if not isinstance(v, str):
            return v
        if v.strip().lower() in ("all", "true", "false", "none"):
            return v.strip().lower() in ("all", "true")
        try:
            return [int(x) for x in v.replace("、", ",").split(",")]
        except ValueError:
            raise ValueError("colorは all か、1,8 のようなページ番号で指定してください") from None

    def in_color(self, page: int) -> bool:
        return self.color if isinstance(self.color, bool) else page in self.color

    @model_validator(mode="after")
    def _fit(self):
        """字数を増やしたら、段に収まるよう字を平たくする。"""
        self.char_h = min(self.char_h, (self.row_pitch - 2.6) / self.chars)
        if self.rows < 7 or self.lines < 40 or self.chars < 8:
            raise ValueError("rowsは7以上、linesは40以上、charsは8以上にしてください")
        return self


PRESETS = {
    "a3": {},
    "blanket": dict(page_w=406, page_h=546, rows=12, lines=71, top=22),
}


def load_config(preset: str = "a3", file: str | None = None, sets: list[str] | None = None) -> Config:
    d = dict(PRESETS[preset])
    if file:
        d |= tomllib.loads(Path(file).read_text("utf-8-sig"))
    for s in sets or []:
        k, _, v = s.partition("=")
        d[k.strip()] = v.strip()
    return Config(**d)


def load_ads(folder: Path) -> list[Ad]:
    """広告の棚を読む。画像は置くだけでよく、文字広告と条件はTOMLに書く。"""
    out, named = [], set()
    if not folder.is_dir():
        return out
    for p in sorted(folder.glob("*.toml")):
        d = tomllib.loads(p.read_text("utf-8-sig"))
        for x in d.get("ads", [d] if "ads" not in d else []):
            try:
                ad = Ad(**x)
            except ValidationError as e:
                raise ValueError(f"広告 {p.name} の書き方が正しくありません: {e.errors()[0]['loc']} {e.errors()[0]['msg']}") from e
            if ad.image:
                f = (folder / ad.image).resolve()
                if not f.exists():
                    raise FileNotFoundError(f"広告 {p.name} の画像がありません: {f}")
                named.add(f)
                ad.image = str(f)
            out.append(ad)
    for p in sorted(folder.iterdir()):
        if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") and p.resolve() not in named:
            out.append(Ad(image=str(p.resolve())))
    return out


# --- Markdown入力 ---------------------------------------------------------
_KIND = {"トップ": ("news", 1), "準トップ": ("news", 2), "記事": ("news", 3), "短信": ("news", 4),
         "囲み": ("box", 3), "コラム": ("column", 3), "社説": ("editorial", 3)}


def _tag(tag: str) -> tuple[str | None, str | None]:
    """`スポーツ/トップ` `スポーツ` `トップ` を (面, 種類) に分ける。"""
    sec, _, kind = tag.rpartition("/")
    if kind in _KIND or kind in ("表", "テレビ"):
        return sec or None, kind
    if sec:
        raise ValueError(f"[{tag}] の「{kind}」は使えません。使えるもの: {'、'.join(_KIND)}、表")
    return kind, None


def parse_markdown(s: str) -> dict:
    """`# 見出し` `## 脇見出し` `[トップ]` `![説明](写真)` と本文だけの簡単な書式。"""
    ed: dict = {"articles": []}
    head = re.match(r"\A---\n(.*?)\n---\n", s, re.S)
    if head:
        for ln in head[1].splitlines():
            k, _, v = ln.partition(":")
            k = {"題字": "paper", "日付": "date", "号数": "number", "版": "edition", "発行": "publisher"}.get(k.strip(), k.strip())
            if k == "天気":
                a = v.split()
                ed.setdefault("weather", []).append(
                    dict(zip(("area", "sky", "high", "low", "rain"), a)))
            elif k == "面":
                ed["pages"] = [dict(zip(("name", "preset"), x.split("="))) for x in v.split()]
            elif k == "漫画":
                a = v.split()
                ed["comic"] = dict(zip(("path", "title", "author"), a))
            elif k:
                ed[k] = v.strip()
        s = s[head.end():]
    for part in re.split(r"(?m)^(?=# )", s):
        if not part.startswith("# "):
            continue
        a: dict = {"subheads": [], "body": ""}
        body = []
        for ln in part.splitlines():
            t = ln.strip()
            if t.startswith("# "):
                m = re.match(r"# (?:\[(.+?)\]\s*)?(.+)", t)
                a["headline"] = m[2].strip()
                sec, kind = _tag(m[1]) if m[1] else (None, None)
                if kind in _KIND:
                    a["kind"], a["priority"] = _KIND[kind]
                    if kind == "社説":
                        sec = sec or "オピニオン"
                a["section"] = sec
            elif t.startswith("## "):
                a["subheads"].append(t[3:].strip())
            elif m := re.match(r"!\[(.*?)\]\((.+?)\)", t):
                a["photo"] = {"caption": m[1], "path": m[2]}
            elif t.startswith("出典:"):
                a.setdefault("sources", []).append(t[3:].strip())
            elif t:
                body.append(t)
        if kind == "表":
            rows = [[c.strip() for c in t.strip("|").split("|")] for t in body if t.startswith("|")]
            rows = [r for r in rows if not all(set(c) <= set("-: ") for c in r)]
            ed.setdefault("tables", []).append({
                "title": a["headline"], "section": sec or "総合", "columns": rows[0] if rows else [], "rows": rows[1:],
                "note": " ".join(t for t in body if not t.startswith("|"))})
            continue
        if kind == "テレビ":
            ps = [re.match(r"(\d+:\d\d)\s+([^|]+)(?:\|(.*))?", t) for t in body]
            if not all(ps):
                raise ValueError(f"番組表「{a['headline']}」は「19:00 番組名 | 説明」の形で書いてください")
            ed.setdefault("tv", []).append({"name": a["headline"], "programs": [
                {"time": p[1], "title": p[2].strip(), "detail": (p[3] or "").strip()} for p in ps]})
            continue
        a["body"] = "\n".join(body)
        ed["articles"].append(a)
    return ed


def load_edition(path: str) -> tuple[Edition, Path]:
    p = Path(path)
    s = p.read_text("utf-8-sig")
    d = parse_markdown(s) if p.suffix in (".md", ".txt") else json.loads(s)
    return make_edition(d), p.resolve().parent


def make_edition(d: dict) -> Edition:
    ed = Edition.model_validate(d)
    if not ed.articles:
        raise ValueError("記事がありません")
    for i, a in enumerate(ed.articles, 1):
        a.id = a.id or f"a{i}"
    ids = [a.id for a in ed.articles]
    if len(set(ids)) != len(ids):
        raise ValueError("記事のidが重複しています")
    if not any(a.section in (None, "1面") and a.kind in ("news", "box") for a in ed.articles):
        news = [a for a in ed.articles if a.kind in ("news", "box")]
        if news:                                 # 1面の記事がなければ、最も重要なものを1面へ
            min(news, key=lambda a: a.priority).section = None
    news = [a for a in ed.articles if a.kind == "news" and a.section in (None, "1面")]
    if news and min(a.priority for a in news) > 1:
        min(news, key=lambda a: a.priority).priority = 1
    return ed
