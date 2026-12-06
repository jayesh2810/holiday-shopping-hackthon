"""Live price from a store page's JSON-LD (schema.org Product / Offer).

Rules:
- Only prices the page itself publishes in JSON-LD are returned. Nothing is guessed,
  scraped from visible text, or filled in from a default.
- If no usable price is found, the result is ok=False with a reason.
- No JS rendering: one plain GET with a browser User-Agent and a 10 s timeout.

Selection rule when a page lists several offers (documented so the UI can explain it):
1. ProductGroup: use the variant whose offer URL or SKU matches the product URL; otherwise the
   lowest-priced variant.
2. AggregateOffer: lowPrice.
3. A list of Offers: the lowest in-stock price, or the lowest price if none is marked in stock.
"""
from __future__ import annotations

import html as html_lib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterator, Optional
from urllib.parse import urlparse

import httpx

try:  # Session A's models are the source of truth once they exist.
    from app.models import PagePrice  # type: ignore
except Exception:  # pragma: no cover - fallback until app/models.py lands

    @dataclass
    class PagePrice:  # type: ignore[no-redef]
        merchant_domain: str
        product_url: str
        price: Optional[float]
        currency: Optional[str]
        availability: Optional[str]
        as_of: str
        ok: bool
        error: Optional[str] = None


USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
TIMEOUT_S = 10.0
HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

_LD_RE = re.compile(
    r"<script[^>]*type\s*=\s*[\"']?application/ld\+json[\"']?[^>]*>(.*?)</script>",
    re.S | re.I,
)
_PRODUCT_TYPES = {"product", "productgroup", "productmodel", "individualproduct"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def merchant_domain(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _types(node: dict) -> set[str]:
    t = node.get("@type")
    if isinstance(t, str):
        t = [t]
    if not isinstance(t, list):
        return set()
    return {str(x).rsplit("/", 1)[-1].lower() for x in t}


def _as_list(v: Any) -> list:
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def extract_jsonld(html: str) -> list[Any]:
    """Return every JSON-LD block on the page that parses. Broken blocks are skipped."""
    out = []
    for m in _LD_RE.finditer(html):
        raw = m.group(1).strip()
        raw = re.sub(r"^\s*(<!--|//\s*<!\[CDATA\[|<!\[CDATA\[)", "", raw)
        raw = re.sub(r"(-->|//\s*\]\]>|\]\]>)\s*$", "", raw).strip()
        if not raw:
            continue
        for candidate in (raw, html_lib.unescape(raw)):
            try:
                out.append(json.loads(candidate, strict=False))
                break
            except ValueError:
                continue
    return out


def _walk(node: Any, depth: int = 0) -> Iterator[dict]:
    """Yield every dict in the JSON-LD tree (handles lists, @graph, mainEntity, nesting)."""
    if depth > 12:
        return
    if isinstance(node, list):
        for item in node:
            yield from _walk(item, depth + 1)
    elif isinstance(node, dict):
        yield node
        for key, value in node.items():
            if key in ("offers", "hasVariant"):
                continue  # handled explicitly per product
            if isinstance(value, (dict, list)):
                yield from _walk(value, depth + 1)


def _to_price(v: Any) -> Optional[float]:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        p = float(v)
    elif isinstance(v, str):
        s = v.strip().replace(",", "")
        m = re.fullmatch(r"[^\d.\-]{0,4}\s*(\d+(?:\.\d+)?)\s*[A-Za-z]{0,3}", s)
        if not m:
            return None
        p = float(m.group(1))
    else:
        return None
    return p if 0 < p < 1_000_000 else None


def _availability(v: Any) -> Optional[str]:
    if isinstance(v, list) and v:
        v = v[0]
    if isinstance(v, dict):
        v = v.get("@id") or v.get("name")
    if not isinstance(v, str) or not v.strip():
        return None
    return v.strip().rsplit("/", 1)[-1]


def _spec_price(offer: dict) -> tuple[Optional[float], Optional[str]]:
    for spec in _as_list(offer.get("priceSpecification")):
        if isinstance(spec, dict):
            p = _to_price(spec.get("price"))
            if p is not None:
                return p, spec.get("priceCurrency")
    return None, None


def _offer_candidates(offers: Any) -> list[dict]:
    """Flatten an offers value into [{price, currency, availability, url, sku}]."""
    found: list[dict] = []
    for offer in _as_list(offers):
        if not isinstance(offer, dict):
            continue
        types = _types(offer)
        currency = offer.get("priceCurrency")
        avail = _availability(offer.get("availability"))
        if "aggregateoffer" in types:
            price = _to_price(offer.get("lowPrice"))
            if price is None:
                price = _to_price(offer.get("price"))
            if price is None:
                nested = _offer_candidates(offer.get("offers"))
                if nested:
                    found.extend(nested)
                    continue
        else:
            price = _to_price(offer.get("price"))
            if price is None:
                price, spec_cur = _spec_price(offer)
                currency = currency or spec_cur
        if price is None:
            continue
        found.append(
            {
                "price": price,
                "currency": currency.strip().upper() if isinstance(currency, str) and currency.strip() else None,
                "availability": avail,
                "url": offer.get("url") if isinstance(offer.get("url"), str) else None,
                "sku": str(offer.get("sku")) if offer.get("sku") else None,
            }
        )
    return found


def _in_stock(c: dict) -> bool:
    return (c.get("availability") or "").lower() in ("instock", "limitedavailability", "onlineonly", "instoreonly")


def _pick(cands: list[dict]) -> Optional[dict]:
    if not cands:
        return None
    pool = [c for c in cands if _in_stock(c)] or cands
    return min(pool, key=lambda c: c["price"])


def _matches_url(c: dict, product_url: str) -> bool:
    target = urlparse(product_url)
    path = target.path.rstrip("/").lower()
    if c.get("url"):
        u = urlparse(c["url"])
        if u.path.rstrip("/").lower() == path and path:
            return True
    sku = (c.get("sku") or "").lower()
    return bool(sku) and len(sku) >= 4 and sku in product_url.lower()


def _product_candidates(product: dict) -> list[dict]:
    cands = _offer_candidates(product.get("offers"))
    for variant in _as_list(product.get("hasVariant")):
        if not isinstance(variant, dict):
            continue
        for c in _offer_candidates(variant.get("offers")):
            c["sku"] = c["sku"] or (str(variant.get("sku")) if variant.get("sku") else None)
            c["url"] = c["url"] or (variant.get("url") if isinstance(variant.get("url"), str) else None)
            cands.append(c)
    return cands


def parse_price(html: str, product_url: str, as_of: Optional[str] = None) -> PagePrice:
    """Pure parser: HTML in, PagePrice out. Never raises, never invents a price."""
    as_of = as_of or _now()
    domain = merchant_domain(product_url)

    def fail(reason: str) -> PagePrice:
        return PagePrice(merchant_domain=domain, product_url=product_url, price=None, currency=None,
                         availability=None, as_of=as_of, ok=False, error=reason)

    blocks = extract_jsonld(html or "")
    if not blocks:
        return fail("no_jsonld: page has no parseable JSON-LD")

    products = [n for b in blocks for n in _walk(b) if _types(n) & _PRODUCT_TYPES]
    if not products:
        return fail("no_product: JSON-LD has no Product")

    cands: list[dict] = []
    for product in products:
        cands.extend(_product_candidates(product))
    if not cands:
        return fail("no_price: Product JSON-LD has no offer price")

    exact = [c for c in cands if _matches_url(c, product_url)]
    chosen = _pick(exact) or _pick(cands)
    assert chosen is not None
    return PagePrice(merchant_domain=domain, product_url=product_url, price=round(chosen["price"], 2),
                     currency=chosen["currency"], availability=chosen["availability"], as_of=as_of,
                     ok=True, error=None)


async def get_live_price(product_url: str, client: Optional[httpx.AsyncClient] = None) -> PagePrice:
    """Fetch the store page and read its JSON-LD price. ok=False (with a reason) on any failure."""
    as_of = _now()
    domain = merchant_domain(product_url)

    def fail(reason: str) -> PagePrice:
        return PagePrice(merchant_domain=domain, product_url=product_url, price=None, currency=None,
                         availability=None, as_of=as_of, ok=False, error=reason)

    if urlparse(product_url).scheme not in ("http", "https") or not domain:
        return fail("bad_url: expected an http(s) product URL")

    own = client is None
    client = client or httpx.AsyncClient(timeout=TIMEOUT_S, follow_redirects=True, headers=HEADERS)
    try:
        resp = await client.get(product_url, headers=HEADERS, timeout=TIMEOUT_S, follow_redirects=True)
    except httpx.TimeoutException:
        return fail(f"timeout: no response within {TIMEOUT_S:.0f}s")
    except httpx.HTTPError as exc:
        return fail(f"fetch_failed: {type(exc).__name__}")
    finally:
        if own:
            await client.aclose()

    if resp.status_code != 200:
        return fail(f"http_{resp.status_code}: store page did not return 200")
    return parse_price(resp.text, product_url, as_of=as_of)
