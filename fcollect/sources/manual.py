"""직접 입력한 TD/HEX (CSV). 제조사 표, HueForge 에서 본 값, TD-1 측정값 등을 적는다.

열: brand,material,product,color_name,hex,td,source_note
"""
from __future__ import annotations

import csv
from pathlib import Path


def records(path: Path):
    if not path.exists():
        return
    with open(path, encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            if not (row.get("brand") or "").strip() or (row.get("brand") or "").startswith("#"):
                continue
            td = (row.get("td") or "").strip()
            yield {
                "brand": row["brand"].strip(),
                "material": (row.get("material") or "").strip(),
                "product": (row.get("product") or "").strip(),
                "color_name": (row.get("color_name") or "").strip(),
                "hex": (row.get("hex") or "").strip() or None,
                "td": float(td) if td else None,
                "props": {"note": row["source_note"]} if row.get("source_note") else {},
                "links": [],
                "ships_to_kr": False,
                "source": "manual",
            }
