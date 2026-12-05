"""수집 결과를 CSV / JSON / mixcolor 필라멘트 JSON / 보기용 HTML 로 내보낸다."""
from __future__ import annotations

import csv
import hashlib
import json
import re
from pathlib import Path

from fcollect import colors, db

STOCK_LABEL = {"in_stock": "재고있음(공식몰 확인)", "listed": "판매중(추정)",
               "out_of_stock": "품절", "overseas": "해외 직구만 재고있음", "overseas_oos": "해외 직구 품절", "none": "판매처 못 찾음",
               "unchecked": "미조사"}

CSV_COLS = ["id", "color_class", "brand", "material", "product", "color_name", "hex", "hex_source",
            "td", "td_source", "kind_guess", "min_price_krw", "min_price_per_kg", "min_price_mall",
            "min_price_url", "offer_count", "domestic_stock", "stock_basis", "ships_to_kr",
            "overseas_links", "last_checked", "color_conf", "korea_brand"]


def _loads(s, default):
    try:
        return json.loads(s) if s else default
    except (TypeError, json.JSONDecodeError):
        return default


def kind_guess(td) -> str:
    # mixcolor 의 kind: TD 가 있으면 반투명(trans)으로 본다. 추정값.
    return "trans" if td is not None and td > 1.5 else "opaque"


def summarize(con) -> list[dict]:
    states = {r["filament_id"]: dict(r) for r in con.execute("SELECT * FROM market_state")}
    offers: dict[str, list[dict]] = {}
    for r in con.execute("SELECT * FROM offers"):
        offers.setdefault(r["filament_id"], []).append(dict(r))
    out = []
    for f in con.execute("SELECT * FROM filaments ORDER BY color_class, brand, material, color_name"):
        f = dict(f)
        offs = offers.get(f["id"], [])
        st = states.get(f["id"])
        # 대표 가격: 국내 > 해외, 재고 있음 > 없음, 그다음 kg당 가격이 가장 싼 것
        priced = [o for o in offs if o["price_krw"]]
        best = min(priced, key=lambda o: (o["stock"].startswith("overseas"), o["stock"].endswith("out_of_stock"),
                                          o["price_per_kg"] or o["price_krw"])) if priced else None
        stocks = {o["stock"] for o in offs}
        if not st:
            stock = "unchecked"
        elif "in_stock" in stocks:
            stock = "in_stock"
        elif "listed" in stocks:
            stock = "listed"
        elif "out_of_stock" in stocks:
            stock = "out_of_stock"
        elif "overseas_in_stock" in stocks:
            stock = "overseas"
        elif "overseas_out_of_stock" in stocks:
            stock = "overseas_oos"
        else:
            stock = "none"
        want = {"overseas": "overseas_in_stock", "overseas_oos": "overseas_out_of_stock"}.get(stock, stock)
        basis = sorted({o["stock_basis"] for o in offs if o["stock"] == want and o["stock_basis"]})
        links = _loads(f["links"], [])
        out.append({
            **{k: f[k] for k in ("id", "color_class", "brand", "material", "product", "color_name", "hex",
                                 "hex_source", "td", "td_source", "color_conf")},
            "td_values": _loads(f["td_values"], {}),
            "props": _loads(f["props"], {}),
            "kind_guess": kind_guess(f["td"]),
            "min_price_krw": best["price_krw"] if best else None,
            "min_price_per_kg": best["price_per_kg"] if best else None,
            "min_price_mall": best["mall"] if best else None,
            "min_price_url": best["url"] if best else None,
            "offer_count": len(offs),
            "offers": [{k: o[k] for k in ("source", "mall", "title", "price_krw", "weight_g", "price_per_kg",
                                          "url", "stock", "match_score", "fetched_at")} for o in offs],
            "domestic_stock": STOCK_LABEL[stock],
            "stock_code": stock,
            "stock_basis": "; ".join(basis),
            "ships_to_kr": bool(f["ships_to_kr"]),
            "korea_brand": bool(f["korea_brand"]),
            "overseas_links": [l["url"] for l in links][:5],
            "last_checked": st["last_checked"] if st else None,
        })
    return out


def write_csv(rows: list[dict], path: Path):
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:  # 엑셀에서 한글이 깨지지 않게 BOM
        w = csv.DictWriter(fh, fieldnames=CSV_COLS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            r = dict(r)
            r["overseas_links"] = " ".join(r["overseas_links"])
            w.writerow(r)


def _letters(s: str, n: int = 6) -> str:
    h = hashlib.sha1(s.encode()).digest()
    return "".join(chr(97 + b % 26) for b in h[:n])


def mixcolor_id(row: dict) -> str:
    """mixcolor ID 규칙: 영문자로 시작, 영문·숫자·_·- 만, 32자 이하, 숫자로 끝나면 안 됨."""
    brand = re.sub(r"[^A-Za-z0-9]", "", row["brand"])[:10] or "x"
    return f"{row['color_class']}_{brand}_{_letters(row['id'])}"


def to_mixcolor(row: dict) -> dict:
    td = row["td"]
    return {
        "schema": 2,
        "id": mixcolor_id(row),
        "brand": row["brand"],
        "product": f"{row['product']}".strip() if row["material"].lower() in row["product"].lower()
        else f"{row['material']} {row['product']}".strip(),
        "color_name": row["color_name"],
        "hex": colors.norm_hex(row["hex"]) or "#FFFFFF",
        "kind": row["kind_guess"],
        "td": float(td) if td is not None else None,
        "overrides": {},
    }


def write_all(con, out_dir: Path, mixcolor_only_td: bool = True) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = summarize(con)
    write_csv(rows, out_dir / "filaments.csv")
    meta = {"generated_at": db.now(), "count": len(rows),
            "sources": {"ofd": "Open Filament Database (SimplyPrint, MIT)",
                        "filamentcolors": "filamentcolors.xyz (CC BY 4.0)",
                        "shopify": "공식몰 공개 상품 목록(products.json)", "manual": "직접 입력"},
            "notes": ["해외 직구 가격은 config 의 [fx] 환율로 원화 환산한 값(배송비·관세 제외)",
                      "kind_guess 는 TD 유무로 정한 추정값", "color_class 는 HEX 색상 구간으로 나눈 자동 분류"]}
    (out_dir / "filaments.json").write_text(
        json.dumps({"meta": meta, "filaments": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    mix = [to_mixcolor(r) for r in rows if r["hex"] and (r["td"] is not None or not mixcolor_only_td)]
    (out_dir / "mixcolor_filaments.json").write_text(
        json.dumps({"mixcolor_library": 1, "filaments": mix}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    from fcollect import viewer
    viewer.write(rows, meta, out_dir / "viewer.html")
    return {"rows": len(rows), "mixcolor": len(mix), "out_dir": str(out_dir)}
