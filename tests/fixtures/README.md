# Test fixtures

`html/` holds store pages saved with curl on 2026-12-06 (PT), trimmed to `<title>` plus the original JSON-LD script blocks (kept byte-for-byte; everything else removed). They are FIXTURES for parser tests only:
prices in them are a snapshot and must never be shown as a live price.

| File | Source URL | JSON-LD shape |
|---|---|---|
| zappos_ghost18.html | see config/hero.yaml | Product -> Offer |
| fleetfeet_ghost18.html | see config/hero.yaml | Product -> AggregateOffer |
| footlocker_ghost18.html | see config/hero.yaml | ProductGroup -> hasVariant -> Offer |
| dsw_no_jsonld.html | https://www.dsw.com/product/brooks-ghost-17-running-shoe---mens/596785 | none (expects ok=False) |
