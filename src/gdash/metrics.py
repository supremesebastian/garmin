"""Aus Cache-Rohdaten werden hier die Zahlen, die im Dashboard stehen.

Reine Funktionen ohne Netz und ohne Dateizugriff — damit ist alles hier
direkt testbar.
"""

from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass
from typing import Any, Iterable, Sequence

EASY, MODERATE, HARD = "easy", "moderate", "hard"
GRADES = (EASY, MODERATE, HARD)


# --------------------------------------------------------------------------
# Kleinkram
# --------------------------------------------------------------------------


def parse_date(value: Any) -> dt.date | None:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return dt.date.fromisoformat(text[:10])
    except ValueError:
        return None


def date_range(start: dt.date, end: dt.date) -> list[dt.date]:
    if end < start:
        return []
    return [start + dt.timedelta(days=i) for i in range((end - start).days + 1)]


def week_start(day: dt.date) -> dt.date:
    """Montag der Woche, in der ``day`` liegt."""

    return day - dt.timedelta(days=day.weekday())


def pace_s_per_km(speed_mps: float | None) -> float | None:
    if not speed_mps or speed_mps <= 0:
        return None
    return 1000.0 / speed_mps


def mean(values: Iterable[float]) -> float | None:
    items = [v for v in values if v is not None]
    return sum(items) / len(items) if items else None


def rolling_mean(series: Sequence[float | None], window: int) -> list[float | None]:
    """Gleitender Mittelwert über die letzten ``window`` vorhandenen Werte."""

    out: list[float | None] = []
    buffer: list[float] = []
    for value in series:
        if value is not None:
            buffer.append(float(value))
            if len(buffer) > window:
                buffer.pop(0)
        out.append(sum(buffer) / len(buffer) if buffer else None)
    return out


def linear_trend(points: Sequence[tuple[float, float]]) -> tuple[float, float] | None:
    """Kleinste Quadrate, gibt ``(steigung, achsenabschnitt)`` zurück."""

    n = len(points)
    if n < 2:
        return None
    sx = sum(p[0] for p in points)
    sy = sum(p[1] for p in points)
    sxx = sum(p[0] * p[0] for p in points)
    sxy = sum(p[0] * p[1] for p in points)
    denom = n * sxx - sx * sx
    if abs(denom) < 1e-9:
        return None
    slope = (n * sxy - sx * sy) / denom
    return slope, (sy - slope * sx) / n


# --------------------------------------------------------------------------
# Trainingsbelastung
# --------------------------------------------------------------------------


def trimp(duration_s: float, avg_hr: float, resting_hr: float, max_hr: float) -> float | None:
    """Banister-TRIMP als Ersatz, wenn Garmin keine Trainingsbelastung liefert."""

    if duration_s <= 0 or not avg_hr or max_hr <= resting_hr:
        return None
    reserve = (avg_hr - resting_hr) / (max_hr - resting_hr)
    reserve = max(0.0, min(1.2, reserve))
    if reserve <= 0:
        return 0.0
    minutes = duration_s / 60.0
    return round(minutes * reserve * 0.64 * math.exp(1.92 * reserve), 1)


def activity_load(activity: dict[str, Any], *, resting_hr: float, max_hr: float) -> float:
    """Belastung einer Aktivität: Garmins Wert, sonst TRIMP, sonst Dauer."""

    load = activity.get("training_load")
    if load:
        return float(load)
    fallback = trimp(
        float(activity.get("duration_s") or 0.0),
        float(activity.get("avg_hr") or 0.0),
        resting_hr,
        max_hr,
    )
    if fallback is not None:
        return fallback
    # Ganz ohne Herzfrequenz bleibt nur die Dauer als grober Stellvertreter.
    return round(float(activity.get("duration_s") or 0.0) / 60.0, 1)


def daily_loads(
    activities: Sequence[dict[str, Any]],
    start: dt.date,
    end: dt.date,
    *,
    resting_hr: float,
    max_hr: float,
) -> list[tuple[dt.date, float]]:
    """Tagessummen der Belastung, lückenlos von ``start`` bis ``end``."""

    per_day: dict[dt.date, float] = {}
    for activity in activities:
        day = parse_date(activity.get("date"))
        if day is None or day < start or day > end:
            continue
        per_day[day] = per_day.get(day, 0.0) + activity_load(
            activity, resting_hr=resting_hr, max_hr=max_hr
        )
    return [(day, round(per_day.get(day, 0.0), 1)) for day in date_range(start, end)]


@dataclass
class LoadPoint:
    date: dt.date
    load: float
    fitness: float
    fatigue: float
    form: float

    def as_dict(self) -> dict[str, Any]:
        return {
            "date": self.date.isoformat(),
            "load": round(self.load, 1),
            "fitness": round(self.fitness, 1),
            "fatigue": round(self.fatigue, 1),
            "form": round(self.form, 1),
        }


def load_curve(
    loads: Sequence[tuple[dt.date, float]],
    *,
    fitness_days: int = 42,
    fatigue_days: int = 7,
) -> list[LoadPoint]:
    """Fitness (CTL), Fatigue (ATL) und Form (TSB) als exponentielle Mittel.

    Form ist bewusst der Vortagswert von Fitness minus Fatigue — so, wie es
    die gängigen Trainingsmodelle rechnen: die Form von heute Morgen ergibt
    sich aus dem, was bis gestern Abend im Speicher lag.
    """

    fitness = fatigue = 0.0
    out: list[LoadPoint] = []
    for day, load in loads:
        form = fitness - fatigue  # vor dem Update: Stand von gestern
        fitness += (load - fitness) / max(1, fitness_days)
        fatigue += (load - fatigue) / max(1, fatigue_days)
        out.append(LoadPoint(day, load, fitness, fatigue, form))
    return out


# --------------------------------------------------------------------------
# Effort-Einstufung
# --------------------------------------------------------------------------


def hard_ratio(activity: dict[str, Any], detail: dict[str, Any] | None) -> float | None:
    """Zeitanteil oberhalb der Schwellen-HF, 0..1."""

    duration = float(activity.get("duration_s") or 0.0)
    if duration <= 0 or not detail:
        return None
    above = detail.get("seconds_above_threshold")
    if above is None:
        return None
    return max(0.0, min(1.0, float(above) / duration))


def grade(ratio: float | None, *, easy_max: float, hard_min: float) -> str | None:
    if ratio is None:
        return None
    if ratio < easy_max:
        return EASY
    if ratio > hard_min:
        return HARD
    return MODERATE


def enrich_runs(
    activities: Sequence[dict[str, Any]],
    details: dict[str, dict[str, Any]],
    *,
    easy_max: float,
    hard_min: float,
    resting_hr: float,
    max_hr: float,
) -> list[dict[str, Any]]:
    """Läufe mit Effort-Einstufung, Pace und Belastung anreichern, neueste zuerst."""

    out: list[dict[str, Any]] = []
    for activity in activities:
        if not activity.get("is_run"):
            continue
        detail = details.get(str(activity.get("id")))
        ratio = hard_ratio(activity, detail)
        record = dict(activity)
        record["hard_ratio"] = ratio
        record["grade"] = grade(ratio, easy_max=easy_max, hard_min=hard_min)
        record["pace_s_per_km"] = pace_s_per_km(activity.get("avg_speed_mps"))
        record["load"] = activity_load(activity, resting_hr=resting_hr, max_hr=max_hr)
        if detail:
            record["hr_zones"] = detail.get("hr_zones") or []
            for key in ("decoupling_pct", "first_half_hr", "second_half_hr"):
                if detail.get(key) is not None:
                    record[key] = detail[key]
        out.append(record)
    out.sort(key=lambda r: str(r.get("start") or ""), reverse=True)
    return out


def effort_distribution(runs: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Verteilung des Volumens auf Easy / Moderate / Hard."""

    distance = {g: 0.0 for g in GRADES}
    time = {g: 0.0 for g in GRADES}
    count = {g: 0 for g in GRADES}
    ungraded = 0

    for run in runs:
        g = run.get("grade")
        if g not in distance:
            ungraded += 1
            continue
        distance[g] += float(run.get("distance_m") or 0.0)
        time[g] += float(run.get("duration_s") or 0.0)
        count[g] += 1

    total_distance = sum(distance.values())
    total_time = sum(time.values())
    return {
        "distance_m": {g: round(distance[g], 1) for g in GRADES},
        "time_s": {g: round(time[g], 1) for g in GRADES},
        "count": count,
        "share_distance": {
            g: (distance[g] / total_distance if total_distance else 0.0) for g in GRADES
        },
        "share_time": {g: (time[g] / total_time if total_time else 0.0) for g in GRADES},
        "total_distance_m": round(total_distance, 1),
        "total_time_s": round(total_time, 1),
        "ungraded": ungraded,
    }


# --------------------------------------------------------------------------
# Wochenvolumen
# --------------------------------------------------------------------------


def weekly_volume(
    runs: Sequence[dict[str, Any]], start: dt.date, end: dt.date
) -> list[dict[str, Any]]:
    """Distanz, Zeit und Belastung je Kalenderwoche (Montag als Wochenanfang)."""

    first = week_start(start)
    buckets: dict[dt.date, dict[str, float]] = {}
    cursor = first
    while cursor <= end:
        buckets[cursor] = {"distance_m": 0.0, "duration_s": 0.0, "load": 0.0, "runs": 0.0}
        cursor += dt.timedelta(days=7)

    for run in runs:
        day = parse_date(run.get("date"))
        if day is None or day < first or day > end:
            continue
        bucket = buckets.get(week_start(day))
        if bucket is None:
            continue
        bucket["distance_m"] += float(run.get("distance_m") or 0.0)
        bucket["duration_s"] += float(run.get("duration_s") or 0.0)
        bucket["load"] += float(run.get("load") or 0.0)
        bucket["runs"] += 1

    weeks = []
    for monday in sorted(buckets):
        b = buckets[monday]
        weeks.append(
            {
                "week_start": monday.isoformat(),
                "distance_m": round(b["distance_m"], 1),
                "duration_s": round(b["duration_s"], 1),
                "load": round(b["load"], 1),
                "runs": int(b["runs"]),
            }
        )

    # Trendlinie über die Wochendistanzen.
    points = [(float(i), w["distance_m"]) for i, w in enumerate(weeks)]
    fit = linear_trend(points)
    if fit:
        slope, intercept = fit
        for i, w in enumerate(weeks):
            w["trend_distance_m"] = round(max(0.0, slope * i + intercept), 1)
    return weeks


def ramp_rate(weeks: Sequence[dict[str, Any]]) -> float | None:
    """Veränderung der letzten abgeschlossenen Woche zur Woche davor, in Prozent."""

    if len(weeks) < 3:
        return None
    previous, last_complete = weeks[-3], weeks[-2]  # die letzte Woche läuft noch
    base = float(previous.get("distance_m") or 0.0)
    if base <= 0:
        return None
    return round((float(last_complete.get("distance_m") or 0.0) - base) / base * 100.0, 1)


# --------------------------------------------------------------------------
# Erholung
# --------------------------------------------------------------------------


def daily_series(daily: dict[str, dict[str, Any]], start: dt.date, end: dt.date) -> list[dict[str, Any]]:
    """Tageswerte lückenlos über den Zeitraum, fehlende Tage als ``None``."""

    out = []
    for day in date_range(start, end):
        record = daily.get(day.isoformat()) or {}
        out.append(
            {
                "date": day.isoformat(),
                "hrv": record.get("hrv_last_night"),
                "hrv_baseline_low": record.get("hrv_baseline_low"),
                "hrv_baseline_high": record.get("hrv_baseline_high"),
                "resting_hr": record.get("resting_hr"),
                "vo2max": record.get("vo2max"),
                "sleep_total_s": record.get("sleep_total_s"),
                "sleep_deep_s": record.get("sleep_deep_s"),
                "sleep_light_s": record.get("sleep_light_s"),
                "sleep_rem_s": record.get("sleep_rem_s"),
                "sleep_awake_s": record.get("sleep_awake_s"),
                "sleep_score": record.get("sleep_score"),
            }
        )

    rhr_avg = rolling_mean([r["resting_hr"] for r in out], 7)
    for row, avg in zip(out, rhr_avg):
        row["resting_hr_7d"] = round(avg, 1) if avg is not None else None
    return out


def easy_run_hr_trend(runs: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Durchschnitts-HF der locker eingestuften Läufe, chronologisch."""

    points = [
        {
            "date": run.get("date"),
            "avg_hr": run.get("avg_hr"),
            "pace_s_per_km": run.get("pace_s_per_km"),
            "distance_m": run.get("distance_m"),
            "name": run.get("name"),
        }
        for run in runs
        if run.get("grade") == EASY and run.get("avg_hr")
    ]
    points.sort(key=lambda p: str(p["date"]))
    return points


def decoupling_points(
    runs: Sequence[dict[str, Any]], *, long_run_min_s: int
) -> list[dict[str, Any]]:
    """Aerobes Decoupling der Long Runs, chronologisch."""

    points = [
        {
            "date": run.get("date"),
            "name": run.get("name"),
            "distance_m": run.get("distance_m"),
            "duration_s": run.get("duration_s"),
            "decoupling_pct": run.get("decoupling_pct"),
            "first_half_hr": run.get("first_half_hr"),
            "second_half_hr": run.get("second_half_hr"),
        }
        for run in runs
        if run.get("decoupling_pct") is not None
        and float(run.get("duration_s") or 0) >= long_run_min_s
    ]
    points.sort(key=lambda p: str(p["date"]))
    return points


def baseline(values: Sequence[float | None], window: int = 30) -> float | None:
    """Mittel der letzten ``window`` vorhandenen Werte."""

    present = [float(v) for v in values if v is not None]
    if not present:
        return None
    tail = present[-window:]
    return round(sum(tail) / len(tail), 1)


def latest(series: Sequence[dict[str, Any]], key: str) -> Any:
    for row in reversed(series):
        if row.get(key) is not None:
            return row[key]
    return None


def sparkline(series: Sequence[dict[str, Any]], key: str, points: int = 12) -> list[float | None]:
    """Letzte ``points`` Werte einer Reihe für die Mini-Trendlinie in der Kachel."""

    values = [row.get(key) for row in series]
    trimmed = values[-points:] if len(values) > points else values
    return [None if v is None else round(float(v), 2) for v in trimmed]
