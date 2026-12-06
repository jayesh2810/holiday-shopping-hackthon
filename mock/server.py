"""MOCK server for UI development only. Serves web/ and replays a SYNTHETIC event stream.

    python -m uvicorn mock.server:app --port 8000     then open http://localhost:8000

Nothing here talks to Axioms, SimplyCodes, Strava or any store. It is never used in the demo.
"""
from __future__ import annotations

import asyncio
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import yaml
from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parents[1]
MOCK_DIR = ROOT / "mock"
app = FastAPI(title="MileCheck MOCK server")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _stamp(value):
    """Replace the literal "$NOW" with the replay time so timestamps look current."""
    if isinstance(value, dict):
        return {k: _stamp(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_stamp(v) for v in value]
    return _now() if value == "$NOW" else value


@app.get("/")
async def root():
    return RedirectResponse("/index.html?mock=1")


@app.get("/api/hero")
async def hero():
    return yaml.safe_load((ROOT / "config" / "hero.yaml").read_text())


@app.get("/api/run")
async def run(mock: str = "0", scenario: str = "run", speed: float = Query(1.0, gt=0, le=20)):
    if mock != "1":
        return JSONResponse({"message": "This is the MOCK server. It only answers /api/run?mock=1."}, status_code=400)
    if not re.fullmatch(r"[a-z_]{1,30}", scenario) or not (MOCK_DIR / f"mock_{scenario}.jsonl").is_file():
        return JSONResponse({"message": f"unknown mock scenario: {scenario}"}, status_code=404)
    lines = [json.loads(l) for l in (MOCK_DIR / f"mock_{scenario}.jsonl").read_text().splitlines() if l.strip()]

    async def stream():
        for line in lines:
            await asyncio.sleep(line.get("delay_ms", 300) / 1000 / speed)
            event = _stamp(line["event"])
            if event.get("type") == "run_started":
                event["mode"] = "MOCK"  # this server can never claim LIVE or REPLAY
            yield f"data: {json.dumps(event)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.post("/api/outcome")
async def outcome():
    return {"mock": True, "message": "MOCK: outcome was not sent anywhere."}


app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")
