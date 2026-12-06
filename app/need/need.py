"""How worn are the runner's shoes? From Strava (ATHLETE_DATA) or typed in (SELF_REPORTED)."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Literal, Optional

from .strava import StravaClient, StravaError, meters_to_miles

try:  # Session A's models are the source of truth once they exist.
    from app.models import NeedProfile  # type: ignore
except Exception:  # pragma: no cover - fallback until app/models.py lands

    @dataclass
    class NeedProfile:  # type: ignore[no-redef]
        source: str  # "strava" (ATHLETE_DATA) or "manual" (SELF_REPORTED)
        shoe_name: str
        brand: Optional[str]
        model: Optional[str]
        miles: float
        miles_per_week_4w: Optional[float]
        as_of: str
        ok: bool
        error: Optional[str] = None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _fail(source: str, error: str, shoe: Optional[str] = None) -> "NeedProfile":
    # miles=0.0 is a placeholder required by the type; ok=False means it must not be shown or used.
    return NeedProfile(source=source, shoe_name=shoe or "", brand=None, model=None, miles=0.0,
                       miles_per_week_4w=None, as_of=_now(), ok=False, error=error)


def projected_date(miles: float, miles_per_week: Optional[float], threshold_miles: float, today: date) -> Optional[date]:
    """Date the shoe reaches threshold_miles at the current weekly pace. Pure.

    None when there is no usable pace (unknown, zero or negative), because any date would be a guess.
    `today` when the shoe is already at or past the threshold.
    """
    if miles is None or threshold_miles is None:
        return None
    if miles >= threshold_miles:
        return today
    if miles_per_week is None or not math.isfinite(miles_per_week) or miles_per_week <= 0:
        return None
    days = math.ceil((threshold_miles - miles) / miles_per_week * 7)
    try:
        return today + timedelta(days=days)
    except OverflowError:
        return None


def _choose_shoe(shoes: list[dict], wanted: Optional[str]) -> Optional[dict]:
    active = [s for s in shoes if not s.get("retired")] or shoes
    if wanted:
        w = wanted.strip().lower()
        for s in active:
            if w and w in str(s.get("name", "")).lower():
                return s
        return None
    for s in active:
        if s.get("primary"):
            return s
    return max(active, key=lambda s: s.get("distance") or 0) if active else None


async def _from_strava(shoe: Optional[str], client: Optional[StravaClient]) -> "NeedProfile":
    client = client or StravaClient()
    try:
        shoes = await client.athlete_shoes()
        if not shoes:
            return _fail("strava", "no_shoes: this Strava account has no shoes in My Gear", shoe)
        chosen = _choose_shoe(shoes, shoe)
        if chosen is None:
            return _fail("strava", f"shoe_not_found: no Strava shoe matches '{shoe}'", shoe)
        gear = await client.gear(str(chosen["id"]))
        meters = gear.get("distance", chosen.get("distance"))
        if meters is None:
            return _fail("strava", "no_distance: Strava returned no distance for this shoe", shoe)
        runs = await client.runs_last_4_weeks()
    except StravaError as exc:
        return _fail("strava", str(exc), shoe)

    on_this_shoe = [r for r in runs if r.get("gear_id") == chosen["id"]]
    weekly = round(meters_to_miles(sum(float(r.get("distance") or 0) for r in on_this_shoe)) / 4.0, 1)
    brand, model = gear.get("brand_name") or None, gear.get("model_name") or None
    name = gear.get("name") or chosen.get("name") or " ".join(x for x in (brand, model) if x)
    return NeedProfile(source="strava", shoe_name=name, brand=brand, model=model,
                       miles=round(meters_to_miles(meters), 1), miles_per_week_4w=weekly, as_of=_now(), ok=True, error=None)


def _from_manual(shoe: Optional[str], miles) -> "NeedProfile":
    name = (shoe or "").strip()
    if not name:
        return _fail("manual", "manual_input: shoe name is required")
    try:
        value = float(miles)
    except (TypeError, ValueError):
        return _fail("manual", "manual_input: miles must be a number", name)
    if not math.isfinite(value) or value < 0 or value > 5000:
        return _fail("manual", "manual_input: miles must be between 0 and 5000", name)
    # Self-reported: brand/model are not split out of free text and weekly pace is unknown, so both stay None.
    return NeedProfile(source="manual", shoe_name=name, brand=None, model=None, miles=round(value, 1),
                       miles_per_week_4w=None, as_of=_now(), ok=True, error=None)


async def get_need(source: Literal["strava", "manual"], shoe: Optional[str] = None, miles: Optional[float] = None,
                   client: Optional[StravaClient] = None) -> "NeedProfile":
    """source="strava": the athlete's own gear and last 4 weeks of runs on that shoe (ATHLETE_DATA).
    source="manual": what the runner typed (SELF_REPORTED). Never raises; failures come back as ok=False."""
    if source == "manual":
        return _from_manual(shoe, miles)
    if source == "strava":
        return await _from_strava(shoe, client)
    return _fail(str(source), f"bad_source: expected 'strava' or 'manual', got '{source}'", shoe)
