"""The mock stream is SYNTHETIC. These tests keep it labeled and keep web/hero.json in step with config/hero.yaml."""
import json
from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from mock.server import app

ROOT = Path(__file__).resolve().parents[1]
client = TestClient(app)


def events(scenario):
    r = client.get(f"/api/run?mock=1&speed=20&scenario={scenario}")
    assert r.status_code == 200
    return [json.loads(l[6:]) for l in r.text.splitlines() if l.startswith("data: ")]


def test_mock_run_is_labeled_mock_and_complete():
    ev = events("run")
    types = [e["type"] for e in ev]
    assert ev[0]["type"] == "run_started" and ev[0]["mode"] == "MOCK"
    assert types[-1] == "done"
    for t in ("need", "merchants", "deal", "price", "verdict", "unverified", "call", "budget"):
        assert t in types
    assert "$NOW" not in json.dumps(ev)
    assert all(m["domain"].endswith(".example") for e in ev if e["type"] == "merchants" for m in e["merchants"])


def test_degraded_scenario_has_every_banner():
    kinds = {e["kind"] for e in events("degraded") if e["type"] == "banner"}
    assert {"strava_unavailable", "merchant_not_found", "rate_capped", "price_unavailable"} <= kinds


def test_mock_server_refuses_non_mock_runs_and_unknown_scenarios():
    assert client.get("/api/run").status_code == 400
    assert client.get("/api/run?mock=1&scenario=../x").status_code == 404


def test_web_hero_json_matches_yaml():
    assert json.loads((ROOT / "web" / "hero.json").read_text()) == yaml.safe_load((ROOT / "config" / "hero.yaml").read_text())
    assert client.get("/api/hero").json()["shoe_model"]
