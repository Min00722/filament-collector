"""Open Filament Database (SimplyPrint, MIT) 읽기.

구조: data/<브랜드>/<소재>/<제품>/<색>/variant.json (+ sizes.json), 제품 폴더의 filament.json,
브랜드 폴더의 brand.json, stores/<상점>/store.json.
variant.json 의 transmission_distance 가 TD, color_hex 가 HEX.
"""
from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

PROP_KEYS = ("density", "min_print_temperature", "max_print_temperature", "min_bed_temperature",
             "max_bed_temperature", "max_volumetric_speed", "dry_temperature", "dry_time",
             "data_sheet_url")


class _Tree:
    """폴더나 zip 을 같은 방식으로 읽는다. 이름은 'data/...' 또는 'stores/...' 로 맞춘다."""

    def __init__(self, files: dict[str, callable]):
        self.files = files

    @classmethod
    def from_dir(cls, root: Path):
        files = {}
        for p in root.rglob("*.json"):
            rel = p.relative_to(root).as_posix()
            if rel.startswith(("data/", "stores/")):
                files[rel] = p.read_bytes
        return cls(files)

    @classmethod
    def from_zip(cls, raw: bytes):
        zf = zipfile.ZipFile(io.BytesIO(raw))
        files = {}
        for name in zf.namelist():
            if not name.endswith(".json"):
                continue
            rel = name.split("/", 1)[1] if "/" in name else name  # 최상위 폴더 제거
            if rel.startswith(("data/", "stores/")):
                files[rel] = (lambda n=name: zf.read(n))
        return cls(files)

    def json(self, rel: str):
        f = self.files.get(rel)
        if f is None:
            return None
        try:
            return json.loads(f().decode("utf-8-sig"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None


def load_tree(cfg, fetcher) -> _Tree:
    path = cfg["catalog"].get("ofd_path") or ""
    if path:
        return _Tree.from_dir(cfg.path(path))
    raw = fetcher.get(cfg["catalog"]["ofd_zip_url"], check_robots=False)  # GitHub 공식 다운로드 경로
    return _Tree.from_zip(raw)


def records(tree: _Tree, diameter: float = 1.75):
    stores = {}
    for rel in tree.files:
        if rel.startswith("stores/") and rel.endswith("/store.json"):
            d = tree.json(rel) or {}
            stores[d.get("id") or rel.split("/")[1]] = d
    kr_stores = {sid for sid, d in stores.items()
                 if "KR" in (d.get("ships_to") or []) or "KR" in (d.get("ships_from") or [])}

    for rel in sorted(tree.files):
        parts = rel.split("/")
        if len(parts) != 6 or parts[0] != "data" or parts[5] != "variant.json":
            continue
        _, b, m, f, _v, _ = parts
        var = tree.json(rel) or {}
        if var.get("discontinued"):
            continue
        brand = tree.json(f"data/{b}/brand.json") or {}
        fil = tree.json(f"data/{b}/{m}/{f}/filament.json") or {}
        if fil.get("discontinued"):
            continue
        sizes = tree.json(rel.replace("variant.json", "sizes.json")) or []
        if isinstance(sizes, dict):
            sizes = [sizes]
        dia_ok = [s for s in sizes if isinstance(s, dict) and s.get("diameter") in (None, diameter)]
        if sizes and not dia_ok:
            continue
        links, weights = [], set()
        for s in dia_ok:
            if s.get("filament_weight"):
                weights.add(s["filament_weight"])
            for pl in s.get("purchase_links") or []:
                if pl.get("url"):
                    links.append({"store": stores.get(pl.get("store_id"), {}).get("name", pl.get("store_id")),
                                  "url": pl["url"], "ships_to_kr": pl.get("store_id") in kr_stores})
        props = {k: fil[k] for k in PROP_KEYS if k in fil}
        if weights:
            props["weights_g"] = sorted(weights)
        if var.get("traits"):
            props["traits"] = sorted(k for k, v in var["traits"].items() if v)
        yield {
            "brand": brand.get("name") or b,
            "material": m,
            "product": fil.get("name") or f,
            "color_name": var.get("name") or _v,
            "hex": var.get("color_hex"),
            "td": var.get("transmission_distance"),
            "props": props,
            "links": links,
            "ships_to_kr": any(l["ships_to_kr"] for l in links),
            "brand_origin": brand.get("origin"),
            "source": "ofd",
        }
