# 필라멘트 정보 수집기 (fcollect)

국내에서 살 수 있거나 들여올 수 있는 3D 프린터 필라멘트 중 **C/M/Y/K/W/R/G/B** 색의
**TD 값, HEX 코드, 물성, 가격, 구입처, 국내 재고**를 n개 단위로 반복 수집합니다.
Python 3.11 이상 표준 라이브러리만 씁니다(설치할 패키지 없음).

## 빠른 시작 (Windows)

명령 프롬프트(cmd)에서는 `run.bat ...`, **PowerShell 에서는 `.\run.bat ...`** 처럼 앞에 `.\` 를 붙입니다.
PowerShell 은 보안 때문에 현재 폴더의 프로그램을 이름만으로는 실행하지 않기 때문입니다.

```bat
copy config.example.toml config.toml
run.bat catalog          :: TD/HEX 목록 만들기 (처음 한 번, 이후 하루 1번이면 충분)
run.bat market -n 20     :: 20개만 시장 조사
run.bat export           :: out\ 에 결과 파일 만들기
run.bat run -n 20 --loop :: 위 과정을 10분 간격으로 계속 반복
run.bat status           :: 진행 상황
```

멈췄다가 다시 실행해도 이어서 합니다. 이미 조사한 필라멘트는 `recheck_hours`(기본 72시간)가
지나야 다시 조사합니다.

## 데이터 출처와 신뢰도

| 항목 | 출처 | 비고 |
|---|---|---|
| TD, HEX, 물성 | [Open Filament Database](https://github.com/SimplyPrint/open-filament-database) (MIT) | 1.6만 색상, TD 는 일부(약 340개). 제조사 공개값 위주 |
| TD, HEX | [Polymaker 공식 위키 HEX·TD 표](https://wiki.polymaker.com/polymaker-products/more-about-our-products/hex-codes-and-transmission-distances) | Panchroma·PolyTerra·PolyLite 등 약 1,000색, 제조사 공식값 |
| TD, HEX | [Polymaker 공식 위키 HEX·TD 표](https://wiki.polymaker.com/polymaker-products/more-about-our-products/hex-codes-and-transmission-distances) | Panchroma·PolyTerra·PolyLite 등 약 1,000색, 제조사 공식값 |
| TD, HEX | [filamentcolors.xyz API](https://filamentcolors.xyz) (CC BY 4.0) | TD 있는 스와치 약 730개, 커뮤니티 측정값 |
| TD, HEX | `data/manual_td.csv` | 직접 입력(제조사 표, HueForge, TD-1 측정). 가장 우선 |
| 가격, 재고 (직구) | 해외 Shopify 공식몰: QIDI, SUNLU, Elegoo(미국), Polymaker(미국) | 외화 가격을 `[fx]` 환율로 원화 환산 → "해외 직구만 재고있음" |
| 가격, 재고 (국내) | 국내 Shopify 공식몰 | Bambu Lab 한국몰은 상품 목록을 꺼 두어 현재 못 읽음. 국내 판매처는 아직 비어 있음 |
| (종료) | 네이버 쇼핑 검색 API | 2026-07-31 종료. 코드만 남겨 두고 기본으로 꺼 둠 |

TD 값이 여러 출처에 있으면 `manual > polymaker_wiki > ofd > filamentcolors` 순으로 고르고, 전부 `td_values` 에 남깁니다.

HueForge 앱 안의 필라멘트 라이브러리는 공개 다운로드가 없어서 자동 수집하지 않습니다.
필요한 값은 `manual_td.csv` 에 적어 주세요.

## 추정값 표시

- `color_class`: HEX 를 색상 구간으로 자동 분류한 값(주황·보라·회색은 제외). `color_conf` 가 신뢰도.
- `domestic_stock`: `판매중(추정)` 은 네이버 검색에 나온다는 뜻이며 실제 재고는 상품 페이지에서 확인 필요.
- `kind_guess`: TD 가 1.5 초과면 `trans`(반투명), 아니면 `opaque` 로 추정.
- `korea_brands`(config): 국내에서 흔히 팔리는 브랜드 추정 목록. 조사 순서만 바꿉니다.

## 출력 (`out/`)

- `filaments.csv` — 엑셀용(UTF-8 BOM). 필라멘트당 한 줄, 최저가와 판매처.
- `filaments.json` — 판매처 목록(`offers`)과 물성(`props`)까지 모두.
- `mixcolor_filaments.json` — mixcolor 필라멘트 형식(schema 2) 묶음. mixcolor 의 가져오기로 바로 넣을 수 있습니다.
  TD 있는 필라멘트만 넣으며 `export --mixcolor-all` 이면 전부 넣습니다.
- `viewer.html` — 색 분류·소재·TD·가격·재고로 거르고 정렬하는 탐색기(TD × kg당 가격 산점도 + 표). 인터넷 없이 열립니다.

## 수집 예절

- 모든 웹 페이지 요청 전에 robots.txt 를 확인하고, 막혀 있으면 받지 않습니다.
- 같은 사이트에 1.5초 이상 간격, 12시간 디스크 캐시, 429/5xx 는 점점 늦춰 재시도.
- 쿠팡·11번가 등은 공식 API 가 제휴 승인제이거나 robots/약관상 수집이 막혀 있어 넣지 않았습니다.

## 판매처(상점) 늘리기

Shopify 로 만든 상점은 공개 상품 목록(`/products.json`)에 가격과 재고가 들어 있어 따로 키 없이 읽을 수 있습니다.

```bat
run.bat check-store https://store.sunlu.com
```

robots.txt 허용 여부, 필라멘트 상품 수, 가격 예시를 보여 줍니다. 쓸 수 있으면 `config.toml` 에
`[[shopify]]` 블록을 넣고(`domestic`, `currency`, `brand` 설정) `enabled = true` 로 바꾸세요.
`config.example.toml` 에 해외 공식몰 후보 몇 곳이 꺼진 채로 들어 있습니다.

네이버 쇼핑 검색 API 는 2026-07-31 에 종료되어 쓸 수 없습니다.

## 테스트

```
python -m pytest tests
```
