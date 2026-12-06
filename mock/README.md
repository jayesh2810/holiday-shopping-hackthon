# mock/ (SYNTHETIC, never used in the demo)

`python -m uvicorn mock.server:app --port 8000`, then open http://localhost:8000 (redirects to `?mock=1`).

- `mock_run.jsonl`: happy path ending in WAIT. `mock_degraded.jsonl`: every banner plus UNVERIFIED (`?mock=1&scenario=degraded`).
- Every merchant, price, code and mileage in these files is made up (`*.example` domains). The UI shows a MOCK badge whenever this server is the source.
- Each line is `{"delay_ms": n, "event": {...}}`; the server sends `event` as an SSE `data:` line with a `type` field.
