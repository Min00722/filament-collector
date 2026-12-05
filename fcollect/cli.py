"""명령줄 진입점.

  python -m fcollect catalog                 TD/HEX 목록 새로 만들기
  python -m fcollect market -n 20 -k 3       시장 조사 20개씩 3묶음
  python -m fcollect run -n 20 --loop        목록 갱신(하루 1번) + n개씩 계속 조사 + 내보내기
  python -m fcollect export                  out/ 에 CSV·JSON·mixcolor·viewer.html 쓰기
  python -m fcollect status                  진행 상황 보기
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime, timedelta, timezone

from fcollect import catalog, config, db, export
from fcollect.http import Fetcher
from fcollect.market import runner


def _setup(args):
    cfg = config.load(args.config)
    g = cfg["general"]
    fetcher = Fetcher(g.get("user_agent", "filament-collector/0.1"),
                      cfg.path(g.get("cache_dir", "data/cache")),
                      float(g.get("min_interval_sec", 1.5)), float(g.get("cache_ttl_hours", 12)))
    con = db.connect(cfg.path(g.get("db_path", "data/collector.db")))
    return cfg, fetcher, con


def cmd_catalog(cfg, fetcher, con, args):
    started = db.now()
    if args.sources:
        cfg["catalog"]["sources"] = args.sources.split(",")
    print("TD/HEX 목록 만드는 중…")
    st = catalog.build(cfg, fetcher, con)
    db.log_run(con, started, "catalog", st.get("kept", 0), 0, str(st))
    print(f"완료: 합친 필라멘트 {st['merged_total']}개 중 CMYKWRGB {st['kept']}개 저장")


def cmd_market(cfg, fetcher, con, args):
    n = args.batch_size or int(cfg["market"].get("batch_size", 20))
    for k in range(args.batches):
        print(f"시장 조사 묶음 {k + 1}/{args.batches} (n={n})")
        st = runner.run_batch(cfg, fetcher, con, n)
        print(f"  처리 {st['processed']}개, 오류 {st['errors']}개, 남은 대상 {st['remaining']}개")
        if st["processed"] == 0:
            break


def cmd_export(cfg, fetcher, con, args):
    st = export.write_all(con, cfg.path(cfg["general"].get("out_dir", "out")), not args.mixcolor_all)
    print(f"내보냄: {st['rows']}개 → {st['out_dir']} (mixcolor 용 {st['mixcolor']}개)")


def cmd_status(cfg, fetcher, con, args):
    q = lambda s, *a: con.execute(s, a).fetchone()[0]
    print(f"필라멘트 {q('SELECT COUNT(*) FROM filaments')}개 (TD 있음 {q('SELECT COUNT(*) FROM filaments WHERE td IS NOT NULL')}개)")
    for r in con.execute("SELECT color_class, COUNT(*) n, SUM(td IS NOT NULL) t FROM filaments GROUP BY color_class"):
        print(f"  {r['color_class']}: {r['n']}개 (TD {r['t']})")
    print(f"시장 조사 완료 {q('SELECT COUNT(*) FROM market_state')}개, 판매처 찾음 "
          f"{q('SELECT COUNT(*) FROM market_state WHERE status=?', 'found')}개, "
          f"남은 대상 {runner.remaining(con, cfg)}개")
    print(f"오늘 네이버 API 호출 {db.usage(con, 'naver')}회")
    last = con.execute("SELECT * FROM runs ORDER BY started_at DESC LIMIT 3").fetchall()
    for r in last:
        print(f"  최근 실행: {r['started_at']} {r['kind']} {r['items']}개 오류 {r['errors']}")


def cmd_check_store(cfg, fetcher, con, args):
    """Shopify 상점을 읽을 수 있는지, 필라멘트가 몇 개인지, 통화가 무엇인지 확인한다."""
    from fcollect.market import shopify
    base = args.url.rstrip("/")
    try:
        allowed = fetcher.allowed(base + "/products.json")
    except Exception as e:
        print(f"robots.txt 확인 실패: {e}")
        return
    print(f"robots.txt: {'허용' if allowed else '막힘 (이 상점은 쓸 수 없습니다)'}")
    if not allowed:
        return
    st = shopify.StoreCatalog({"name": base, "base_url": base}, fetcher)
    prods = st.products()
    if st.error:
        print(f"products.json 읽기 실패: {st.error}")
        print("Shopify 상점이 아니거나 목록을 막아 둔 상점입니다.")
        return
    fil = [p for p in prods if "filament" in (p.get("title", "") + p.get("product_type", "")).lower()
           or "필라멘트" in p.get("title", "")]
    print(f"상품 {len(prods)}개, 그중 필라멘트로 보이는 것 {len(fil)}개")
    for p in fil[:5]:
        v = (p.get("variants") or [{}])[0]
        print(f"  - {p.get('title')} / {v.get('title')} : {v.get('price')} (재고 {v.get('available')})")
    print("가격 숫자를 보고 통화(KRW/USD 등)를 config.toml 의 currency 에 적으세요.")


def _catalog_age_hours(con) -> float:
    r = con.execute("SELECT MAX(finished_at) FROM runs WHERE kind='catalog'").fetchone()[0]
    if not r:
        return 1e9
    return (datetime.now(timezone.utc) - datetime.fromisoformat(r)).total_seconds() / 3600


def cmd_run(cfg, fetcher, con, args):
    while True:
        if _catalog_age_hours(con) > args.catalog_every:
            cmd_catalog(cfg, fetcher, con, argparse.Namespace(sources=None))
        args.batches = args.batches or 1
        cmd_market(cfg, fetcher, con, args)
        cmd_export(cfg, fetcher, con, argparse.Namespace(mixcolor_all=False))
        if not args.loop:
            break
        nxt = datetime.now() + timedelta(seconds=args.interval)
        print(f"다음 묶음: {nxt:%H:%M:%S} (Ctrl+C 로 멈춤)")
        time.sleep(args.interval)


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows 콘솔 한글
    p = argparse.ArgumentParser(prog="fcollect", description="국내 유통 필라멘트 정보 수집기")
    p.add_argument("--config", help="설정 파일 (기본: config.toml, 없으면 config.example.toml)")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("catalog", help="TD/HEX 목록 만들기")
    c.add_argument("--sources", help="쉼표로 구분: manual,ofd,filamentcolors")
    for name in ("market", "run"):
        m = sub.add_parser(name, help="시장 조사" if name == "market" else "자동 반복 실행")
        m.add_argument("-n", "--batch-size", type=int, help="한 묶음의 필라멘트 수")
        m.add_argument("-k", "--batches", type=int, default=1, help="묶음 수")
        if name == "run":
            m.add_argument("--loop", action="store_true", help="계속 반복")
            m.add_argument("--interval", type=int, default=600, help="반복 간격(초)")
            m.add_argument("--catalog-every", type=float, default=24, help="목록 갱신 주기(시간)")
    e = sub.add_parser("export", help="CSV/JSON/mixcolor/HTML 내보내기")
    e.add_argument("--mixcolor-all", action="store_true", help="TD 없는 필라멘트도 mixcolor 파일에 넣기")
    sub.add_parser("status", help="진행 상황")
    cs = sub.add_parser("check-store", help="Shopify 상점을 쓸 수 있는지 확인")
    cs.add_argument("url", help="상점 주소, 예: https://kr.store.bambulab.com")
    args = p.parse_args(argv)
    cfg, fetcher, con = _setup(args)
    try:
        {"catalog": cmd_catalog, "market": cmd_market, "run": cmd_run,
         "export": cmd_export, "status": cmd_status, "check-store": cmd_check_store}[args.cmd](cfg, fetcher, con, args)
    except KeyboardInterrupt:
        print("\n멈췄습니다. 다음 실행 때 이어서 합니다.")
    finally:
        con.close()
    return 0
