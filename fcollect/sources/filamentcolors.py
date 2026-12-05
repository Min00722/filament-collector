"""filamentcolors.xyz 공개 API (데이터 CC BY 4.0). TD 가 있는 스와치만 받는다.

API: /api/swatch/?td=0.1-100&page_size=100&page=N  → {count, next, results[]}
결과 필드: manufacturer.name, color_name, filament_type.name, hex_color(# 없음), td, td_range,
mfr_purchase_link, amazon_purchase_link. HEX 는 색차계 측정값, TD 는 커뮤니티 측정값.
서버 제한: 분당 100회 / 시간당 3600회 → 기본 간격 1.5초면 충분하다.
"""
from __future__ import annotations

import urllib.parse


def records(cfg, fetcher, max_pages: int = 100):
    base = cfg["catalog"].get("filamentcolors_api", "https://filamentcolors.xyz/api/swatch/")
    url = base + "?" + urllib.parse.urlencode({"td": "0.1-100", "page_size": 100, "format": "json"})
    pages = 0
    while url and pages < max_pages:
        data = fetcher.get_json(url)
        pages += 1
        for r in data.get("results", []):
            yield parse(r)
        url = data.get("next")


def parse(r: dict) -> dict:
    links = []
    for key in ("mfr_purchase_link", "amazon_purchase_link"):
        if r.get(key):
            links.append({"store": "제조사" if key.startswith("mfr") else "Amazon",
                          "url": r[key], "ships_to_kr": False})
    ftype = (r.get("filament_type") or {}).get("name") or ""
    td = r.get("td")
    props = {}
    if r.get("td_range") and r["td_range"][0] != r["td_range"][-1]:
        props["td_range"] = r["td_range"]
    if r.get("id"):
        props["filamentcolors_url"] = f"https://filamentcolors.xyz/swatch/{r['id']}/"
    return {
        "brand": (r.get("manufacturer") or {}).get("name") or "",
        "material": ftype.split()[0].upper() if ftype else "",
        "product": ftype,
        "color_name": r.get("color_name") or "",
        "hex": r.get("hex_color"),
        "td": td if (td or 0) > 0 else None,
        "props": props,
        "links": links,
        "ships_to_kr": False,
        "source": "filamentcolors",
    }
