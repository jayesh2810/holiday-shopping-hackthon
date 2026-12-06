"""Strava payloads here are SYNTHETIC, shaped like Strava's public swagger
(DetailedAthlete.shoes, DetailedGear, SummaryActivity). No real account or token is used."""
import asyncio
import json
from datetime import date

import httpx

from app.need.need import get_need, projected_date
from app.need.strava import METERS_PER_MILE, StravaClient

NOW = 1_800_000_000.0
ATHLETE = {"id": 1, "resource_state": 3, "firstname": "Test", "shoes": [
    {"id": "g111", "primary": False, "name": "Old Trainer", "resource_state": 2, "distance": 900000.0, "retired": True},
    {"id": "g222", "primary": True, "name": "Daily Trainer", "resource_state": 2, "distance": 500000.0},
    {"id": "g333", "primary": False, "name": "Race Day Flat", "resource_state": 2, "distance": 80467.2}]}
GEAR = {"g222": {"id": "g222", "primary": True, "resource_state": 3, "distance": 643737.6, "brand_name": "Testbrand",
                 "model_name": "Trainer 9", "name": "Daily Trainer", "description": ""},
        "g333": {"id": "g333", "primary": False, "resource_state": 3, "distance": 80467.2, "brand_name": "Testbrand",
                 "model_name": "Flat 2", "name": "Race Day Flat"}}
ACTIVITIES = [
    {"id": 1, "type": "Run", "sport_type": "Run", "distance": 16093.44, "gear_id": "g222", "start_date": "2027-01-10T15:00:00Z"},
    {"id": 2, "type": "Run", "sport_type": "TrailRun", "distance": 48280.32, "gear_id": "g222", "start_date": "2027-01-12T15:00:00Z"},
    {"id": 3, "type": "Run", "sport_type": "Run", "distance": 8046.72, "gear_id": "g333", "start_date": "2027-01-13T15:00:00Z"},
    {"id": 4, "type": "Ride", "sport_type": "Ride", "distance": 40000.0, "gear_id": "b1", "start_date": "2027-01-14T15:00:00Z"}]
FAKE_ACCESS = "fake-access-for-tests"
FAKE_SECRET = "fake-client-secret-for-tests"


def make(tmp_path, handler=None, expires_at=NOW + 3600, tokens=True):
    calls = []

    def default(req):
        calls.append((req.method, req.url.path))
        if req.url.path == "/oauth/token":
            return httpx.Response(200, json={"access_token": "fake-new-access", "refresh_token": "fake-new-refresh", "expires_at": NOW + 21600})
        assert req.headers["authorization"].startswith("Bearer ")
        if req.url.path == "/api/v3/athlete":
            return httpx.Response(200, json=ATHLETE)
        if req.url.path.startswith("/api/v3/gear/"):
            return httpx.Response(200, json=GEAR[req.url.path.rsplit("/", 1)[-1]])
        if req.url.path == "/api/v3/athlete/activities":
            assert int(req.url.params["after"]) <= NOW - 28 * 86400
            return httpx.Response(200, json=ACTIVITIES)
        return httpx.Response(404)

    token_path = tmp_path / "tokens.json"
    if tokens:
        token_path.write_text(json.dumps({"access_token": FAKE_ACCESS, "refresh_token": "fake-old-refresh", "expires_at": expires_at}))
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler or default))
    client = StravaClient(client=http, token_path=token_path, cache_path=tmp_path / "cache.json",
                          config={"STRAVA_CLIENT_ID": "123", "STRAVA_CLIENT_SECRET": FAKE_SECRET}, now=lambda: NOW)
    return client, calls, token_path


def test_strava_primary_shoe_miles_and_weekly_pace(tmp_path):
    client, calls, _ = make(tmp_path)
    n = asyncio.run(get_need("strava", client=client))
    assert n.ok and n.source == "strava" and n.error is None
    assert n.shoe_name == "Daily Trainer" and n.brand == "Testbrand" and n.model == "Trainer 9"
    assert n.miles == 400.0                      # 643737.6 m from GET /gear/{id}, not the older /athlete figure
    assert n.miles_per_week_4w == 10.0           # 40 miles on this shoe over 4 weeks; other shoe and the ride excluded
    assert ("GET", "/api/v3/gear/g222") in calls and ("POST", "/oauth/token") not in calls


def test_strava_named_shoe_and_unknown_shoe(tmp_path):
    client, _, _ = make(tmp_path)
    n = asyncio.run(get_need("strava", shoe="race day", client=client))
    assert n.ok and n.model == "Flat 2" and n.miles == 50.0 and n.miles_per_week_4w == 1.2
    n = asyncio.run(get_need("strava", shoe="does not exist", client=client))
    assert not n.ok and n.error.startswith("shoe_not_found")


def test_responses_are_cached(tmp_path):
    client, calls, _ = make(tmp_path)
    asyncio.run(get_need("strava", client=client))
    first = len(calls)
    asyncio.run(get_need("strava", client=client))
    assert len(calls) == first == 3


def test_expired_token_is_refreshed_and_saved(tmp_path):
    client, calls, token_path = make(tmp_path, expires_at=NOW - 10)
    n = asyncio.run(get_need("strava", client=client))
    assert n.ok and calls[0] == ("POST", "/oauth/token")
    assert json.loads(token_path.read_text())["refresh_token"] == "fake-new-refresh"


def test_rate_limit_is_reported_not_guessed(tmp_path):
    client, _, _ = make(tmp_path, handler=lambda req: httpx.Response(
        429, headers={"X-RateLimit-Usage": "200,900"}, json={"message": "Rate Limit Exceeded"}))
    n = asyncio.run(get_need("strava", client=client))
    assert not n.ok and n.error.startswith("strava_rate_limited") and n.miles_per_week_4w is None


def test_failures_never_leak_tokens_and_never_raise(tmp_path):
    def boom(req):
        raise httpx.ConnectError("down", request=req)

    handlers = (boom, lambda req: httpx.Response(401, json={}), lambda req: httpx.Response(500, json={}),
                lambda req: httpx.Response(200, json={"id": 1, "shoes": []}))
    clients = [make(tmp_path, handler=h)[0] for h in handlers]
    for client in clients:
        n = asyncio.run(get_need("strava", client=client))
        assert not n.ok and n.error and FAKE_ACCESS not in n.error and FAKE_SECRET not in n.error
    (tmp_path / "tokens.json").unlink()
    n = asyncio.run(get_need("strava", client=make(tmp_path, tokens=False)[0]))
    assert not n.ok and n.error.startswith("strava_not_authorized")


def test_manual_is_self_reported():
    n = asyncio.run(get_need("manual", shoe="  My Old Pair ", miles="412"))
    assert n.ok and n.source == "manual" and n.shoe_name == "My Old Pair" and n.miles == 412.0
    assert n.brand is None and n.model is None and n.miles_per_week_4w is None
    for shoe, miles in ((None, 100), ("x", None), ("x", "abc"), ("x", -5), ("x", float("nan"))):
        assert not asyncio.run(get_need("manual", shoe=shoe, miles=miles)).ok
    assert not asyncio.run(get_need("garmin")).ok


def test_projected_date():
    today = date(2026, 12, 6)
    assert projected_date(400, 25, 500, today) == date(2027, 1, 3)   # 100 miles at 25/week = 28 days
    assert projected_date(499, 20, 500, today) == date(2026, 12, 7)  # rounds up to a whole day
    assert projected_date(520, 20, 500, today) == today              # already past
    assert projected_date(520, None, 500, today) == today
    assert projected_date(300, None, 500, today) is None             # no pace, no guess
    assert projected_date(300, 0, 500, today) is None
    assert projected_date(300, -3, 500, today) is None


def test_meters_per_mile_constant():
    assert abs(METERS_PER_MILE - 1609.344) < 1e-9
