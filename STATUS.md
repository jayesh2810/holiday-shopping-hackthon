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
- T3 DONE: scripts/strava_auth.py (localhost:8765, scopes read,activity:read_all,profile:read_all, tokens to .secrets/strava_tokens.json, reads config.env; NOT run by session B), app/need/strava.py (refresh, 429 handling, 15-min cache in .secrets/), app/need/need.py (get_need, projected_date; imports app.models.NeedProfile if present). 25 tests pass on synthetic payloads. Never run against a real account by me.
- NEXT: T4 DEMO.md, QA.md, README.md, break-glass, UI polish.
- REQUEST (Ash): (1) run `python scripts/strava_auth.py` yourself; set the Strava app's Authorization Callback Domain to `localhost`. (2) miles_per_week_4w counts only runs logged on the chosen shoe (gear_id match). (3) get_need never raises; on failure ok=False and error starts with strava_not_authorized / strava_rate_limited / strava_unavailable / no_shoes / shoe_not_found: emit the strava_unavailable banner from that. (4) contract.md still not on main.
- T4 DONE (first pass): DEMO.md (2:30 script, click order, break-glass table), QA.md (10 questions), README.md. UI polish so far: sticky header with verdict pill, sticky call log, link guards.
- NEXT: align web/app.js to docs/contract.md when it lands; then a live end-to-end pass against Ash's server.
- REQUEST (Ash): (1) QA.md answers 1, 2, 4, 6 describe your code: confirm or correct. (2) Confirm the live run command in README.md. (3) After the last good LIVE run, save 4 backup screenshots to docs/backup/. (4) docs/contract.md still not on main.
