"""Alles aus dem Cache zu genau einem Datenpaket zusammenbauen.

Dieses Paket ist die einzige Schnittstelle zwischen Python und Browser — und
zugleich das, was der MCP-Server ausliefert. Distanzen bleiben in Metern,
Tempi in Sekunden pro Kilometer, Zeiten in Sekunden; umgerechnet wird erst
dort, wo jemand hinschaut.
"""

from __future__ import annotations

import datetime as dt
from typing import Any, Sequence

from . import advice as advice_rules
from . import metrics, plan as plan_module
from .cache import Store
from .config import Config

TILE_SPARK_POINTS = 14


def _delta(series: Sequence[float | None], lookback: int) -> float | None:
    values = [v for v in series if v is not None]
    if len(values) < 2:
        return None
    current = float(values[-1])
    index = max(0, len(values) - 1 - lookback)
    return round(current - float(values[index]), 2)


def _tile(
    key: str,
    label: str,
    value: Any,
    kind: str,
    spark: Sequence[float | None],
    *,
    delta: float | None = None,
    delta_kind: str = "number",
    delta_label: str = "",
    good: str = "none",
    hint: str = "",
) -> dict[str, Any]:
    return {
        "key": key,
        "label": label,
        "value": value,
        "kind": kind,
        "spark": [None if v is None else float(v) for v in spark],
        "delta": delta,
        "delta_kind": delta_kind,
        "delta_label": delta_label,
        "good": good,  # in welche Richtung "besser" zeigt: up | down | none
        "hint": hint,
    }


def _rolling_volume(runs: Sequence[dict[str, Any]], days: Sequence[dt.date], window: int = 7) -> list[float]:
    """Rollierende Distanzsumme über ``window`` Tage, je Tag in ``days``."""

    per_day: dict[str, float] = {}
    for run in runs:
        key = str(run.get("date") or "")
        per_day[key] = per_day.get(key, 0.0) + float(run.get("distance_m") or 0.0)

    out: list[float] = []
    for day in days:
        total = 0.0
        for offset in range(window):
            total += per_day.get((day - dt.timedelta(days=offset)).isoformat(), 0.0)
        out.append(round(total, 1))
    return out


def build_tiles(
    load: Sequence[dict[str, Any]],
    recovery: Sequence[dict[str, Any]],
    runs: Sequence[dict[str, Any]],
    days: Sequence[dt.date],
) -> list[dict[str, Any]]:
    """Die acht Kacheln am Kopf der Seite."""

    fitness = [row.get("fitness") for row in load]
    fatigue = [row.get("fatigue") for row in load]
    form = [row.get("form") for row in load]
    volume = _rolling_volume(runs, days)

    hrv = [row.get("hrv") for row in recovery]
    rhr = [row.get("resting_hr") for row in recovery]
    vo2 = [row.get("vo2max") for row in recovery]
    sleep = [row.get("sleep_total_s") for row in recovery]

    def last(series: Sequence[float | None]) -> float | None:
        for value in reversed(series):
            if value is not None:
                return round(float(value), 2)
        return None

    def spark(series: Sequence[float | None]) -> list[float | None]:
        tail = list(series)[-TILE_SPARK_POINTS:]
        return [None if v is None else round(float(v), 2) for v in tail]

    form_now = last(form) or 0.0
    return [
        _tile(
            "fitness", "Fitness", last(fitness), "number", spark(fitness),
            delta=_delta(fitness, 7), delta_label="7 Tage", good="up",
            hint="Chronische Belastung (CTL): der 42-Tage-Schnitt deiner Trainingsbelastung.",
        ),
        _tile(
            "fatigue", "Fatigue", last(fatigue), "number", spark(fatigue),
            delta=_delta(fatigue, 7), delta_label="7 Tage", good="none",
            hint="Akute Belastung (ATL): der 7-Tage-Schnitt. Steigt und fällt schnell.",
        ),
        _tile(
            "form", "Form", form_now, "signed", spark(form),
            delta=_delta(form, 7), delta_label="7 Tage", good="up",
            hint="Fitness minus Fatigue. Über null bist du frisch, darunter belastet.",
        ),
        _tile(
            "volume7", "Volumen 7 Tage", volume[-1] if volume else 0.0, "distance", spark(volume),
            delta=_delta(volume, 7), delta_kind="distance", delta_label="Vorwoche", good="none",
            hint="Summe aller Läufe der letzten sieben Tage.",
        ),
        _tile(
            "vo2max", "VO₂max", last(vo2), "number", spark(vo2),
            delta=_delta(vo2, 28), delta_label="4 Wochen", good="up",
            hint="Garmins Schätzung deiner maximalen Sauerstoffaufnahme.",
        ),
        _tile(
            "rhr", "Ruhepuls", last(rhr), "bpm", spark(rhr),
            delta=_delta(rhr, 28), delta_kind="bpm", delta_label="4 Wochen", good="down",
            hint="Ruhepuls des Tages. Steigt bei Restermüdung und Infekten.",
        ),
        _tile(
            "hrv", "HRV", last(hrv), "ms", spark(hrv),
            delta=_delta(hrv, 28), delta_kind="ms", delta_label="4 Wochen", good="up",
            hint="Herzfrequenzvariabilität der letzten Nacht.",
        ),
        _tile(
            "sleep", "Schlaf", last(sleep), "duration", spark(sleep),
            delta=_delta(sleep, 7), delta_kind="duration", delta_label="7 Tage", good="up",
            hint="Schlafdauer der letzten Nacht.",
        ),
    ]


def build_snapshot(config: Config, store: Store, *, today: dt.date | None = None) -> dict[str, Any]:
    """Das vollständige Datenpaket für Dashboard und MCP-Server."""

    today = today or dt.date.today()
    history_start = today - dt.timedelta(weeks=config.analysis.history_weeks)
    days = metrics.date_range(history_start, today)

    activities = list(store.activities().values())
    details = {}
    for activity in activities:
        detail = store.detail(activity.get("id", ""))
        if detail:
            details[str(activity.get("id"))] = detail

    runs = metrics.enrich_runs(
        activities,
        details,
        easy_max=config.effort.easy_max_ratio,
        hard_min=config.effort.hard_min_ratio,
        resting_hr=config.athlete.resting_hr,
        max_hr=config.athlete.max_hr,
    )
    window_runs = [
        run
        for run in runs
        if (metrics.parse_date(run.get("date")) or dt.date.min) >= history_start
    ]
    recent_runs = [
        run
        for run in runs
        if (metrics.parse_date(run.get("date")) or dt.date.min)
        >= today - dt.timedelta(days=config.analysis.runs_window_days)
    ]

    # Für die Belastungskurve zählt jede Aktivität, nicht nur das Laufen.
    curve_start = today - dt.timedelta(days=config.fetch.backfill_days)
    loads = metrics.daily_loads(
        activities,
        curve_start,
        today,
        resting_hr=config.athlete.resting_hr,
        max_hr=config.athlete.max_hr,
    )
    full_curve = metrics.load_curve(
        loads,
        fitness_days=config.load.fitness_days,
        fatigue_days=config.load.fatigue_days,
    )
    load_series = [p.as_dict() for p in full_curve if p.date >= history_start]

    weeks = metrics.weekly_volume(window_runs, history_start, today)
    distribution = metrics.effort_distribution(window_runs)
    recovery = metrics.daily_series(store.all_daily(), history_start, today)
    decoupling = metrics.decoupling_points(
        window_runs, long_run_min_s=config.analysis.long_run_min_s
    )
    easy_hr = metrics.easy_run_hr_trend(window_runs)

    training_plan = plan_module.load_plan(config.plan_file)
    matched = plan_module.match(training_plan, runs, today=today)
    plan_payload = {
        "name": training_plan.name,
        "missing": training_plan.missing,
        "source": str(training_plan.source) if training_plan.source else None,
        "start_date": training_plan.start_date.isoformat() if training_plan.start_date else None,
        "sessions": matched,
        "weeks": plan_module.weekly_rollup(matched, training_plan),
        "upcoming": plan_module.upcoming(matched, today=today, days=10),
        "current_week": plan_module.current_week(matched, today=today),
        "adherence": plan_module.adherence(matched, today=today),
    }

    race_date = config.race.date
    days_to_race = (race_date - today).days if race_date else None
    meta = store.meta()

    tips = advice_rules.build(
        load=load_series,
        weeks=weeks,
        ramp=metrics.ramp_rate(weeks),
        distribution=distribution,
        recovery=recovery,
        decoupling=decoupling,
        runs=runs,
        adherence=plan_payload["adherence"] if not training_plan.missing else None,
        target_easy_share=config.effort.target_easy_share,
        decoupling_warn_pct=config.analysis.decoupling_warn_pct,
        long_run_min_s=config.analysis.long_run_min_s,
        days_to_race=days_to_race,
        today=today,
    )

    todays_session = next((row for row in matched if row.get("date") == today.isoformat()), None)
    next_session = next(
        (
            row
            for row in matched
            if row.get("date", "") > today.isoformat() and row.get("type") not in plan_module.REST_TYPES
        ),
        None,
    )
    todays_runs = [run for run in runs if run.get("date") == today.isoformat()]

    return {
        "generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "synced_at": meta.get("synced_at"),
        "today": today.isoformat(),
        "athlete": {"name": config.athlete.name or meta.get("athlete_name") or ""},
        "units": {"default": config.default_unit},
        "settings": {
            "threshold_hr": config.athlete.threshold_hr,
            "max_hr": config.athlete.max_hr,
            "resting_hr": config.athlete.resting_hr,
            "easy_max_ratio": config.effort.easy_max_ratio,
            "hard_min_ratio": config.effort.hard_min_ratio,
            "target_easy_share": config.effort.target_easy_share,
            "decoupling_warn_pct": config.analysis.decoupling_warn_pct,
            "long_run_min_s": config.analysis.long_run_min_s,
            "history_weeks": config.analysis.history_weeks,
            "runs_window_days": config.analysis.runs_window_days,
            "fitness_days": config.load.fitness_days,
            "fatigue_days": config.load.fatigue_days,
        },
        "race": {
            "name": config.race.name,
            "date": race_date.isoformat() if race_date else None,
            "distance_m": config.race.distance_m,
            "goal_time_s": config.race.goal_time_s or None,
            "days_to_go": days_to_race,
            "weeks_to_go": round(days_to_race / 7.0, 1) if days_to_race is not None else None,
        },
        "predictions": store.predictions(),
        "tiles": build_tiles(load_series, recovery, window_runs, days),
        "load": load_series,
        "weeks": weeks,
        "ramp_pct": metrics.ramp_rate(weeks),
        "distribution": distribution,
        "runs": recent_runs,
        "window_runs": window_runs,
        "easy_hr": easy_hr,
        "decoupling": decoupling,
        "recovery": recovery,
        "plan": plan_payload,
        "advice": tips,
        "todays_runs": todays_runs,
        "todays_session": todays_session,
        "next_session": next_session,
    }
