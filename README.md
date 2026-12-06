# MileCheck

Should I buy these running shoes now? MileCheck reads your shoe mileage from Strava, checks merchants and promo codes through the Axioms and SimplyCodes MCP servers, reads the price off the store's own page, and answers **BUY NOW**, **WAIT** or **UNVERIFIED** with the evidence next to it.

It will tell you to keep your money if your shoes have miles left.

Built for the Holiday Shopping MCP Hackathon (Axioms.ai x Product.ai x SimplyCodes), December 6, 2026.

## What you see

- **Your shoes**: name, miles, a bar toward the retirement range, projected date.
- **Merchants, ranked**: each with chips showing what was verified about it.
- **Deal**: the rate, the proof capsule from SimplyCodes, and a reveal link.
- **Live price**: from the store page, with the time it was read.
- **Verdict**: the call, why, and what would change it.
- **Live call log and budget**: every tool call with latency, and which ones count toward the promo cap.
- **What we couldn't verify**: always on screen.

Every number carries a chip that says where it came from: `VERIFIED`, `GROUNDED`, `ATHLETE_DATA`, `SELF_REPORTED`, `PAGE_DATA`, `HEURISTIC` or `UNVERIFIED`. Click a chip for its source and timestamp. If a value isn't in the event stream, the UI prints "not verified". It never fills one in.

## Run it

```
python3 -m venv .venv && source .venv/bin/activate
pip install httpx pyyaml fastapi uvicorn pytest
python -m pytest -q tests
```

UI on synthetic data (no keys needed):

```
python -m uvicorn mock.server:app --port 8000
# open http://localhost:8000
```

The badge reads `MOCK` and every merchant is a made-up `.example` domain. Add `&scenario=degraded` to see the error banners.

Live run (needs keys, see below). Ash to confirm the exact command:

```
python -m uvicorn app.server:app --port 8000
```

## Keys and secrets

Each teammate uses their own Axioms key from `console.axioms.ai`. Put it in `config.env` (or `.env`). Both are gitignored, along with `.secrets/`.

```
AXIOMS_API_KEY=your_key_here
STRAVA_CLIENT_ID=your_id
STRAVA_CLIENT_SECRET=your_secret
```

Never commit, print or paste a key.

## Strava

Authorize once, on your own machine, for your own account:

```
python scripts/strava_auth.py
```

It opens Strava in your browser, listens on `localhost:8765`, and saves tokens to `.secrets/strava_tokens.json`. In your Strava API app settings, set the Authorization Callback Domain to `localhost`.

What we do with the data:

- Read only the signed-in athlete's gear and last 4 weeks of runs.
- Show it only to that athlete, on their screen.
- Keep it in a 15-minute local cache and nowhere else.
- Never send it to an AI model, and never combine it across athletes.

No Strava? Use "Enter shoe + miles manually". Those numbers are labeled `SELF_REPORTED`.

## Layout

| Path | What it is |
|---|---|
| `app/server.py`, `planner.py`, `verdict.py`, `mcp_client.py`, `budget.py` | Router, MCP calls, call budget, verdict rules |
| `app/price/jsonld.py` | `get_live_price(url)`: price from the page's JSON-LD, or `ok=False` |
| `app/need/` | `get_need("strava" or "manual")` and `projected_date(...)` |
| `scripts/strava_auth.py` | One-time local Strava OAuth |
| `web/` | The page (vanilla JS, EventSource) |
| `mock/` | Synthetic stream and server for UI work. Never used in the demo |
| `config/hero.yaml` | Demo shoe and its 3 retailer URLs |
| `tests/` | pytest, with saved store-page fixtures |
| `DEMO.md`, `QA.md` | Demo script, break-glass plan, judge questions |

## Honest limits

- The price reader does one plain GET and reads JSON-LD. Stores that block that (REI, Dick's, Running Warehouse and Road Runner Sports did today) come back as "price unavailable".
- We show the page price and the verified code side by side. We don't compute a final price we can't check.
- The retirement range is a rule of thumb and is labeled `HEURISTIC`.
