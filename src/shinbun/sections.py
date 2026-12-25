"""面の型(プリセット)。設定ファイルの [sections.面の名前] で上書き・追加できる。"""
from __future__ import annotations
from dataclasses import asdict, dataclass, replace


@dataclass(frozen=True)
class Section:
    about: str = ""
    kind: str = "news"          # news | tv | ad
    rows_delta: int = 0         # 段数の増減。減らすと1行が長い「ゆったり組み」になる
    head_scale: float = 1.0     # 見出しの大きさ
    font: str = "mix"           # 見出しの書体 mix | gothic | mincho
    banner: bool = False        # トップに黒地の横見出しを使う
    photo_bonus: int = 0        # 写真を何段ぶん大きくするか
    lead: int = 2               # その面のトップ記事の重要度
    min_ads: int = 2            # 広告の最小段数
    plate: str = ""             # 面の題字の地紋


SECTIONS: dict[str, Section] = {
    "1面": Section("題字・天気・コラム・書籍広告がつく新聞の顔", banner=True, lead=1),
    "総合": Section("標準の型。1面に入らなかった記事もここへ入る"),
    "政治": Section("明朝中心の落ち着いた見出し", font="mincho"),
    "経済": Section("市況などの表を左下に置く", font="mix"),
    "国際": Section("標準の型。明朝の見出し", font="mincho"),
    "オピニオン": Section("社説を右上に置き、1行を長くしたゆったり組み", rows_delta=-2, head_scale=.9, font="mincho",
                      min_ads=1, plate="asanoha"),
    "スポーツ": Section("特大のゴシック見出しと大きな写真、左下に記録表", head_scale=1.35, font="gothic", banner=True,
                     photo_bonus=1, lead=1),
    "地域": Section("面の題字がつき、小さめの記事を多く並べる", head_scale=.92, plate="seigaiha"),
    "くらし": Section("1行を長くしたゆったり組みと大きな写真", rows_delta=-1, font="mincho", photo_bonus=1, plate="dots"),
    "文化": Section("くらしと同じゆったり組み。見出しは控えめ", rows_delta=-2, head_scale=.95, font="mincho", photo_bonus=1,
                  plate="asanoha"),
    "社会": Section("左上に四コマ漫画。ゴシックの強い見出し", head_scale=1.12, font="gothic"),
    "テレビ": Section("番組表。最終面に置く", kind="tv"),
    "全面広告": Section("1面まるごとの広告", kind="ad"),
}


def table(over: dict[str, dict]) -> dict[str, Section]:
    out = dict(SECTIONS)
    for name, d in over.items():
        d = dict(d)
        base = out.get(d.pop("base", name), Section())
        bad = set(d) - set(asdict(base))
        if bad:
            raise ValueError(f"[sections.{name}] に使えない項目があります: {', '.join(sorted(bad))}")
        out[name] = replace(base, **d)
    return out
