"""여러 출처의 TD/HEX 레코드를 합쳐 필라멘트 목록(catalog)을 만든다."""
from __future__ import annotations

import math
import re

from fcollect import colors, db
from fcollect.sources import filamentcolors, manual, ofd, polymaker_wiki

SOURCE_RANK = {"manual": 0, "polymaker_wiki": 1, "ofd": 2, "filamentcolors": 3}


def slug(s: str | None) -> str:
    return re.sub(r"[^0-9a-z가-힣]+", "", (s or "").lower())


def key_of(r: dict) -> str:
    return "|".join((slug(r["brand"]), slug(r["material"]), slug(r["product"]), slug(r["color_name"])))


def _lab(hex_value: str):
    h = colors.norm_hex(hex_value)
    rgb = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    x = (0.4124 * lin[0] + 0.3576 * lin[1] + 0.1805 * lin[2]) / 0.95047
    y = 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    z = (0.0193 * lin[0] + 0.1192 * lin[1] + 0.9505 * lin[2]) / 1.08883
    f = [t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116 for t in (x, y, z)]
    return 116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])


def delta_e(h1: str | None, h2: str | None) -> float:
    if not (colors.norm_hex(h1) and colors.norm_hex(h2)):
        return 999.0
    return math.dist(_lab(h1), _lab(h2))


class Merger:
    def __init__(self):
        self.items: dict[str, dict] = {}
        self._by_bc: dict[str, list[str]] = {}

    def _new(self, k: str, r: dict):
        it = {
            "id": k, "brand": r["brand"], "material": r["material"], "product": r["product"],
            "color_name": r["color_name"], "hex": colors.norm_hex(r.get("hex")),
            "hex_source": r["source"] if colors.norm_hex(r.get("hex")) else None,
            "td_values": {}, "props": dict(r.get("props") or {}), "links": list(r.get("links") or []),
            "ships_to_kr": bool(r.get("ships_to_kr")), "sources": [r["source"]],
        }
        if r.get("td") is not None:
            it["td_values"][r["source"]] = r["td"]
        self.items[k] = it
        bc = slug(r["brand"]) + "|" + slug(r["color_name"])
        self._by_bc.setdefault(bc, []).append(k)

    def _merge_into(self, it: dict, r: dict):
        if r["source"] not in it["sources"]:
            it["sources"].append(r["source"])
        if r.get("td") is not None:
            it["td_values"].setdefault(r["source"], r["td"])
        h = colors.norm_hex(r.get("hex"))
        if h and (not it["hex"] or SOURCE_RANK.get(r["source"], 9) < SOURCE_RANK.get(it["hex_source"], 9)):
            it["hex"], it["hex_source"] = h, r["source"]
        for k, v in (r.get("props") or {}).items():
            it["props"].setdefault(k, v)
        seen = {l["url"] for l in it["links"]}
        it["links"] += [l for l in r.get("links") or [] if l["url"] not in seen]
        it["ships_to_kr"] = it["ships_to_kr"] or bool(r.get("ships_to_kr"))

    def add(self, r: dict, fuzzy: bool = False):
        if not r.get("brand") or not (r.get("color_name") or r.get("hex")):
            return
        k = key_of(r)
        if k in self.items:
            self._merge_into(self.items[k], r)
            return
        if fuzzy:  # 같은 브랜드(별칭 포함)·같은 색 이름·같은 소재·비슷한 색이면 같은 필라멘트로 본다
            best = None
            for b in [r["brand"], *r.get("brand_aliases", [])]:
                bc = slug(b) + "|" + slug(r["color_name"])
                for ck in self._by_bc.get(bc, []):
                    c = self.items[ck]
                    if slug(c["material"]) != slug(r["material"]):
                        continue
                    d = delta_e(c["hex"], r.get("hex"))
                    # 제품명이 같으면 가산점(같은 브랜드에 같은 색 이름의 다른 제품군이 있을 때)
                    same_prod = slug(c["product"]) == slug(r["product"])
                    score = d - (5 if same_prod else 0)
                    if d < 12 and (best is None or score < best[0]):
                        best = (score, c)
            if best:
                self._merge_into(best[1], r)
                return
        self._new(k, r)


def finalize(it: dict, cfg) -> dict | None:
    if colors.PRODUCT_MULTI_RE.search(it["product"] or ""):  # 2색·그라데이션 제품군
        return None
    cls, conf = colors.classify(it["hex"], it["color_name"])
    if cls not in cfg["general"].get("colors", colors.CLASSES):
        return None
    tdv = it["td_values"]
    td_src = min(tdv, key=lambda s: SOURCE_RANK.get(s, 9)) if tdv else None
    kb = {slug(b) for b in cfg["catalog"].get("korea_brands", [])}
    korea_brand = slug(it["brand"]) in kb
    priority = (3 if td_src else 0) + (2 if korea_brand else 0) + (1 if it["ships_to_kr"] else 0) + conf
    return {
        **{k: it[k] for k in ("id", "brand", "material", "product", "color_name", "hex", "hex_source",
                              "props", "links", "sources")},
        "td": tdv.get(td_src) if td_src else None, "td_source": td_src, "td_values": tdv,
        "color_class": cls, "color_conf": conf, "ships_to_kr": int(it["ships_to_kr"]),
        "korea_brand": int(korea_brand), "priority": round(priority, 2),
    }


def build(cfg, fetcher, con, log=print) -> dict:
    m = Merger()
    stats = {}
    for src in cfg["catalog"].get("sources", ["manual", "ofd", "polymaker_wiki", "filamentcolors"]):
        n = 0
        try:
            if src == "manual":
                it = manual.records(cfg.path(cfg["catalog"].get("manual_csv", "data/manual_td.csv")))
            elif src == "ofd":
                it = ofd.records(ofd.load_tree(cfg, fetcher), cfg["general"].get("diameter", 1.75))
            elif src == "filamentcolors":
                it = filamentcolors.records(cfg, fetcher)
            elif src == "polymaker_wiki":
                it = polymaker_wiki.records(cfg, fetcher)
            else:
                log(f"  알 수 없는 출처: {src}")
                continue
            for r in it:
                m.add(r, fuzzy=(src != "ofd"))
                n += 1
        except Exception as e:  # 한 출처가 실패해도 나머지는 진행
            log(f"  [{src}] 실패: {e}")
            stats[src] = f"실패: {e}"
            continue
        stats[src] = n
        log(f"  [{src}] 레코드 {n}개")
    kept_ids = []
    for it in m.items.values():
        row = finalize(it, cfg)
        if row:
            db.upsert_filament(con, row)
            kept_ids.append(row["id"])
    kept = len(kept_ids)
    # 모든 출처를 잘 읽었을 때만, 이번 목록에서 빠진 필라멘트(분류 규칙이 바뀐 것 등)를 지운다
    if kept and not any(isinstance(v, str) for v in stats.values()):
        con.execute("CREATE TEMP TABLE IF NOT EXISTS keep_ids (id TEXT PRIMARY KEY)")
        con.execute("DELETE FROM keep_ids")
        con.executemany("INSERT OR IGNORE INTO keep_ids VALUES (?)", [(i,) for i in kept_ids])
        removed = con.execute("DELETE FROM filaments WHERE id NOT IN (SELECT id FROM keep_ids)").rowcount
        con.execute("DELETE FROM offers WHERE filament_id NOT IN (SELECT id FROM keep_ids)")
        con.execute("DELETE FROM market_state WHERE filament_id NOT IN (SELECT id FROM keep_ids)")
        stats["removed"] = removed
        if removed:
            log(f"  목록에서 빠진 필라멘트 {removed}개를 지웠습니다(분류 규칙 변경 등)")
    con.commit()
    stats["kept"] = kept
    stats["merged_total"] = len(m.items)
    return stats
