"""Parser tests. HTML under tests/fixtures/html is a saved snapshot (FIXTURE), not live data.
Inline HTML in this file is SYNTHETIC and exists only to exercise JSON-LD shapes."""
import asyncio
from pathlib import Path

import httpx
import yaml

from app.price.jsonld import get_live_price, merchant_domain, parse_price

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures" / "html"
HERO = yaml.safe_load((ROOT / "config" / "hero.yaml").read_text())
URLS = {r["domain"]: r["product_url"] for r in HERO["retailers"]}


def page(name):
    return (FIX / name).read_text(encoding="utf-8")


def ld(body):
    return f'<html><head><script type="application/ld+json">{body}</script></head></html>'


def test_hero_yaml_shape():
    assert HERO["shoe_model"]
    assert len(HERO["retailers"]) == 3
    for r in HERO["retailers"]:
        assert merchant_domain(r["product_url"]) == r["domain"]


def test_zappos_single_offer_string_price():
    p = parse_price(page("zappos_ghost18.html"), URLS["zappos.com"])
    assert p.ok and p.price == 149.95 and p.currency == "USD"
    assert p.availability == "InStock" and p.merchant_domain == "zappos.com" and p.as_of


def test_fleetfeet_aggregate_offer_uses_low_price():
    p = parse_price(page("fleetfeet_ghost18.html"), URLS["fleetfeet.com"])
    assert p.ok and p.price == 150.0 and p.currency == "USD" and p.availability == "InStock"


def test_footlocker_product_group_variants():
    p = parse_price(page("footlocker_ghost18.html"), URLS["footlocker.com"])
    assert p.ok and p.price == 150.0 and p.currency == "USD"


def test_page_without_jsonld_is_not_ok():
    p = parse_price(page("dsw_no_jsonld.html"), "https://www.dsw.com/product/x/596785")
    assert not p.ok and p.price is None and p.currency is None and p.error.startswith("no_jsonld")


def test_graph_wrapper():
    html = ld('{"@context":"https://schema.org","@graph":[{"@type":"WebSite","name":"x"},'
              '{"@type":"Product","name":"Synthetic Shoe","offers":{"@type":"Offer","price":"129.99",'
              '"priceCurrency":"usd","availability":"http://schema.org/OutOfStock"}}]}')
    p = parse_price(html, "https://shop.example.com/p/1")
    assert p.ok and p.price == 129.99 and p.currency == "USD" and p.availability == "OutOfStock"
    assert p.merchant_domain == "shop.example.com"


def test_offer_list_prefers_lowest_in_stock():
    html = ld('{"@type":"Product","offers":[{"@type":"Offer","price":90,"priceCurrency":"USD",'
              '"availability":"https://schema.org/OutOfStock"},{"@type":"Offer","price":110,'
              '"priceCurrency":"USD","availability":"https://schema.org/InStock"},{"@type":"Offer",'
              '"price":120,"priceCurrency":"USD","availability":"https://schema.org/InStock"}]}')
    p = parse_price(html, "https://example.com/p")
    assert p.ok and p.price == 110.0 and p.availability == "InStock"


def test_variant_matching_product_url_wins_over_cheaper_variant():
    html = ld('{"@type":"ProductGroup","hasVariant":[{"@type":"Product","sku":"AAA111","offers":'
              '{"@type":"Offer","price":80,"priceCurrency":"USD","url":"https://example.com/p/AAA111.html"}},'
              '{"@type":"Product","sku":"BBB222","offers":{"@type":"Offer","price":140,"priceCurrency":"USD",'
              '"url":"https://example.com/p/BBB222.html"}}]}')
    assert parse_price(html, "https://example.com/p/BBB222.html").price == 140.0
    assert parse_price(html, "https://example.com/p/other").price == 80.0


def test_aggregate_offer_nested_and_price_specification():
    html = ld('[{"@type":["Product"],"offers":{"@type":"AggregateOffer","offers":[{"@type":"Offer",'
              '"priceSpecification":{"@type":"PriceSpecification","price":"1,099.50","priceCurrency":"USD"}}]}}]')
    p = parse_price(html, "https://example.com/p")
    assert p.ok and p.price == 1099.5 and p.currency == "USD" and p.availability is None


def test_missing_or_bad_price_is_not_ok():
    for body in ('{"@type":"Product","name":"No offers"}',
                 '{"@type":"Product","offers":{"@type":"Offer","price":"Call for price"}}',
                 '{"@type":"Product","offers":{"@type":"Offer","price":0}}',
                 '{"@type":"Product","offers":{"@type":"AggregateOffer","offerCount":3}}'):
        p = parse_price(ld(body), "https://example.com/p")
        assert not p.ok and p.price is None and p.error.startswith("no_price"), body
    p = parse_price(ld('{"@type":"Organization","name":"x"}'), "https://example.com/p")
    assert not p.ok and p.error.startswith("no_product")
    p = parse_price(ld('{broken json'), "https://example.com/p")
    assert not p.ok and p.error.startswith("no_jsonld")
    assert not parse_price("", "https://example.com/p").ok


def _run(handler, url="https://www.zappos.com/p/x"):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await get_live_price(url, client=c)
    return asyncio.run(go())


def test_get_live_price_ok_sends_browser_user_agent():
    seen = {}

    def handler(req):
        seen["ua"] = req.headers["user-agent"]
        return httpx.Response(200, text=page("zappos_ghost18.html"))

    p = _run(handler)
    assert p.ok and p.price == 149.95 and "Mozilla/5.0" in seen["ua"]


def test_get_live_price_failures_are_honest():
    p = _run(lambda req: httpx.Response(403, text="blocked"))
    assert not p.ok and p.price is None and p.error.startswith("http_403")

    def boom(req):
        raise httpx.ReadTimeout("slow", request=req)

    p = _run(boom)
    assert not p.ok and p.error.startswith("timeout")
    p = asyncio.run(get_live_price("not a url"))
    assert not p.ok and p.error.startswith("bad_url")
