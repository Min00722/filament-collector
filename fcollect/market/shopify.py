"""Shopify 기반 공식몰(예: Bambu Lab 한국몰)의 공개 products.json 을 읽어 가격·재고를 얻는다.

products.json 은 Shopify 상점이 공개하는 상품 목록이며 variants[].available 이 재고 여부다.
robots.txt 를 먼저 확인하고, 막혀 있으면 읽지 않는다.
"""
from __future__ import annotations

from fcollect import matching


class StoreCatalog:
    def __init__(self, store: dict, fetcher, fx: dict | None = None, max_pages: int = 20):
        self.store = store
        self.currency = (store.get("currency") or "KRW").upper()
        self.rate = float((fx or {}).get(self.currency, 1 if self.currency == "KRW" else 0)) or None
        self.domestic = bool(store.get("domestic", True))
        self.fetcher = fetcher
        self.max_pages = max_pages
        self._products: list[dict] | None = None
        self.error: str | None = None

    def products(self) -> list[dict]:
        if self._products is None:
            prods = []
            try:
                for page in range(1, self.max_pages + 1):
                    url = f"{self.store['base_url'].rstrip('/')}/products.json?limit=250&page={page}"
                    data = self.fetcher.get_json(url)
                    batch = data.get("products", [])
                    prods += batch
                    if len(batch) < 250:
                        break
            except Exception as e:
                self.error = str(e)
            self._products = prods
        return self._products

    def offers_for(self, item: dict) -> list[dict]:
        sb = self.store.get("brand")
        if sb and matching._norm(sb).replace(" ", "") != matching._norm(item["brand"]).replace(" ", ""):
            return []
        out = []
        for p in self.products():
            ptitle = p.get("title", "")
            for v in p.get("variants", []):
                vtitle = v.get("title", "")
                full = f"{sb or ''} {ptitle} {vtitle}"
                sc = matching.score(full, item["brand"], item["material"], item["color_name"], item["product"])
                if sc < 0.7:
                    continue
                try:
                    raw_price = float(v.get("price") or 0) or None
                except ValueError:
                    raw_price = None
                price = round(raw_price * self.rate) if raw_price and self.rate else None
                grams = matching.parse_weight_g(full) or v.get("grams")
                avail = v.get("available")
                out.append({
                    "mall": self.store["name"],
                    "title": f"{ptitle} / {vtitle}",
                    "price_krw": price,
                    "weight_g": grams or None,
                    "price_per_kg": round(price * 1000 / grams) if price and grams else None,
                    "url": f"{self.store['base_url'].rstrip('/')}/products/{p.get('handle')}?variant={v.get('id')}",
                    "stock": ("in_stock" if avail is True else "out_of_stock" if avail is False else "unknown")
                    if self.domestic else ("overseas_in_stock" if avail is True else "overseas_out_of_stock"),
                    "stock_basis": ("공식몰 재고 표시(products.json available)" if self.domestic
                                    else "해외 공식몰 재고 표시, 직구") + ("" if self.currency == "KRW"
                                    else f", {raw_price} {self.currency} 를 환율 {self.rate} 로 환산"),
                    "match_score": sc,
                })
        out.sort(key=lambda o: (-o["match_score"], o["price_krw"] or 10**9))
        return out[:5]
