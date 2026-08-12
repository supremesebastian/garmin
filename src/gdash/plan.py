"""Trainingsplan aus einer TOML-Datei lesen und gegen die Realität halten.

Der Plan bleibt bewusst eine einzige, von Hand editierbare Datei. Hier wird
er nur gelesen, sortiert und mit den tatsächlich gelaufenen Einheiten
abgeglichen — Formulierung und Einheitenumrechnung passieren erst im Browser,
damit der km/mi-Schalter auch den Einheitentext umschaltet.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

try:  # Python 3.11+
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    import tomli as tomllib  # type: ignore[no-redef]

from .metrics import parse_date, week_start

REST_TYPES = {"rest", "off"}
SESSION_FIELDS = (
    "distance_m",
    "pace_s_per_km",
    "warmup_m",
    "steady_m",
    "steady_pace_s_per_km",
    "reps",
    "rep_distance_m",
    "rep_pace_s_per_km",
    "recovery_s",
    "cooldown_m",
    "duration_s",
)

# Wie nah am Soll eine Einheit als erledigt zählt.
DONE_RATIO = 0.90
PARTIAL_RATIO = 0.50


@dataclass
class Plan:
    name: str = ""
    start_date: dt.date | None = None
    sessions: list[dict[str, Any]] = field(default_factory=list)
    weeks: list[dict[str, Any]] = field(default_factory=list)
    source: Path | None = None
    missing: bool = False

    def session_on(self, day: dt.date) -> dict[str, Any] | None:
        key = day.isoformat()
        for session in self.sessions:
            if session.get("date") == key:
                return session
        return None


def _num(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return None if out != out else out


def load_plan(path: Path | str) -> Plan:
    """Plan laden. Eine fehlende Datei ist kein Fehler — der Tab bleibt dann leer."""

    p = Path(path)
    if not p.exists():
        return Plan(missing=True, source=p)

    with open(p, "rb") as fh:
        raw: dict[str, Any] = tomllib.load(fh)

    meta = raw.get("plan", {}) or {}
    sessions: list[dict[str, Any]] = []
    for entry in raw.get("session", []) or []:
        if not isinstance(entry, dict):
            continue
        day = parse_date(entry.get("date"))
        if day is None:
            continue
        session: dict[str, Any] = {
            "date": day.isoformat(),
            "type": str(entry.get("type") or "easy").lower(),
            "note": str(entry.get("note") or "").strip() or None,
        }
        for key in SESSION_FIELDS:
            value = _num(entry.get(key))
            if value is not None:
                session[key] = value
        sessions.append(session)

    sessions.sort(key=lambda s: s["date"])

    weeks: list[dict[str, Any]] = []
    for entry in raw.get("week", []) or []:
        if not isinstance(entry, dict):
            continue
        weeks.append(
            {
                "number": int(entry.get("number") or len(weeks) + 1),
                "focus": str(entry.get("focus") or "").strip(),
                "target_distance_m": _num(entry.get("target_distance_m")) or 0.0,
            }
        )

    start = parse_date(meta.get("start_date"))
    if start is None and sessions:
        start = parse_date(sessions[0]["date"])

    return Plan(
        name=str(meta.get("name") or "").strip(),
        start_date=start,
        sessions=sessions,
        weeks=weeks,
        source=p,
    )


def _status(
    session: dict[str, Any], actual_distance: float, actual_count: int, day: dt.date, today: dt.date
) -> str:
    """Ein Wort für den Zustand einer geplanten Einheit."""

    is_rest = session.get("type") in REST_TYPES
    if day > today:
        return "rest" if is_rest else "upcoming"
    if is_rest:
        return "extra" if actual_count else "rest"
    if actual_count == 0:
        # Der heutige Tag ist noch nicht vorbei — verpasst ist er erst morgen.
        return "upcoming" if day == today else "missed"

    planned = float(session.get("distance_m") or 0.0)
    if planned <= 0:
        return "done"
    ratio = actual_distance / planned
    if ratio >= DONE_RATIO:
        return "done"
    if ratio >= PARTIAL_RATIO:
        return "partial"
    return "short"


def match(
    plan: Plan,
    runs: Sequence[dict[str, Any]],
    *,
    today: dt.date | None = None,
) -> list[dict[str, Any]]:
    """Jede geplante Einheit mit dem verbinden, was an dem Tag gelaufen wurde."""

    today = today or dt.date.today()
    by_day: dict[str, list[dict[str, Any]]] = {}
    for run in runs:
        by_day.setdefault(str(run.get("date") or ""), []).append(run)

    out: list[dict[str, Any]] = []
    for session in plan.sessions:
        day = parse_date(session["date"])
        if day is None:
            continue
        actual = by_day.get(session["date"], [])
        actual_distance = sum(float(r.get("distance_m") or 0.0) for r in actual)
        actual_duration = sum(float(r.get("duration_s") or 0.0) for r in actual)
        planned = float(session.get("distance_m") or 0.0)

        row = dict(session)
        row.update(
            {
                "weekday": day.weekday(),
                "week_start": week_start(day).isoformat(),
                "actual_distance_m": round(actual_distance, 1),
                "actual_duration_s": round(actual_duration, 1),
                "actual_count": len(actual),
                "actual_grade": actual[0].get("grade") if actual else None,
                "actual_avg_hr": actual[0].get("avg_hr") if actual else None,
                "actual_pace_s_per_km": actual[0].get("pace_s_per_km") if actual else None,
                "actual_name": actual[0].get("name") if actual else None,
                "completion": round(actual_distance / planned, 3) if planned > 0 else None,
                "status": _status(session, actual_distance, len(actual), day, today),
                "is_today": day == today,
            }
        )
        out.append(row)
    return out


def weekly_rollup(matched: Sequence[dict[str, Any]], plan: Plan) -> list[dict[str, Any]]:
    """Soll und Ist je Planwoche, in der Reihenfolge des Plans."""

    order: list[str] = []
    buckets: dict[str, dict[str, Any]] = {}
    for row in matched:
        key = row["week_start"]
        if key not in buckets:
            order.append(key)
            buckets[key] = {
                "week_start": key,
                "planned_distance_m": 0.0,
                "actual_distance_m": 0.0,
                "planned_sessions": 0,
                "done": 0,
                "missed": 0,
                "upcoming": 0,
            }
        bucket = buckets[key]
        bucket["planned_distance_m"] += float(row.get("distance_m") or 0.0)
        bucket["actual_distance_m"] += float(row.get("actual_distance_m") or 0.0)
        if row.get("type") not in REST_TYPES:
            bucket["planned_sessions"] += 1
            status = row.get("status")
            if status in {"done", "partial"}:
                bucket["done"] += 1
            elif status in {"missed", "short"}:
                bucket["missed"] += 1
            elif status == "upcoming":
                bucket["upcoming"] += 1

    weeks_meta = {w["number"]: w for w in plan.weeks}
    out = []
    for index, key in enumerate(order):
        bucket = buckets[key]
        meta = weeks_meta.get(index + 1, {})
        planned = bucket["planned_distance_m"]
        out.append(
            {
                **bucket,
                "number": index + 1,
                "focus": meta.get("focus", ""),
                "planned_distance_m": round(planned, 1),
                "actual_distance_m": round(bucket["actual_distance_m"], 1),
                "completion": round(bucket["actual_distance_m"] / planned, 3) if planned > 0 else None,
            }
        )
    return out


def upcoming(matched: Sequence[dict[str, Any]], *, today: dt.date | None = None, days: int = 10) -> list[dict[str, Any]]:
    """Die nächsten ``days`` Kalendertage ab heute."""

    today = today or dt.date.today()
    end = today + dt.timedelta(days=days - 1)
    out = []
    for row in matched:
        day = parse_date(row["date"])
        if day is not None and today <= day <= end:
            out.append(row)
    return out


def current_week(matched: Sequence[dict[str, Any]], *, today: dt.date | None = None) -> list[dict[str, Any]]:
    """Die sieben Tage der laufenden Woche, Montag bis Sonntag."""

    today = today or dt.date.today()
    monday = week_start(today)
    key = monday.isoformat()
    rows = [row for row in matched if row.get("week_start") == key]
    rows.sort(key=lambda r: str(r["date"]))
    return rows


def adherence(matched: Sequence[dict[str, Any]], *, today: dt.date | None = None) -> dict[str, Any]:
    """Wie viel vom bisher Geplanten tatsächlich gelaufen wurde."""

    today = today or dt.date.today()
    planned = actual = 0.0
    done = missed = 0
    for row in matched:
        day = parse_date(row["date"])
        if day is None or day > today or row.get("type") in REST_TYPES:
            continue
        planned += float(row.get("distance_m") or 0.0)
        actual += float(row.get("actual_distance_m") or 0.0)
        if row.get("status") in {"done", "partial"}:
            done += 1
        elif row.get("status") in {"missed", "short"}:
            missed += 1
    return {
        "planned_distance_m": round(planned, 1),
        "actual_distance_m": round(actual, 1),
        "ratio": round(actual / planned, 3) if planned > 0 else None,
        "sessions_done": done,
        "sessions_missed": missed,
    }
