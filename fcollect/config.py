from __future__ import annotations

import os
import sys
from pathlib import Path

if sys.version_info < (3, 11):
    raise SystemExit("Python 3.11 이상이 필요합니다.")
import tomllib

ROOT = Path(__file__).resolve().parent.parent


class Config(dict):
    def path(self, rel: str) -> Path:
        p = Path(rel)
        return p if p.is_absolute() else ROOT / p


def load(path: str | None = None) -> Config:
    candidates = [Path(path)] if path else [ROOT / "config.toml", ROOT / "config.example.toml"]
    for p in candidates:
        if p.exists():
            with open(p, "rb") as fh:
                cfg = Config(tomllib.load(fh))
            break
    else:
        raise SystemExit(f"설정 파일이 없습니다: {candidates[0]}")
    nav = cfg.setdefault("naver", {})
    nav["client_id"] = os.environ.get("NAVER_CLIENT_ID") or nav.get("client_id", "")
    nav["client_secret"] = os.environ.get("NAVER_CLIENT_SECRET") or nav.get("client_secret", "")
    for sec in ("general", "catalog", "market"):
        cfg.setdefault(sec, {})
    cfg.setdefault("shopify", [])
    return cfg
