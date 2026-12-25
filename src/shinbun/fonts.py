"""足りない書体を、配布元(Noto CJKの公式リポジトリ)から取得する。"""
from __future__ import annotations
import hashlib
import http.client
import time
import urllib.request
from .ink import FONT_HOME, find_font

BASE = "https://raw.githubusercontent.com/notofonts/noto-cjk"
FILES = {   # 名前: (版と場所, gitのblobハッシュ)
    "NotoSerifCJK-Medium.ttc": ("Serif2.003/Serif/OTC", "6c6afc7d86e2585116b2c5d25463e910b68b5d33"),
    "NotoSerifCJK-Bold.ttc": ("Serif2.003/Serif/OTC", "1a313a7e4f8dbb97c5bbb8b0f949dc48d55ec233"),
    "NotoSerifCJK-Black.ttc": ("Serif2.003/Serif/OTC", "69167225cc2f343fed828b406cbcf8c01847b122"),
    "NotoSansCJK-Medium.ttc": ("Sans2.004/Sans/OTC", "323cebdccd0e55cd2c0a5541e45399327e844ac8"),
    "NotoSansCJK-Bold.ttc": ("Sans2.004/Sans/OTC", "ce48b99a84eb3300774353f1f15ce686e53b6734"),
    "NotoSansCJK-Black.ttc": ("Sans2.004/Sans/OTC", "0e0a0ccaf7ebe4d51555b2de278011a0dcdd621c"),
}


def _get(url: str, tries: int = 4) -> bytes:
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return r.read()
        except (OSError, http.client.IncompleteRead):      # 通信の途切れは少し待ってやり直す
            if i == tries - 1:
                raise
            time.sleep(2 ** i)


def fetch(say=print) -> list[str]:
    """無い書体だけを取得し、取得したファイル名を返す。"""
    got = []
    for name, (where, sha) in FILES.items():
        if find_font(name):
            continue
        say(f"取得中: {name}")
        data = _get(f"{BASE}/{where}/{name}")
        if hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() != sha:
            raise ValueError(f"{name} の中身が想定と違うため、保存しませんでした")
        FONT_HOME.mkdir(parents=True, exist_ok=True)
        tmp = FONT_HOME / (name + ".part")
        tmp.write_bytes(data)
        tmp.replace(FONT_HOME / name)
        got.append(name)
    find_font.cache_clear()
    return got
