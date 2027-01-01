"""Shared cafe opening-hours helper used by Public Menu, Vision AI, Staff Alerts & Daily Reports."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, time
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DAY_KEYS: tuple[str, ...] = (
    "mon",
    "tue",
    "wed",
    "thu",
    "fri",
    "sat",
    "sun",
)

DAY_LABELS_FR: dict[str, str] = {
    "mon": "Lundi",
    "tue": "Mardi",
    "wed": "Mercredi",
    "thu": "Jeudi",
    "fri": "Vendredi",
    "sat": "Samedi",
    "sun": "Dimanche",
}

DEFAULT_OPENING_HOURS: dict[str, Any] = {
    day: {"open": "07:00", "close": "23:00", "closed": False} for day in DAY_KEYS
}


@dataclass(frozen=True)
class CafeHoursStatus:
    is_open: bool
    closed_today: bool
    past_closing_time: bool
    today_key: str
    today_label_fr: str
    opens_at: str | None
    closes_at: str | None
    status_label_fr: str
    local_now: datetime


def _parse_hhmm(raw: object) -> time | None:
    if not isinstance(raw, str):
        return None
    parts = raw.strip().split(":")
    if len(parts) < 2:
        return None
    try:
        hour = int(parts[0])
        minute = int(parts[1])
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return time(hour=hour, minute=minute)
    except ValueError:
        return None
    return None


def _safe_zone(timezone_name: str | None) -> ZoneInfo:
    if not isinstance(timezone_name, str) or not timezone_name.strip():
        return ZoneInfo("Africa/Casablanca")
    try:
        return ZoneInfo(timezone_name.strip())
    except ZoneInfoNotFoundError:
        return ZoneInfo("UTC")


def normalize_opening_hours(raw: dict[str, Any] | None) -> dict[str, Any]:
    """Return a clean 7-day opening hours dictionary."""
    result: dict[str, Any] = {}
    src = raw if isinstance(raw, dict) else {}
    for day in DAY_KEYS:
        entry = src.get(day)
        if isinstance(entry, dict):
            closed = bool(entry.get("closed", False))
            op = entry.get("open")
            cl = entry.get("close")
            op_str = op.strip()[:5] if isinstance(op, str) and _parse_hhmm(op) else "07:00"
            cl_str = cl.strip()[:5] if isinstance(cl, str) and _parse_hhmm(cl) else "23:00"
            result[day] = {"open": op_str, "close": cl_str, "closed": closed}
        elif isinstance(entry, str) and "-" in entry:
            left, _, right = entry.partition("-")
            op_str = left.strip()[:5] if _parse_hhmm(left) else "07:00"
            cl_str = right.strip()[:5] if _parse_hhmm(right) else "23:00"
            result[day] = {"open": op_str, "close": cl_str, "closed": False}
        else:
            result[day] = dict(DEFAULT_OPENING_HOURS[day])
    return result


def is_open_at(
    opening_hours: dict[str, Any] | None, timezone_name: str | None, moment: datetime
) -> bool:
    """Tell whether the cafe is open at a given moment, including late-night schedules."""
    local = moment.astimezone(_safe_zone(timezone_name))
    hours = normalize_opening_hours(opening_hours)
    now_t = local.time()

    def _bounds(weekday: int) -> tuple[time, time] | None:
        entry = hours[DAY_KEYS[weekday % 7]]
        if entry["closed"]:
            return None
        return (
            _parse_hhmm(entry["open"]) or time(7, 0),
            _parse_hhmm(entry["close"]) or time(23, 0),
        )

    today = _bounds(local.weekday())
    if today is not None:
        opens, closes = today
        if opens < closes:
            if opens <= now_t < closes:
                return True
        elif now_t >= opens:
            return True
    # Before closing time of a schedule that started yesterday (e.g. 18:00 -> 02:00).
    yesterday = _bounds(local.weekday() - 1)
    return yesterday is not None and yesterday[1] <= yesterday[0] and now_t < yesterday[1]


def get_cafe_hours_status(
    opening_hours: dict[str, Any] | None,
    timezone_name: str | None = "Africa/Casablanca",
    now: datetime | None = None,
) -> CafeHoursStatus:
    """Evaluate whether a cafe is currently open or past its closing time in local time."""
    tz = _safe_zone(timezone_name)
    utc_now = now if now is not None else datetime.now(UTC)
    if utc_now.tzinfo is None:
        utc_now = utc_now.replace(tzinfo=UTC)
    local_now = utc_now.astimezone(tz)
    today_key = DAY_KEYS[local_now.weekday()]
    day_fr = DAY_LABELS_FR[today_key]

    hours = normalize_opening_hours(opening_hours)
    raw_entry = hours.get(today_key)
    entry: dict[str, Any] = raw_entry if isinstance(raw_entry, dict) else {}
    if entry.get("closed"):
        return CafeHoursStatus(
            is_open=False,
            closed_today=True,
            past_closing_time=local_now.hour >= 20,
            today_key=today_key,
            today_label_fr=f"{day_fr} : Fermé",
            opens_at=None,
            closes_at=None,
            status_label_fr="Fermé aujourd'hui",
            local_now=local_now,
        )

    open_str = str(entry.get("open") or "07:00")
    close_str = str(entry.get("close") or "23:00")
    open_t = _parse_hhmm(open_str) or time(7, 0)
    close_t = _parse_hhmm(close_str) or time(23, 0)
    now_t = local_now.time()

    if open_t <= close_t:
        is_open = open_t <= now_t < close_t
        past_closing = now_t >= close_t
    else:
        # Overnight schedule (e.g. 08:00 -> 01:30 next morning)
        is_open = now_t >= open_t or now_t < close_t
        past_closing = close_t <= now_t < open_t

    status_label = (
        f"Ouvert · Ferme à {close_str}"
        if is_open
        else f"Fermé · Ouvre à {open_str}"
    )
    return CafeHoursStatus(
        is_open=is_open,
        closed_today=False,
        past_closing_time=past_closing,
        today_key=today_key,
        today_label_fr=f"{day_fr} : {open_str} - {close_str}",
        opens_at=open_str,
        closes_at=close_str,
        status_label_fr=status_label,
        local_now=local_now,
    )
