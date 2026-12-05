import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fcollect import catalog, colors, config, db, export, matching  # noqa: E402
from fcollect.market import naver, runner, shopify  # noqa: E402
from fcollect.sources import filamentcolors, ofd  # noqa: E402


@pytest.mark.parametrize("hex_,name,want", [
    ("#000000", "Black", "K"), ("#F2F2EE", "White", "W"), ("#0098D8", "Cyan", "C"),
    ("#D6007E", "Magenta", "M"), ("#F5D000", "Yellow", "Y"), ("#D52B1E", "Red", "R"),
    ("#2E9E44", "Green", "G"), ("#1F4FB4", "Blue", "B"), ("#FF8000", "Orange", None),
    ("#808080", "Gray", None), ("#00B5C0", "Teal", "C"),
])
def test_classify(hex_, name, want):
    assert colors.classify(hex_, name)[0] == want


def test_match_score():
    s = matching.score("<b>뱀부랩</b> PLA Basic 1kg 필라멘트 블랙 Black", "Bambu Lab", "PLA", "Black", "PLA Basic")
    assert s >= 0.9
    assert matching.score("eSUN PLA+ 블랙", "Bambu Lab", "PLA", "Black") == 0.0
    assert matching.score("Bambu Lab PETG 블랙", "Bambu Lab", "PLA", "Black") < 0.6
    assert matching.parse_weight_g("PLA 1kg") == 1000
    assert matching.parse_weight_g("PLA 250g x 4") == 250


class FakeFetcher:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def get_json(self, url, **kw):
        self.calls.append(url)
        for key, val in self.responses.items():
            if key in url:
                return val
        raise AssertionError(url)


def _cfg(tmp_path):
    cfg = config.load(str(ROOT / "config.example.toml"))
    cfg["naver"].update(enabled=True, client_id="x", client_secret="y")
    cfg["shopify"] = [{"name": "공식몰", "base_url": "https://shop.example", "brand": "Bambu Lab"}]
    return cfg


def _seed(con, cfg):
    m = catalog.Merger()
    m.add({"brand": "Bambu Lab", "material": "PLA", "product": "PLA Basic", "color_name": "Cyan",
           "hex": "#0086D6", "td": None, "props": {}, "links": [], "source": "ofd"})
    m.add(filamentcolors.parse({"manufacturer": {"name": "Bambu Lab"}, "color_name": "Cyan",
                                "filament_type": {"name": "PLA Basic"}, "hex_color": "0088D4", "td": 4.2,
                                "td_range": [4.2, 4.2], "id": 9}), fuzzy=True)
    for it in m.items.values():
        db.upsert_filament(con, catalog.finalize(it, cfg))
    con.commit()


def test_pipeline(tmp_path):
    cfg = _cfg(tmp_path)
    con = db.connect(tmp_path / "t.db")
    _seed(con, cfg)
    rows = con.execute("SELECT * FROM filaments").fetchall()
    assert len(rows) == 1 and rows[0]["td"] == 4.2 and rows[0]["td_source"] == "filamentcolors"
    fake = FakeFetcher({
        "openapi.naver.com": {"items": [
            {"title": "<b>뱀부랩</b> PLA Basic 시안 Cyan 1kg", "link": "https://smartstore.example/1",
             "lprice": "29000", "mallName": "가게A", "category1": "디지털/가전", "category2": "3D프린터",
             "category3": "3D프린터 소모품", "category4": "필라멘트"},
            {"title": "eSUN PLA+ Cyan", "link": "https://x", "lprice": "15000", "mallName": "B",
             "category4": "필라멘트"}]},
        "products.json": {"products": [{"title": "PLA Basic", "handle": "pla-basic", "variants": [
            {"id": 1, "title": "Cyan (10603) / 1 kg", "price": "27900", "available": True},
            {"id": 2, "title": "Black (10101) / 1 kg", "price": "27900", "available": False}]}]},
    })
    st = runner.run_batch(cfg, fake, con, 5, log=lambda *a: None)
    assert st["processed"] == 1
    out = export.summarize(con)[0]
    assert out["min_price_krw"] == 27900 and out["stock_code"] == "in_stock"
    assert out["offer_count"] == 2
    st2 = export.write_all(con, tmp_path / "out")
    assert st2["mixcolor"] == 1
    assert (tmp_path / "out" / "viewer.html").read_text(encoding="utf-8").count("필라멘트 탐색기") >= 1
    # 두 번째 실행: 이미 조사한 것은 다시 고르지 않는다
    assert runner.pick_batch(con, cfg, 5) == []


def test_mixcolor_compat(tmp_path):
    """mixcolor 저장소가 옆에 있으면 실제 검증기로 확인한다(없으면 건너뜀)."""
    mix = Path("/home/claude/connect-test-velsa")
    if not mix.exists():
        pytest.skip("mixcolor 없음")
    sys.path.insert(0, str(mix))
    from mixcolor import models
    cfg = _cfg(tmp_path)
    con = db.connect(tmp_path / "t.db")
    _seed(con, cfg)
    for row in export.summarize(con):
        d = export.to_mixcolor(row)
        obj = models.from_dict("filament", d)
        assert obj.id == d["id"] and not obj.id[-1].isdigit()


def test_ofd_fixture(tmp_path):
    base = tmp_path / "ofd"
    v = base / "data/acme/PLA/basic/sky_cyan"
    v.mkdir(parents=True)
    (base / "data/acme/brand.json").write_text(json.dumps({"name": "ACME"}))
    (base / "data/acme/PLA/basic/filament.json").write_text(json.dumps({"name": "Basic", "density": 1.24}))
    (v / "variant.json").write_text(json.dumps({"name": "Sky Cyan", "color_hex": "#00A0E0", "transmission_distance": 3.5}))
    (v / "sizes.json").write_text(json.dumps([{"diameter": 1.75, "filament_weight": 1000,
                                               "purchase_links": [{"store_id": "kr", "url": "https://kr.example/p"}]}]))
    (base / "stores/kr").mkdir(parents=True)
    (base / "stores/kr/store.json").write_text(json.dumps({"id": "kr", "name": "KR shop", "ships_to": ["KR"]}))
    recs = list(ofd.records(ofd._Tree.from_dir(base)))
    assert recs[0]["td"] == 3.5 and recs[0]["ships_to_kr"] and recs[0]["props"]["density"] == 1.24


def test_overseas_store_fx(tmp_path):
    item = {"brand": "SUNLU", "material": "PLA", "product": "PLA", "color_name": "Black"}
    fake = FakeFetcher({"products.json": {"products": [{"title": "SUNLU PLA Filament 1kg", "handle": "pla",
                        "variants": [{"id": 3, "title": "Black", "price": "19.99", "available": True}]}]}})
    st = shopify.StoreCatalog({"name": "SUNLU", "base_url": "https://s.example", "brand": "SUNLU",
                               "domestic": False, "currency": "USD"}, fake, {"USD": 1450})
    o = st.offers_for(item)[0]
    assert o["price_krw"] == round(19.99 * 1450) and o["stock"] == "overseas_in_stock"
    assert o["price_per_kg"] == o["price_krw"]


def test_naver_401_stops(tmp_path):
    cfg = _cfg(tmp_path)
    cfg["shopify"] = []
    con = db.connect(tmp_path / "t.db")
    _seed(con, cfg)
    m = catalog.Merger()
    m.add({"brand": "Bambu Lab", "material": "PLA", "product": "PLA Basic", "color_name": "Red",
           "hex": "#D52B1E", "td": None, "props": {}, "links": [], "source": "ofd"})
    for it in m.items.values():
        db.upsert_filament(con, catalog.finalize(it, cfg))
    con.commit()

    class F401:
        calls = 0
        def get_json(self, url, **kw):
            F401.calls += 1
            raise Exception("HTTP 401: " + url)
    runner.run_batch(cfg, F401(), con, 5, log=lambda *a: None)
    assert F401.calls == 1


def test_shopify_real_shapes():
    prods = [
        {"title": "Panchroma™ Matte PLA", "handle": "pm", "vendor": "Polymaker", "product_type": "Panchroma Filament",
         "options": [{"name": "Color"}, {"name": "Type"}, {"name": "Net Weight"}],
         "variants": [{"id": 1, "title": "Matte Charcoal Black / Spool / 1kg", "option1": "Matte Charcoal Black",
                       "option2": "Spool", "option3": "1kg", "price": "18.99", "available": True},
                      {"id": 2, "title": "Matte Charcoal Black / Spool / 3kg", "option1": "Matte Charcoal Black",
                       "option2": "Spool", "option3": "3kg", "price": "55.99", "available": True}]},
        {"title": "Polymaker™ HT-PLA Pro", "handle": "ht", "vendor": "Polymaker", "product_type": "Polymaker Filament",
         "options": [{"name": "Color"}], "variants": [{"id": 3, "title": "Black", "option1": "Black", "price": "24.99", "available": True}]},
        {"title": "Christmas Custom Filament Bundle 25 kg", "handle": "b", "vendor": "Polymaker", "product_type": "x",
         "options": [{"name": "Color 1"}], "variants": [{"id": 4, "title": "Black", "option1": "Black", "price": "1", "available": True}]},
    ]
    fake = FakeFetcher({"products.json": {"products": prods}})
    st = shopify.StoreCatalog({"name": "PM", "base_url": "https://p.example", "brands": ["Polymaker", "Panchroma"],
                               "domestic": False, "currency": "USD"}, fake, {"USD": 1000})
    o = st.offers_for({"brand": "Panchroma", "material": "PLA", "product": "Matte PLA", "color_name": "Charcoal Black", "hex": "#222222"})
    assert o and o[0]["title"].startswith("Panchroma") and {x["weight_g"] for x in o} == {1000, 3000}
    assert min(x["price_per_kg"] for x in o) == round(55990 / 3)
    # PolyLite PLA 는 HT-PLA Pro 와 맞추면 안 된다
    assert st.offers_for({"brand": "Polymaker", "material": "PLA", "product": "Polylite PLA", "color_name": "Black"}) == []
    qidi = {"title": "ASA Filament", "handle": "asa", "vendor": "Qidi Tech", "product_type": "Filament",
            "options": [{"name": "Weight"}, {"name": "Ship From"}, {"name": "Color"}],
            "variants": [{"id": 5, "title": "x", "option1": "1 kg", "option2": "CHINA", "option3": "Green HEX Code #7FC61B",
                          "price": "29.99", "available": True}]}
    st2 = shopify.StoreCatalog({"name": "Q", "base_url": "https://q.example", "brands": ["QIDI Tech"], "currency": "USD",
                                "domestic": False}, FakeFetcher({"products.json": {"products": [qidi]}}), {"USD": 1000})
    assert st2.offers_for({"brand": "QIDI Tech", "material": "ASA", "product": "ASA", "color_name": "Green", "hex": "#80C020"})
    assert not st2.offers_for({"brand": "QIDI Tech", "material": "ASA", "product": "ASA", "color_name": "Green", "hex": "#004000"})


def test_covered_brands_first(tmp_path):
    cfg = _cfg(tmp_path)
    cfg["naver"]["enabled"] = False
    cfg["shopify"] = [{"name": "Q", "base_url": "https://q", "brands": ["QIDI Tech"], "enabled": True}]
    con = db.connect(tmp_path / "t.db")
    m = catalog.Merger()
    for b in ("Anycubic", "QIDI Tech"):
        m.add({"brand": b, "material": "PLA", "product": "PLA", "color_name": "Black", "hex": "#000000",
               "td": 1.0 if b == "Anycubic" else None, "props": {}, "links": [], "source": "ofd"})
    for it in m.items.values():
        db.upsert_filament(con, catalog.finalize(it, cfg))
    assert runner.pick_batch(con, cfg, 1)[0]["brand"] == "QIDI Tech"


@pytest.mark.parametrize("hex_,name", [("#6B7A2A", "Olive Green"), ("#E0E0E0", "Light Gray"), ("#F0F0F0", "Clear"),
                                       ("#F49AC1", "Pink"), ("#204030", "Emerald Green & Black")])
def test_classify_excluded(hex_, name):
    assert colors.classify(hex_, name)[0] is None


def test_color_option_with_product_words():
    prods = [{"title": "Panchroma™ Silk PLA", "handle": "s", "vendor": "Polymaker", "product_type": "Panchroma Filament",
              "options": [{"name": "Color"}], "variants": [{"id": 1, "title": "Silk Green", "option1": "Silk Green",
                                                            "price": "20", "available": True}]}]
    st = shopify.StoreCatalog({"name": "P", "base_url": "https://p", "brands": ["Panchroma"], "currency": "USD",
                               "domestic": False}, FakeFetcher({"products.json": {"products": prods}}), {"USD": 1000})
    assert st.offers_for({"brand": "Panchroma", "material": "PLA", "product": "PLA Silk", "color_name": "Green"})
    assert not st.offers_for({"brand": "Panchroma", "material": "PLA", "product": "PLA Silk", "color_name": "Red"})
    assert colors.classify("#20A0A0", "Chameleon Teal Yellow")[0] is None
    assert colors.classify("#F0F0F0", "White To Glow Green")[0] is None


WIKI_SAMPLE = """
| SKU | Product Name | Color Name | HEX Code | TD |
| --- | --- | --- | --- | --- |
| CA02001 | Panchroma Translucent PLA | Translucent Cyan | #08ABFB | 8 |
| CA02002 | Panchroma™ Translucent PLA | Translucent Magenta | #D93B90 | 7.8 |
| CA14022 | Panchroma CoPE | Magenta | #F24574 | 3.5 |
| PA02008 | PolyLite PLA | Magenta | #E5007E | 2.1 |
| PA99999 | PolyTerra PLA | Sakura Pink | #F2A7C0 | |
"""


def test_polymaker_wiki_parse_and_merge(tmp_path):
    from fcollect.sources import polymaker_wiki
    recs = list(polymaker_wiki.parse(WIKI_SAMPLE))
    assert len(recs) == 5
    c = recs[0]
    assert (c["brand"], c["material"], c["product"], c["color_name"], c["td"]) == ("Panchroma", "PLA", "Translucent PLA", "Cyan", 8.0)
    assert recs[2]["material"] == "PET" and recs[3]["brand"] == "Polymaker" and recs[4]["td"] is None
    # OFD 의 PolyLite 브랜드 항목과 별칭으로 합쳐진다
    cfg = _cfg(tmp_path)
    m = catalog.Merger()
    m.add({"brand": "PolyLite", "material": "PLA", "product": "PLA", "color_name": "Magenta", "hex": "#E0007A",
           "td": None, "props": {}, "links": [], "source": "ofd"})
    m.add({"brand": "Panchroma", "material": "PLA", "product": "Translucent PLA", "color_name": "Cyan", "hex": "#08ABFB",
           "td": 8, "props": {}, "links": [], "source": "ofd"})
    for r in recs:
        m.add(r, fuzzy=True)
    rows = [catalog.finalize(it, cfg) for it in m.items.values()]
    rows = [r for r in rows if r]
    poly = [r for r in rows if r["brand"] == "PolyLite"][0]
    assert poly["td"] == 2.1 and poly["td_source"] == "polymaker_wiki"
    cyan = [r for r in rows if r["color_name"] == "Cyan"][0]
    assert cyan["td_values"] == {"ofd": 8, "polymaker_wiki": 8.0}
    assert sum(1 for r in rows if r["color_class"] == "M") == 3
