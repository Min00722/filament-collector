"""Polymaker 공식 위키의 'HEX Codes and Transmission Distances' 표 (제조사 공개값).

주소: https://wiki.polymaker.com/polymaker-products/more-about-our-products/hex-codes-and-transmission-distances.md
표 형식: | SKU | Product Name | Color Name | HEX Code | TD |
Panchroma, PolyTerra, PolyLite 등 약 1,000색. robots.txt 는 전체 허용(2026-12-05 확인).
"""
from __future__ import annotations

import re

DEFAULT_URL = ("https://wiki.polymaker.com/polymaker-products/more-about-our-products/"
               "hex-codes-and-transmission-distances.md")
MATERIALS = ("PLA", "PETG", "ABS", "ASA", "TPU", "PC", "PA6", "PA12", "PET", "PVB", "PP", "HIPS")
MATERIAL_ALIAS = {"COPE": "PET", "COPA": "PA6"}
SUB_BRANDS = ("Panchroma", "PolyTerra", "PolyLite", "PolyMax", "PolySonic", "PolyFlex", "PolyMide",
              "PolyCast", "PolySmooth", "PolyWood", "Fiberon")
ROW_RE = re.compile(r"^\|\s*([A-Z0-9-]+)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*#?([0-9A-Fa-f]{6})\s*\|\s*([0-9.]*)\s*\|")


def _material(product: str) -> str:
    words = re.split(r"[\s/-]+", product.upper())
    for w in words:
        if w in MATERIAL_ALIAS:
            return MATERIAL_ALIAS[w]
    for w in words:
        w = w.rstrip("+")
        if w in MATERIALS:
            return w
    return words[-1] if words else ""


def _strip_product_words(color: str, product: str) -> str:
    pw = {w.lower() for w in re.split(r"\W+", product) if w}
    kept = [w for w in color.split() if w.lower() not in pw]
    return " ".join(kept) or color


def parse(text: str):
    for line in text.splitlines():
        m = ROW_RE.match(line.strip())
        if not m:
            continue
        sku, product, color, hexv, td = m.groups()
        product = re.sub(r"[™®]", "", product).strip()
        brand, rest = "Polymaker", product
        aliases = []
        for sb in SUB_BRANDS:
            if product.lower().startswith(sb.lower()):
                aliases = [sb]
                if sb == "Panchroma":  # catalog(OFD) 에서는 별도 브랜드
                    brand, rest = "Panchroma", product[len(sb):].strip()
                break
        try:
            tdv = float(td) if td else None
        except ValueError:
            tdv = None
        yield {
            "brand": brand,
            "brand_aliases": aliases + (["Polymaker"] if brand != "Polymaker" else []),
            "material": _material(rest),
            "product": rest,
            "color_name": _strip_product_words(color.strip(), product),
            "hex": "#" + hexv.upper(),
            "td": tdv if tdv and tdv > 0 else None,
            "props": {"sku": sku, "polymaker_color_name": color.strip()},
            "links": [],
            "ships_to_kr": False,
            "source": "polymaker_wiki",
        }


def records(cfg, fetcher):
    url = cfg["catalog"].get("polymaker_wiki_url", DEFAULT_URL)
    text = fetcher.get(url).decode("utf-8", "replace")
    yield from parse(text)
