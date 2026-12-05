"""예의 있게 웹에서 받아 오는 도구: robots.txt 확인, 사이트별 간격, 재시도, 디스크 캐시."""
from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from pathlib import Path


class FetchError(Exception):
    pass


class RobotsDenied(FetchError):
    pass


class Fetcher:
    def __init__(self, user_agent: str, cache_dir: Path | None = None,
                 min_interval: float = 1.5, cache_ttl_hours: float = 12,
                 timeout: float = 30, retries: int = 3):
        self.ua = user_agent
        self.cache_dir = cache_dir
        self.min_interval = min_interval
        self.ttl = cache_ttl_hours * 3600
        self.timeout = timeout
        self.retries = retries
        self._last: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self.requests_made = 0
        if cache_dir:
            cache_dir.mkdir(parents=True, exist_ok=True)

    # ── robots.txt ──
    def allowed(self, url: str) -> bool:
        parts = urllib.parse.urlsplit(url)
        base = f"{parts.scheme}://{parts.netloc}"
        if base not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                raw = self._raw_get(base + "/robots.txt", {})
                rp.parse(raw.decode("utf-8", "replace").splitlines())
            except urllib.error.HTTPError as e:
                if 400 <= e.code < 500:
                    rp = None  # robots.txt 없음 → 허용
                else:
                    raise FetchError(f"{base}/robots.txt 를 읽지 못했습니다 ({e.code}). 안전을 위해 건너뜁니다.")
            except (urllib.error.URLError, TimeoutError) as e:
                raise FetchError(f"{base}/robots.txt 를 읽지 못했습니다 ({e}). 안전을 위해 건너뜁니다.")
            self._robots[base] = rp
        rp = self._robots[base]
        return True if rp is None else rp.can_fetch(self.ua, url)

    # ── 내부 ──
    def _wait(self, host: str):
        last = self._last.get(host)
        if last is not None:
            gap = time.monotonic() - last
            if gap < self.min_interval:
                time.sleep(self.min_interval - gap)
        self._last[host] = time.monotonic()

    def _raw_get(self, url: str, headers: dict) -> bytes:
        host = urllib.parse.urlsplit(url).netloc
        req = urllib.request.Request(url, headers={"User-Agent": self.ua, **headers})
        delay = 2.0
        for attempt in range(self.retries + 1):
            self._wait(host)
            self.requests_made += 1
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    return resp.read()
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503, 504) and attempt < self.retries:
                    ra = e.headers.get("Retry-After")
                    time.sleep(float(ra) if ra and ra.isdigit() else delay)
                    delay *= 2
                    continue
                raise
            except (urllib.error.URLError, TimeoutError):
                if attempt < self.retries:
                    time.sleep(delay)
                    delay *= 2
                    continue
                raise
        raise FetchError(url)

    def _cache_path(self, url: str, headers: dict) -> Path | None:
        if not self.cache_dir:
            return None
        key = hashlib.sha256((url + json.dumps(sorted(headers.items()))).encode()).hexdigest()[:32]
        return self.cache_dir / f"{key}.bin"

    # ── 공개 ──
    def get(self, url: str, headers: dict | None = None, check_robots: bool = True,
            use_cache: bool = True) -> bytes:
        headers = headers or {}
        cp = self._cache_path(url, headers) if use_cache else None
        if cp and cp.exists() and time.time() - cp.stat().st_mtime < self.ttl:
            return cp.read_bytes()
        if check_robots and not self.allowed(url):
            raise RobotsDenied(f"robots.txt 가 이 주소의 수집을 막습니다: {url}")
        try:
            data = self._raw_get(url, headers)
        except urllib.error.HTTPError as e:
            body = e.read()[:300].decode("utf-8", "replace")
            raise FetchError(f"HTTP {e.code}: {url} {body}") from None
        except (urllib.error.URLError, TimeoutError) as e:
            raise FetchError(f"연결 실패: {url} ({e})") from None
        if cp:
            cp.write_bytes(data)
        return data

    def get_json(self, url: str, **kw):
        return json.loads(self.get(url, **kw).decode("utf-8-sig"))
