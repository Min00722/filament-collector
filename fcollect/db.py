"""SQLite 저장소. 수집이 중간에 멈춰도 다음 실행이 이어서 한다."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS filaments (
    id TEXT PRIMARY KEY,           -- 브랜드|소재|제품|색이름 을 정규화한 키
    brand TEXT, material TEXT, product TEXT, color_name TEXT,
    hex TEXT, hex_source TEXT,
    td REAL, td_source TEXT, td_values TEXT,   -- td_values: 출처별 값 JSON
    color_class TEXT, color_conf REAL,
    props TEXT,                    -- 물성(온도, 밀도 등) JSON
    links TEXT,                    -- 제조사/해외 구매 링크 JSON
    ships_to_kr INTEGER,           -- 1: 한국 배송 확인, 0: 확인 안 됨
    korea_brand INTEGER,
    priority REAL,
    sources TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS offers (
    filament_id TEXT, source TEXT, mall TEXT, title TEXT,
    price_krw INTEGER, weight_g INTEGER, price_per_kg INTEGER,
    url TEXT, stock TEXT, stock_basis TEXT, match_score REAL,
    fetched_at TEXT
);
CREATE INDEX IF NOT EXISTS offers_fid ON offers(filament_id);
CREATE TABLE IF NOT EXISTS market_state (
    filament_id TEXT PRIMARY KEY, last_checked TEXT, status TEXT, note TEXT
);
CREATE TABLE IF NOT EXISTS api_usage (day TEXT, api TEXT, calls INTEGER, PRIMARY KEY (day, api));
CREATE TABLE IF NOT EXISTS runs (
    started_at TEXT, finished_at TEXT, kind TEXT, items INTEGER, errors INTEGER, note TEXT
);
"""


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def upsert_filament(con, row: dict):
    row = dict(row)
    for k in ("td_values", "props", "links", "sources"):
        if not isinstance(row.get(k), (str, type(None))):
            row[k] = json.dumps(row[k], ensure_ascii=False)
    row["updated_at"] = now()
    cols = ", ".join(row)
    ph = ", ".join(f":{k}" for k in row)
    upd = ", ".join(f"{k}=excluded.{k}" for k in row if k != "id")
    con.execute(f"INSERT INTO filaments ({cols}) VALUES ({ph}) ON CONFLICT(id) DO UPDATE SET {upd}", row)


def replace_offers(con, filament_id: str, source: str, offers: list[dict]):
    con.execute("DELETE FROM offers WHERE filament_id=? AND source=?", (filament_id, source))
    ts = now()
    for o in offers:
        con.execute(
            "INSERT INTO offers (filament_id, source, mall, title, price_krw, weight_g, price_per_kg,"
            " url, stock, stock_basis, match_score, fetched_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (filament_id, source, o.get("mall"), o.get("title"), o.get("price_krw"), o.get("weight_g"),
             o.get("price_per_kg"), o.get("url"), o.get("stock"), o.get("stock_basis"),
             o.get("match_score"), ts))


def set_state(con, filament_id: str, status: str, note: str = ""):
    con.execute("INSERT INTO market_state VALUES (?,?,?,?) ON CONFLICT(filament_id) DO UPDATE SET "
                "last_checked=excluded.last_checked, status=excluded.status, note=excluded.note",
                (filament_id, now(), status, note))


def usage(con, api: str) -> int:
    day = datetime.now().strftime("%Y-%m-%d")
    r = con.execute("SELECT calls FROM api_usage WHERE day=? AND api=?", (day, api)).fetchone()
    return r["calls"] if r else 0


def add_usage(con, api: str, n: int = 1):
    day = datetime.now().strftime("%Y-%m-%d")
    con.execute("INSERT INTO api_usage VALUES (?,?,?) ON CONFLICT(day, api) DO UPDATE SET calls=calls+?",
                (day, api, n, n))


def log_run(con, started: str, kind: str, items: int, errors: int, note: str = ""):
    con.execute("INSERT INTO runs VALUES (?,?,?,?,?,?)", (started, now(), kind, items, errors, note))
    con.commit()
