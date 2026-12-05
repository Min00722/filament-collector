"""쇼핑몰 상품명이 catalog 의 필라멘트와 같은 상품인지 점수(0~1)를 매긴다."""
from __future__ import annotations

import html
import re

BRAND_KO = {
    "bambulab": ["뱀부랩", "밤부랩", "bambu"], "esun": ["이썬", "esun"], "polymaker": ["폴리메이커"],
    "sunlu": ["썬루"], "elegoo": ["엘레구"], "creality": ["크리얼리티"], "anycubic": ["애니큐빅"],
    "jayo": ["자요"], "kingroon": ["킹룬"], "eryone": ["에리원"], "prusament": ["프루사", "prusa"],
    "overture": ["오버츄어"], "snapmaker": ["스냅메이커"], "qidi": ["치디", "qidi"],
    "geeetech": ["지테크"], "fiberlogy": ["파이버로지"],
}
COLOR_KO = {
    "black": ["블랙", "검정", "흑색"], "white": ["화이트", "흰색", "백색"], "red": ["레드", "빨강", "적색"],
    "green": ["그린", "초록", "녹색"], "blue": ["블루", "파랑", "청색"], "cyan": ["시안", "사이안"],
    "magenta": ["마젠타"], "yellow": ["옐로우", "옐로", "노랑", "황색"], "gray": ["그레이", "회색"],
    "grey": ["그레이", "회색"], "orange": ["오렌지", "주황"], "purple": ["퍼플", "보라"],
    "pink": ["핑크", "분홍"], "jade": ["제이드"], "matte": ["매트", "무광"], "silk": ["실크"],
    "transparent": ["투명", "클리어"], "clear": ["투명", "클리어"], "translucent": ["반투명"],
    "jet": ["제트"], "pure": ["퓨어"], "lemon": ["레몬"], "sky": ["스카이"], "navy": ["네이비"],
    "dark": ["다크"], "light": ["라이트"], "mint": ["민트"], "ivory": ["아이보리"],
}
BUNDLE_WORDS = ("세트", "묶음", "번들", "랜덤", "bundle", "샘플", "sample", "콤보")
WEIGHT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(kg|g)\b", re.I)


def clean_title(t: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", t or ""))


def _norm(s: str) -> str:
    return re.sub(r"[^0-9a-z가-힣]+", " ", (s or "").lower()).strip()


def parse_weight_g(title: str) -> int | None:
    vals = []
    for num, unit in WEIGHT_RE.findall(title or ""):
        g = float(num) * (1000 if unit.lower() == "kg" else 1)
        if 100 <= g <= 10000:
            vals.append(int(g))
    return vals[0] if len(vals) == 1 else (max(vals) if vals else None)


def _words_present(words: list[str], text: str) -> float:
    if not words:
        return 1.0
    hit = 0
    for w in words:
        alts = [w] + COLOR_KO.get(w, [])
        if any(a in text for a in alts):
            hit += 1
    return hit / len(words)


def score(title: str, brand: str, material: str, color_name: str, product: str = "") -> float:
    t = _norm(clean_title(title))
    tc = t.replace(" ", "")
    b = _norm(brand).replace(" ", "")
    brand_alts = [b] + BRAND_KO.get(b, [])
    if not any(a and a in tc for a in brand_alts):
        return 0.0
    mat = _norm(material).replace(" ", "")
    if mat and mat not in tc:
        return 0.1
    color_words = [w for w in _norm(color_name).split() if len(w) > 1]
    s = 0.4 + 0.45 * _words_present(color_words, t)
    prod_words = [w for w in _norm(product).split() if len(w) > 2 and w not in mat.lower()]
    if prod_words:
        s += 0.15 * _words_present(prod_words, t)
    else:
        s += 0.15
    if any(w in t for w in BUNDLE_WORDS):
        s -= 0.25
    return round(max(0.0, min(1.0, s)), 2)


def build_query(brand: str, material: str, color_name: str) -> str:
    return f"{brand} {material} {color_name} 필라멘트".strip()
