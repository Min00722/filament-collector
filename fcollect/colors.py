"""HEX 색을 C/M/Y/K/W/R/G/B 8개 분류 중 하나로 나눈다.

규칙(추정 기준이므로 config 에서 조정 가능하게 하지는 않았다. 바꾸려면 HUE_BINS 를 고친다):
- K: 밝기(V) < 0.22
- W: 채도(S) < 0.12 이고 V > 0.80
- 회색(채도 낮고 중간 밝기)은 분류하지 않는다(None).
- 유채색: S >= 0.35, V >= 0.30 일 때 색상(H) 구간으로 나눈다.
- 색 이름(cyan, magenta ...)이 있으면 색상 구간 근처(여유 15도)까지 그 이름을 따른다.
"""
from __future__ import annotations

import colorsys
import re

CLASSES = ("C", "M", "Y", "K", "W", "R", "G", "B")
CLASS_NAMES_KO = {"C": "시안", "M": "마젠타", "Y": "노랑", "K": "검정",
                  "W": "흰색", "R": "빨강", "G": "초록", "B": "파랑"}

# (분류, 시작 각도, 끝 각도) — 끝 각도 미포함. 구간 밖 색(주황, 보라 등)은 None.
HUE_BINS = (
    ("R", 345, 360), ("R", 0, 15),
    ("Y", 45, 70),
    ("G", 85, 165),
    ("C", 170, 205),
    ("B", 205, 250),
    ("M", 285, 335),
)
HUE_CENTER = {"R": 0, "Y": 57, "G": 125, "C": 188, "B": 228, "M": 310}

NAME_HINTS = {
    "C": ("cyan", "시안", "사이안", "turquoise", "teal"),
    "M": ("magenta", "마젠타", "fuchsia", "푸시아"),
    "Y": ("yellow", "옐로", "노랑", "lemon"),
    "K": ("black", "블랙", "검정", "jet"),
    "W": ("white", "화이트", "흰", "ivory"),
    "R": ("red", "레드", "빨강", "crimson", "scarlet"),
    "G": ("green", "그린", "초록", "lime"),
    "B": ("blue", "블루", "파랑", "navy", "cobalt"),
}

HEX_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")


def norm_hex(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        value = value[0] if value else None
        if value is None:
            return None
    m = HEX_RE.match(str(value).strip())
    return ("#" + m.group(1).upper()) if m else None


def hex_to_hsv(hex_value: str) -> tuple[float, float, float]:
    h = norm_hex(hex_value)
    if not h:
        raise ValueError(f"HEX 형식이 아닙니다: {hex_value!r}")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
    hh, s, v = colorsys.rgb_to_hsv(r, g, b)
    return hh * 360, s, v


def _hue_dist(a: float, b: float) -> float:
    d = abs(a - b) % 360
    return min(d, 360 - d)


def name_hint(color_name: str | None) -> str | None:
    if not color_name:
        return None
    low = color_name.lower()
    hits = [c for c, words in NAME_HINTS.items() if any(w in low for w in words)]
    return hits[0] if len(hits) == 1 else None


def classify(hex_value: str | None, color_name: str | None = None) -> tuple[str | None, float]:
    """(분류, 신뢰도 0~1) 를 돌려준다. 분류할 수 없으면 (None, 0)."""
    h = norm_hex(hex_value)
    hint = name_hint(color_name)
    if not h:
        return (hint, 0.3) if hint else (None, 0.0)
    hue, s, v = hex_to_hsv(h)
    if v < 0.22:
        return "K", 0.95 if hint in (None, "K") else 0.6
    if s < 0.12 and v > 0.80:
        return "W", 0.95 if hint in (None, "W") else 0.6
    if s < 0.35 or v < 0.30:
        if hint in ("K", "W"):
            return hint, 0.5
        return None, 0.0
    if hint in HUE_CENTER and _hue_dist(hue, HUE_CENTER[hint]) <= 45:
        return hint, 0.9
    for cls, lo, hi in HUE_BINS:
        if lo <= hue < hi:
            conf = max(0.5, 1 - _hue_dist(hue, HUE_CENTER[cls]) / 60)
            return cls, round(conf, 2)
    return None, 0.0
