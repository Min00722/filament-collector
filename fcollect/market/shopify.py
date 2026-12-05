"""Shopify 기반 공식몰의 공개 products.json 을 읽어 가격·재고를 얻는다.

products.json 은 Shopify 상점이 공개하는 상품 목록이며 variants[].available 이 재고 여부다.
robots.txt 를 먼저 확인하고, 막혀 있으면 읽지 않는다. 상점이 products.json 을 꺼 두었으면(404) 쓰지 않는다.

맞추는 순서:
1. 제품 맞추기: catalog 의 (소재 + 제품명) 낱말과 상점 상품명 낱말이 얼마나 겹치는지(자카드 유사도).
   브랜드 이름, 'filament', '1.75mm' 같은 흔한 낱말은 뺀다. 0.5 이상인 상품 중 가장 비슷한 것만 쓴다.
2. 색 맞추기: 상품 옵션 중 Color 값과 catalog 색 이름의 낱말 겹침이 0.6 이상이어야 한다.
   옵션 값에 'HEX Code #xxxxxx' 가 있으면 색차(ΔE)도 확인한다.
3. 묶음·세트·체험팩·여러 색 옵션 상품은 뺀다.
"""
from __future__ import annotations

import re

from fcollect import matching

STOP = {"filament", "filaments", "3d", "printer", "printing", "print", "mm", "175", "1", "75", "175mm",
        "spool", "refill", "new", "packaging", "old", "the", "for", "with", "and", "of", "tm", "kg", "g",
        "1kg", "250g", "500g", "750g", "2kg", "3kg", "5kg", "10kg", "rfid", "official", "roll"}
BUNDLE_RE = re.compile(r"\b(set|bundle|trial|kit|sample|pack|combo|mystery|random|bulk|sampler|gift|box)\b"
                       r"|세트|묶음|번들|×|\bx\s?\d", re.I)
MATERIAL_RE = re.compile(r"\b(pla|petg|abs|asa|tpu|pctg|pa6|pa12|pc|pet|pva|hips|pp)\b", re.I)
HEX_IN_TEXT = re.compile(r"#([0-9A-Fa-f]{6})")
COLOR_OPT = ("color", "colour", "색", "컬러")
WEIGHT_OPT = ("weight", "무게", "용량")
SHIP_OPT = ("ship", "배송")


def tokens(s: str, drop=frozenset()) -> set[str]:
    t = re.sub(r"[™®]", " ", (s or "").lower())
    t = re.sub(r"(\d)\.(\d)", r"\1\2", t)
    words = set(re.split(r"[^0-9a-z가-힣+]+", t)) - {""}
    return {w for w in words if w not in STOP and w not in drop}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def _compact(s: str | None) -> str:
    return re.sub(r"[^0-9a-z]", "", (s or "").lower())


def _brand_tokens(*names) -> set[str]:
    out = set()
    for n in names:
        if n:
            out |= tokens(n)
            out.add(_compact(n))
    return out


class StoreCatalog:
    def __init__(self, store: dict, fetcher, fx: dict | None = None, max_pages: int = 20):
        self.store = store
        self.currency = (store.get("currency") or "KRW").upper()
        self.rate = float((fx or {}).get(self.currency, 1 if self.currency == "KRW" else 0)) or None
        self.domestic = bool(store.get("domestic", True))
        brands = list(store.get("brands") or []) + ([store["brand"]] if store.get("brand") else [])
        self.brand_names = brands
        self.brands = {_compact(b) for b in brands}
        self.ship_pref = [s.lower() for s in store.get("ship_from_prefer", [])]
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
            self.all_count = len(prods)
            self._products = [p for p in prods if self.usable(p)]
        return self._products

    @staticmethod
    def usable(p: dict) -> bool:
        text = f"{p.get('title', '')} {p.get('product_type', '')}".lower()
        if "filament" not in text and "필라멘트" not in text and not MATERIAL_RE.search(text):
            return False
        if BUNDLE_RE.search(p.get("title", "")):
            return False
        color_opts = [o for o in p.get("options", []) if any(c in o.get("name", "").lower() for c in COLOR_OPT)]
        return len(color_opts) <= 1

    def _brand_ok(self, item: dict, p: dict) -> bool:
        ib = _compact(item["brand"])
        if self.brands and ib not in self.brands:
            return False
        if len(self.brands) != 1:  # 여러 브랜드를 파는 상점이면 상품 쪽에 브랜드가 보여야 한다
            return ib in _compact(f"{p.get('vendor')}{p.get('product_type')}{p.get('title')}")
        return True

    def offers_for(self, item: dict) -> list[dict]:
        drop = _brand_tokens(item["brand"], *self.brand_names)
        want_prod = tokens(f"{item['material']} {item['product']}", drop)
        want_color = tokens(item["color_name"], drop)
        if not want_color or not want_prod:
            return []
        scored = []
        for p in self.products():
            if not self._brand_ok(item, p):
                continue
            have = tokens(p.get("title", ""), drop | tokens(p.get("vendor", "")))
            if item["material"].lower() not in have:  # 소재가 상품 종류에만 적힌 경우
                have |= tokens(p.get("product_type", ""), drop) & {item["material"].lower()}
            sim = jaccard(want_prod, have)
            if sim >= 0.5:
                scored.append((sim, p))
        if not scored:
            return []
        best = max(s for s, _ in scored)
        out = []
        for sim, p in scored:
            if sim < best:
                continue
            out += self._variant_offers(item, p, sim, want_color, drop)
        out.sort(key=lambda o: (o["stock"].endswith("out_of_stock"), -o["match_score"], o["price_per_kg"] or 10**9))
        return out[:5]

    def _variant_offers(self, item, p, sim, want_color, drop) -> list[dict]:
        from fcollect.catalog import delta_e
        opts = p.get("options", [])
        find = lambda keys: next((i for i, o in enumerate(opts) if any(k in o.get("name", "").lower() for k in keys)), None)
        ci, wi, si = find(COLOR_OPT), find(WEIGHT_OPT), find(SHIP_OPT)
        res = []
        for v in p.get("variants", []):
            vals = [v.get(f"option{i + 1}") or "" for i in range(len(opts))] if opts else [v.get("title", "")]
            pick = lambda i: vals[i] if i is not None and i < len(vals) else ""
            ctext = pick(ci) or v.get("title", "")
            if self.ship_pref and si is not None and pick(si).lower() not in self.ship_pref:
                continue
            hexm = HEX_IN_TEXT.search(ctext)
            # 색 옵션에 붙은 제품 낱말(Matte, Silk 등)은 색 이름 비교에서 뺀다
            prod_words = (tokens(p.get("title", ""), drop) | tokens(item["product"], drop)) - want_color
            ctoks = tokens(HEX_IN_TEXT.sub(" ", ctext), drop | {"hex", "code"} | tokens(item["material"]) | prod_words)
            ctoks = {t for t in ctoks if not t.isdigit()}  # 색 번호(10603 등) 무시
            csim = jaccard(want_color, ctoks)
            if csim < 0.6:
                continue
            if hexm and item.get("hex") and delta_e("#" + hexm.group(1), item["hex"]) > 25:
                continue
            grams = matching.parse_weight_g(f"{pick(wi)} {p.get('title', '')} {v.get('title', '')}")
            weight_note = ""
            if not grams:
                grams, weight_note = 1000, ", 무게 표기 없어 1kg 로 추정"
            try:
                raw_price = float(v.get("price") or 0) or None
            except ValueError:
                raw_price = None
            price = round(raw_price * self.rate) if raw_price and self.rate else None
            avail = v.get("available")
            if self.domestic:
                stock = "in_stock" if avail is True else "out_of_stock" if avail is False else "unknown"
                basis = "공식몰 재고 표시(products.json available)"
            else:
                stock = "overseas_in_stock" if avail is True else "overseas_out_of_stock"
                basis = "해외 공식몰 재고 표시, 직구"
            if self.currency != "KRW" and raw_price:
                basis += f", {raw_price} {self.currency} 를 환율 {self.rate} 로 환산"
            res.append({
                "mall": self.store["name"],
                "title": f"{p.get('title')} / {v.get('title')}",
                "price_krw": price,
                "weight_g": grams,
                "price_per_kg": round(price * 1000 / grams) if price and grams else None,
                "url": f"{self.store['base_url'].rstrip('/')}/products/{p.get('handle')}?variant={v.get('id')}",
                "stock": stock,
                "stock_basis": basis + weight_note,
                "match_score": round(0.5 * sim + 0.5 * csim, 2),
            })
        return res
