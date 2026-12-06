"""Minimal Strava reader for MileCheck: the athlete's own shoes and recent runs. Nothing else.

Compliance rules this module follows:
- Data is read for the authorized athlete only and is shown only to them.
- Responses are kept in a short local cache (.secrets/strava_cache.json, 15 min) and nowhere else.
- Nothing here is sent to an LLM, used for training, or combined across athletes.
- Tokens live in .secrets/strava_tokens.json (gitignored) and are never logged or printed.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Optional

import httpx

ROOT = Path(__file__).resolve().parents[2]
SECRETS_DIR = ROOT / ".secrets"
TOKEN_PATH = SECRETS_DIR / "strava_tokens.json"
CACHE_PATH = SECRETS_DIR / "strava_cache.json"
API = "https://www.strava.com/api/v3"
TOKEN_URL = "https://www.strava.com/oauth/token"
CACHE_TTL_S = 15 * 60  # Strava's default limit is 200 requests per 15 minutes
TIMEOUT_S = 10.0
METERS_PER_MILE = 1609.344
RUN_TYPES = {"Run", "TrailRun", "VirtualRun"}


class StravaError(Exception):
    """Base error. str(error) is safe to show in the UI: it never contains a token."""


class StravaNotAuthorized(StravaError):
    pass


class StravaRateLimited(StravaError):
    pass


class StravaUnavailable(StravaError):
    pass


def meters_to_miles(meters: float) -> float:
    return float(meters) / METERS_PER_MILE


def load_config_env(path: Optional[Path] = None) -> dict[str, str]:
    """Read KEY=VALUE pairs from config.env (gitignored). Environment variables win. Never printed."""
    values: dict[str, str] = {}
    path = path or ROOT / "config.env"
    if path.is_file():
        for line in path.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            values[key.strip().removeprefix("export ").strip()] = value.strip().strip("'\"")
    for key in ("STRAVA_CLIENT_ID", "STRAVA_CLIENT_SECRET"):
        if os.environ.get(key):
            values[key] = os.environ[key]
    return values


def save_tokens(tokens: dict, path: Path = TOKEN_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    keep = {k: tokens[k] for k in ("access_token", "refresh_token", "expires_at") if k in tokens}
    path.write_text(json.dumps(keep))
    try:
        path.chmod(0o600)
    except OSError:
        pass


class StravaClient:
    def __init__(self, client: Optional[httpx.AsyncClient] = None, token_path: Path = TOKEN_PATH,
                 cache_path: Optional[Path] = CACHE_PATH, config: Optional[dict[str, str]] = None,
                 now=time.time):
        self._client = client
        self._token_path = token_path
        self._cache_path = cache_path
        self._config = config
        self._now = now
        self._mem: dict[str, tuple[float, Any]] = {}

    # ---- tokens ----
    def _load_tokens(self) -> dict:
        if not self._token_path.is_file():
            raise StravaNotAuthorized("strava_not_authorized: run scripts/strava_auth.py once on this machine")
        try:
            tokens = json.loads(self._token_path.read_text())
        except ValueError as exc:
            raise StravaNotAuthorized("strava_not_authorized: token file is unreadable, run scripts/strava_auth.py again") from exc
        if not tokens.get("refresh_token"):
            raise StravaNotAuthorized("strava_not_authorized: no refresh token, run scripts/strava_auth.py again")
        return tokens

    async def _access_token(self, http: httpx.AsyncClient) -> str:
        tokens = self._load_tokens()
        if tokens.get("access_token") and float(tokens.get("expires_at", 0)) > self._now() + 60:
            return tokens["access_token"]
        cfg = self._config if self._config is not None else load_config_env()
        if not cfg.get("STRAVA_CLIENT_ID") or not cfg.get("STRAVA_CLIENT_SECRET"):
            raise StravaNotAuthorized("strava_not_authorized: STRAVA_CLIENT_ID / STRAVA_CLIENT_SECRET missing from config.env")
        try:
            resp = await http.post(TOKEN_URL, data={
                "client_id": cfg["STRAVA_CLIENT_ID"], "client_secret": cfg["STRAVA_CLIENT_SECRET"],
                "grant_type": "refresh_token", "refresh_token": tokens["refresh_token"]}, timeout=TIMEOUT_S)
        except httpx.HTTPError as exc:
            raise StravaUnavailable(f"strava_unavailable: token refresh failed ({type(exc).__name__})") from None
        if resp.status_code == 429:
            raise StravaRateLimited("strava_rate_limited: token refresh was rate limited")
        if resp.status_code != 200:
            raise StravaNotAuthorized(f"strava_not_authorized: token refresh returned HTTP {resp.status_code}")
        fresh = resp.json()
        save_tokens(fresh, self._token_path)
        return fresh["access_token"]

    # ---- cache ----
    def _cache_get(self, key: str, max_age: float = CACHE_TTL_S) -> Any:
        hit = self._mem.get(key)
        if hit is None and self._cache_path and self._cache_path.is_file():
            try:
                disk = json.loads(self._cache_path.read_text())
                if key in disk:
                    hit = (float(disk[key]["at"]), disk[key]["data"])
            except (ValueError, KeyError, TypeError):
                hit = None
        if hit and self._now() - hit[0] <= max_age:
            return hit[1]
        return None

    def _cache_put(self, key: str, data: Any) -> None:
        now = self._now()
        self._mem[key] = (now, data)
        if not self._cache_path:
            return
        try:
            disk = json.loads(self._cache_path.read_text()) if self._cache_path.is_file() else {}
        except ValueError:
            disk = {}
        disk = {k: v for k, v in disk.items() if now - float(v.get("at", 0)) <= CACHE_TTL_S}  # drop stale entries
        disk[key] = {"at": now, "data": data}
        self._cache_path.parent.mkdir(parents=True, exist_ok=True)
        self._cache_path.write_text(json.dumps(disk))
        try:
            self._cache_path.chmod(0o600)
        except OSError:
            pass

    # ---- requests ----
    async def _get(self, path: str, params: Optional[dict] = None) -> Any:
        self._load_tokens()  # no tokens (never authorized, or access removed) means no data, cached or not
        key = path + "?" + json.dumps(params or {}, sort_keys=True)
        cached = self._cache_get(key)
        if cached is not None:
            return cached
        own = self._client is None
        http = self._client or httpx.AsyncClient(timeout=TIMEOUT_S)
        try:
            token = await self._access_token(http)
            try:
                resp = await http.get(API + path, params=params, headers={"Authorization": f"Bearer {token}"}, timeout=TIMEOUT_S)
            except httpx.HTTPError as exc:
                raise StravaUnavailable(f"strava_unavailable: {type(exc).__name__} calling {path}") from None
        finally:
            if own:
                await http.aclose()
        if resp.status_code == 429:
            usage = resp.headers.get("X-RateLimit-Usage", "unknown")
            raise StravaRateLimited(f"strava_rate_limited: Strava returned 429 (usage {usage}); try again after the 15-minute window")
        if resp.status_code == 401:
            raise StravaNotAuthorized("strava_not_authorized: Strava rejected the token, run scripts/strava_auth.py again")
        if resp.status_code != 200:
            raise StravaUnavailable(f"strava_unavailable: HTTP {resp.status_code} from {path}")
        data = resp.json()
        self._cache_put(key, data)
        return data

    async def athlete_shoes(self) -> list[dict]:
        """Shoes from GET /athlete: [{id, name, primary, retired, distance (meters)}]."""
        athlete = await self._get("/athlete")
        return [s for s in (athlete.get("shoes") or []) if isinstance(s, dict) and s.get("id")]

    async def gear(self, gear_id: str) -> dict:
        """GET /gear/{id}: brand_name, model_name, distance (meters)."""
        return await self._get(f"/gear/{gear_id}")

    async def runs_last_4_weeks(self) -> list[dict]:
        after = int(self._now() - 28 * 86400)
        after -= after % 3600  # round so the cache key is stable within the hour
        runs: list[dict] = []
        for page in (1, 2, 3):
            batch = await self._get("/athlete/activities", {"after": after, "per_page": 100, "page": page})
            if not isinstance(batch, list):
                break
            runs.extend(a for a in batch if (a.get("sport_type") or a.get("type")) in RUN_TYPES)
            if len(batch) < 100:
                break
        return runs
