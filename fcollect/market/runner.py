"""n개 단위 시장 조사: 오래 확인 안 한 필라멘트부터, 우선순위 높은 순으로 n개를 골라 조사한다."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fcollect import db
from fcollect.market import naver, shopify
from fcollect.matching import build_query


def covered_brands(cfg) -> list[str]:
    """켜 둔 상점이 다루는 브랜드(소문자·영숫자만). 네이버가 켜져 있으면 전부 대상이라 빈 목록."""
    import re
    if cfg["naver"].get("enabled") and cfg["naver"].get("client_id"):
        return []
    out = set()
    for st in cfg.get("shopify", []):
        if st.get("enabled", True):
            for b in list(st.get("brands") or []) + ([st["brand"]] if st.get("brand") else []):
                out.add(re.sub(r"[^0-9a-z]", "", b.lower()))
    return sorted(out)


def pick_batch(con, cfg, n: int) -> list[dict]:
    hours = float(cfg["market"].get("recheck_hours", 72))
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).replace(microsecond=0).isoformat()
    td_clause = "" if cfg["market"].get("include_without_td", True) else "AND f.td IS NOT NULL"
    # 켜 둔 상점이 다루는 브랜드를 먼저 조사한다(판매처가 없는 브랜드는 뒤로)
    cov = covered_brands(cfg)
    con.create_function("compact", 1, lambda x: "".join(c for c in (x or "").lower() if c.isascii() and c.isalnum()))
    cov_sql = f"compact(f.brand) IN ({','.join('?' * len(cov))})" if cov else "1"
    rows = con.execute(
        f"""SELECT f.* FROM filaments f LEFT JOIN market_state s ON s.filament_id = f.id
            WHERE (s.last_checked IS NULL OR s.last_checked < ?) {td_clause}
            ORDER BY ({cov_sql}) DESC, (s.last_checked IS NOT NULL), f.priority DESC, f.id LIMIT ?""",
        (cutoff, *cov, n)).fetchall()
    return [dict(r) for r in rows]


def run_batch(cfg, fetcher, con, n: int, log=print) -> dict:
    started = db.now()
    batch = pick_batch(con, cfg, n)
    nav_ok = bool(cfg["naver"].get("enabled") and cfg["naver"].get("client_id") and cfg["naver"].get("client_secret"))
    if cfg["naver"].get("enabled") and not nav_ok:
        log("  네이버 API 키가 없어 네이버 쇼핑 조사는 건너뜁니다 (config.toml 또는 환경 변수 설정).")
    stores = [shopify.StoreCatalog(s, fetcher, cfg.get("fx", {})) for s in cfg.get("shopify", []) if s.get("enabled", True)]
    done = errors = 0
    stop_naver = False
    for item in batch:
        notes, found = [], 0
        if nav_ok and not stop_naver:
            q = build_query(item["brand"], item["material"], item["color_name"])
            try:
                res = naver.search(cfg, fetcher, con, q)
                offers = naver.offers_for(item, res)
                db.replace_offers(con, item["id"], "naver", offers)
                found += len(offers)
            except naver.QuotaExceeded as e:
                stop_naver = True
                notes.append(str(e))
            except Exception as e:
                errors += 1
                notes.append(f"naver: {e}")
                if "HTTP 401" in str(e) or "HTTP 403" in str(e):
                    stop_naver = True
                    log("  네이버 API 가 인증을 거부했습니다. 네이버 쇼핑 검색 API 는 2026-07-31 에 종료되었습니다. "
                        "config.toml 의 [naver] enabled = false 로 두세요. 이번 실행에서는 더 부르지 않습니다.")
        for st in stores:
            offers = st.offers_for(item)
            if st.error:
                notes.append(f"{st.store['name']}: {st.error}")
            db.replace_offers(con, item["id"], "shopify:" + st.store["name"], offers)
            found += len(offers)
        status = "found" if found else ("error" if notes and not found else "not_found")
        db.set_state(con, item["id"], status, "; ".join(notes)[:500])
        con.commit()
        done += 1
        log(f"  [{done}/{len(batch)}] {item['color_class']} {item['brand']} {item['material']} "
            f"{item['color_name']} → 판매처 {found}곳" + (f" ({notes[0][:80]})" if notes else ""))
    db.log_run(con, started, "market", done, errors)
    return {"processed": done, "errors": errors, "remaining": remaining(con, cfg)}


def remaining(con, cfg) -> int:
    hours = float(cfg["market"].get("recheck_hours", 72))
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).replace(microsecond=0).isoformat()
    td_clause = "" if cfg["market"].get("include_without_td", True) else "AND f.td IS NOT NULL"
    return con.execute(
        f"""SELECT COUNT(*) FROM filaments f LEFT JOIN market_state s ON s.filament_id = f.id
            WHERE (s.last_checked IS NULL OR s.last_checked < ?) {td_clause}""", (cutoff,)).fetchone()[0]
