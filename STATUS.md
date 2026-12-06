# STATUS

## Session B (Jay)
- T0 DONE: hero = Brooks Ghost 18 (Men's) at zappos.com, fleetfeet.com, footlocker.com. config/hero.yaml + tests/fixtures/html/ committed. All 3 return 200 to plain httpx-style GET with a browser UA and expose JSON-LD prices. Blocked for plain GET (do not use): rei, roadrunnersports, runningwarehouse, dickssportinggoods, brooksrunning.
- NEXT: T1 app/price/jsonld.py + tests.
- REQUEST: none. Note: I added config.env and .secrets/ to .gitignore.
- T1 DONE: app/price/jsonld.py (get_live_price, parse_price, PagePrice; imports app.models.PagePrice if it exists, else a local dataclass with the same fields; as_of is an ISO-8601 UTC string). 12 tests pass; live check 13:18 PT returned ok=True for all 3 hero URLs. Run tests with `python -m pytest -q tests` from repo root.
- NEXT: T2 web/ + mock/ (built to the brief until docs/contract.md lands).
- REQUEST (Ash): deps I need in requirements: httpx, pyyaml, fastapi, uvicorn, pytest. docs/contract.md not on main yet as of 13:19 PT.
- T2 DONE: web/index.html + web/app.js (EventSource UI), mock/server.py + mock/mock_run.jsonl + mock/mock_degraded.jsonl (SYNTHETIC). Run: `python -m uvicorn mock.server:app --port 8000`. Checked in real Chrome at projector size. UI event shapes are my reading of the brief; see mock/mock_run.jsonl for the exact fields the UI reads (it also accepts SSE named events and {type,data} envelopes).
- NEXT: T3 Strava module. Will re-align web/app.js to docs/contract.md the moment it lands.
- REQUEST (Ash): (1) docs/contract.md still not on main at 13:27 PT. (2) Your server should serve web/ at / and expose GET /api/hero (hero.yaml as JSON; UI falls back to web/hero.json), GET /api/run?product_url=&source=strava|manual&shoe=&miles= (SSE), POST /api/outcome {run_id, merchant_domain, code_id, outcome: worked|failed} -> {message}. run_started must carry mode LIVE or REPLAY, or the badge shows MODE UNKNOWN.
