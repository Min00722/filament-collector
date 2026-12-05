"""네이버 쇼핑 검색 API (공식). 가격·쇼핑몰·링크를 준다. 재고 여부는 주지 않으므로
검색에 나오는 상품은 stock="listed"(판매중 추정)로 기록한다.

참고: 네이버는 검색 API 를 NAVER API HUB(ncloud)로 옮기는 중이며, 기존 개발자센터 키는
2027-06-30 까지 쓸 수 있다고 안내됐다(2026-12 기준 확인, 바뀔 수 있음). 쇼핑 검색은
아직 API HUB 목록에 없어 기존 엔드포인트를 기본값으로 둔다. endpoint 는 config 에서 바꿀 수 있다.
"""
from __future__ import annotations

import urllib.parse

from fcollect import db, matching

MIN_SCORE = 0.6


class QuotaExceeded(Exception):
    pass


def search(cfg, fetcher, con, query: str) -> list[dict]:
    nav = cfg["naver"]
    if db.usage(con, "naver") >= int(nav.get("daily_limit", 20000)):
        raise QuotaExceeded("오늘 네이버 API 호출 한도에 닿았습니다.")
    params = {"query": query, "display": int(nav.get("display", 40)), "start": 1, "sort": "sim"}
    url = nav.get("endpoint", "https://openapi.naver.com/v1/search/shop.json") + "?" + urllib.parse.urlencode(params)
    headers = {"X-Naver-Client-Id": nav["client_id"], "X-Naver-Client-Secret": nav["client_secret"]}
    data = fetcher.get_json(url, headers=headers, check_robots=False)  # 공식 API: robots 대상 아님
    db.add_usage(con, "naver")
    con.commit()
    return data.get("items", [])


def offers_for(item: dict, results: list[dict]) -> list[dict]:
    out = []
    for r in results:
        cats = " ".join(r.get(f"category{i}", "") for i in range(1, 5))
        if cats and "3D" not in cats.upper() and "필라멘트" not in cats and "프린터" not in cats:
            continue
        title = matching.clean_title(r.get("title", ""))
        sc = matching.score(title, item["brand"], item["material"], item["color_name"], item["product"])
        if sc < MIN_SCORE:
            continue
        try:
            price = int(r.get("lprice") or 0) or None
        except ValueError:
            price = None
        w = matching.parse_weight_g(title)
        out.append({
            "mall": r.get("mallName") or "네이버",
            "title": title,
            "price_krw": price,
            "weight_g": w,
            "price_per_kg": round(price * 1000 / w) if price and w else None,
            "url": r.get("link"),
            "stock": "listed",
            "stock_basis": "네이버쇼핑 검색 노출(재고 직접 확인 아님)",
            "match_score": sc,
        })
    out.sort(key=lambda o: (-o["match_score"], o["price_krw"] or 10**9))
    return out[:10]
