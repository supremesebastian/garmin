"""Daten von Garmin holen und normalisiert in den Cache legen.

Alles, was mit dem Netz spricht, steht hier. Der Rest des Projekts liest
ausschließlich aus dem Cache — dadurch laufen Metriken, Rendering und Tests
ohne Garmin-Zugang.
"""

from __future__ import annotations

import datetime as dt
import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Sequence

from .cache import Store
from .config import Config

log = logging.getLogger(__name__)

RUN_TYPES = {
    "running",
    "street_running",
    "trail_running",
    "track_running",
    "treadmill_running",
    "indoor_running",
    "obstacle_run",
    "virtual_run",
    "ultra_run",
}


# --------------------------------------------------------------------------
# Normalisierung
# --------------------------------------------------------------------------


def _num(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return None if out != out else out  # NaN raus


def _int(value: Any) -> int | None:
    out = _num(value)
    return None if out is None else int(round(out))


def _local_start(raw: dict[str, Any]) -> str:
    text = str(raw.get("startTimeLocal") or raw.get("startTimeGMT") or "").strip()
    return text.replace(" ", "T")[:19]


def normalize_activity(raw: dict[str, Any]) -> dict[str, Any]:
    """Garmins Aktivitäts-Zusammenfassung auf die Felder eindampfen, die zählen."""

    activity_type = raw.get("activityType") or {}
    type_key = str(activity_type.get("typeKey") or "unknown").lower()
    start = _local_start(raw)

    duration = _num(raw.get("movingDuration")) or _num(raw.get("duration")) or 0.0
    distance = _num(raw.get("distance")) or 0.0
    avg_speed = _num(raw.get("averageSpeed"))
    if not avg_speed and duration > 0 and distance > 0:
        avg_speed = distance / duration

    return {
        "id": str(raw.get("activityId") or ""),
        "name": str(raw.get("activityName") or "").strip(),
        "start": start,
        "date": start[:10],
        "type": type_key,
        "is_run": type_key in RUN_TYPES,
        "distance_m": distance,
        "duration_s": duration,
        "elapsed_s": _num(raw.get("duration")) or duration,
        "avg_hr": _int(raw.get("averageHR")),
        "max_hr": _int(raw.get("maxHR")),
        "avg_speed_mps": avg_speed,
        "max_speed_mps": _num(raw.get("maxSpeed")),
        "elev_gain_m": _num(raw.get("elevationGain")),
        "calories": _num(raw.get("calories")),
        "training_load": _num(raw.get("activityTrainingLoad")),
        "aerobic_te": _num(raw.get("aerobicTrainingEffect")),
        "anaerobic_te": _num(raw.get("anaerobicTrainingEffect")),
        "vo2max": _num(raw.get("vO2MaxValue")),
        "cadence_spm": _num(raw.get("averageRunningCadenceInStepsPerMinute")),
        "avg_power_w": _num(raw.get("avgPower")),
    }


def _zone_rows(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, dict):
        for key in ("hrTimeInZones", "timeInZones", "zones"):
            inner = payload.get(key)
            if isinstance(inner, list):
                payload = inner
                break
        else:
            payload = []
    if not isinstance(payload, list):
        return []

    rows: list[dict[str, Any]] = []
    for entry in payload:
        if not isinstance(entry, dict):
            continue
        rows.append(
            {
                "zone": _int(entry.get("zoneNumber")) or 0,
                "secs": _num(entry.get("secsInZone")) or 0.0,
                "low_hr": _num(entry.get("zoneLowBoundary")),
            }
        )
    rows.sort(key=lambda r: r["zone"])
    return rows


def seconds_above(zones: Sequence[dict[str, Any]], threshold_hr: float) -> float:
    """Sekunden in allen Zonen, deren Untergrenze auf oder über der Schwelle liegt."""

    total = 0.0
    for row in zones:
        low = row.get("low_hr")
        if low is None:
            continue
        if low >= threshold_hr:
            total += float(row.get("secs") or 0.0)
    return total


# --------------------------------------------------------------------------
# Aerobes Decoupling
# --------------------------------------------------------------------------


def _detail_series(payload: dict[str, Any]) -> tuple[list[float], list[float], list[float]]:
    """(Zeit in s, HF, Geschwindigkeit in m/s) aus ``get_activity_details`` ziehen."""

    descriptors = payload.get("metricDescriptors") or []
    index: dict[str, int] = {}
    for desc in descriptors:
        if not isinstance(desc, dict):
            continue
        key = str(desc.get("key") or "")
        idx = _int(desc.get("metricsIndex"))
        if key and idx is not None:
            index[key] = idx

    t_idx = index.get("sumElapsedDuration", index.get("sumDuration"))
    hr_idx = index.get("directHeartRate")
    sp_idx = index.get("directSpeed")
    if t_idx is None or hr_idx is None or sp_idx is None:
        return [], [], []

    times: list[float] = []
    hrs: list[float] = []
    speeds: list[float] = []
    for row in payload.get("activityDetailMetrics") or []:
        metrics = row.get("metrics") if isinstance(row, dict) else None
        if not isinstance(metrics, list):
            continue
        if max(t_idx, hr_idx, sp_idx) >= len(metrics):
            continue
        t, hr, sp = _num(metrics[t_idx]), _num(metrics[hr_idx]), _num(metrics[sp_idx])
        if t is None or hr is None or sp is None:
            continue
        if hr <= 0 or sp <= 0.5:  # Pausen und Standzeiten raus
            continue
        times.append(t)
        hrs.append(hr)
        speeds.append(sp)
    return times, hrs, speeds


def decoupling_from_series(
    times: Sequence[float], hrs: Sequence[float], speeds: Sequence[float]
) -> dict[str, Any] | None:
    """Pa:HF-Drift zwischen erster und zweiter Hälfte, in Prozent.

    Positiv heißt: die Herzfrequenz steigt, während das Tempo hält — die
    klassische Ermüdungssignatur im Long Run.
    """

    n = len(times)
    if n < 20 or len(hrs) != n or len(speeds) != n:
        return None

    half = n // 2
    def stats(lo: int, hi: int) -> tuple[float, float] | None:
        count = hi - lo
        if count <= 0:
            return None
        hr = sum(hrs[lo:hi]) / count
        sp = sum(speeds[lo:hi]) / count
        if hr <= 0 or sp <= 0:
            return None
        return hr, sp

    first, second = stats(0, half), stats(half, n)
    if not first or not second:
        return None

    ratio_1 = first[1] / first[0]  # Geschwindigkeit pro Herzschlag
    ratio_2 = second[1] / second[0]
    if ratio_1 <= 0:
        return None

    return {
        "decoupling_pct": round((ratio_1 - ratio_2) / ratio_1 * 100.0, 2),
        "first_half_hr": round(first[0], 1),
        "second_half_hr": round(second[0], 1),
        "first_half_speed_mps": round(first[1], 3),
        "second_half_speed_mps": round(second[1], 3),
        "samples": n,
    }


# --------------------------------------------------------------------------
# Tageswerte
# --------------------------------------------------------------------------


def _first_number(payload: Any, *paths: Iterable[str]) -> float | None:
    for path in paths:
        node: Any = payload
        for key in path:
            if isinstance(node, dict):
                node = node.get(key)
            else:
                node = None
                break
        value = _num(node)
        if value is not None:
            return value
    return None


def normalize_daily(
    day: dt.date,
    *,
    sleep: Any = None,
    hrv: Any = None,
    rhr: Any = None,
    max_metrics: Any = None,
    training_status: Any = None,
) -> dict[str, Any]:
    """Die Tageswerte auf eine flache, stabile Form bringen."""

    sleep = sleep or {}
    hrv = hrv or {}
    rhr = rhr or {}
    max_metrics = max_metrics or {}
    training_status = training_status or {}

    sleep_dto = sleep.get("dailySleepDTO") if isinstance(sleep, dict) else {}
    sleep_dto = sleep_dto or {}

    # get_max_metrics liefert je nach Konto eine Liste mit einem Eintrag.
    if isinstance(max_metrics, list):
        max_metrics = max_metrics[0] if max_metrics else {}

    hrv_summary = hrv.get("hrvSummary") if isinstance(hrv, dict) else {}
    hrv_summary = hrv_summary or {}
    baseline = hrv_summary.get("baseline") or {}

    out: dict[str, Any] = {
        "date": day.isoformat(),
        "sleep_total_s": _num(sleep_dto.get("sleepTimeSeconds")),
        "sleep_deep_s": _num(sleep_dto.get("deepSleepSeconds")),
        "sleep_light_s": _num(sleep_dto.get("lightSleepSeconds")),
        "sleep_rem_s": _num(sleep_dto.get("remSleepSeconds")),
        "sleep_awake_s": _num(sleep_dto.get("awakeSleepSeconds")),
        "sleep_score": _first_number(
            sleep, ("dailySleepDTO", "sleepScores", "overall", "value")
        ),
        "hrv_last_night": _num(hrv_summary.get("lastNightAvg")),
        "hrv_7d": _num(hrv_summary.get("weeklyAvg")),
        "hrv_baseline_low": _num(baseline.get("balancedLow")),
        "hrv_baseline_high": _num(baseline.get("balancedUpper")),
        "hrv_status": str(hrv_summary.get("status") or "") or None,
        "resting_hr": _resting_hr(rhr),
        "vo2max": _first_number(
            max_metrics,
            ("generic", "vo2MaxPreciseValue"),
            ("generic", "vo2MaxValue"),
        ),
        "vo2max_running": _first_number(max_metrics, ("generic", "vo2MaxValue")),
        "garmin_fitness": _first_number(
            training_status, ("acuteTrainingLoadDTO", "chronicTrainingLoad")
        ),
    }
    return out


def _resting_hr(rhr: Any) -> float | None:
    """Ruhepuls aus ``get_rhr_day`` — der Wert steckt in einer Liste."""

    if not isinstance(rhr, dict):
        return None
    metrics_map = ((rhr.get("allMetrics") or {}).get("metricsMap") or {})
    series = metrics_map.get("WELLNESS_RESTING_HEART_RATE")
    if isinstance(series, list) and series and isinstance(series[0], dict):
        value = _num(series[0].get("value"))
        if value is not None:
            return value
    return _num(rhr.get("restingHeartRate"))


def normalize_predictions(raw: Any) -> dict[str, Any]:
    """Wettkampfprognosen auf ``{distanz: sekunden}`` bringen."""

    if isinstance(raw, list):
        raw = raw[-1] if raw else {}
    if not isinstance(raw, dict):
        return {}

    return {
        "date": str(raw.get("calendarDate") or "") or None,
        "time_5k_s": _num(raw.get("time5K")),
        "time_10k_s": _num(raw.get("time10K")),
        "time_half_s": _num(raw.get("timeHalfMarathon")),
        "time_marathon_s": _num(raw.get("timeMarathon")),
    }


# --------------------------------------------------------------------------
# Orchestrierung
# --------------------------------------------------------------------------


@dataclass
class SyncResult:
    new_activities: int = 0
    updated_details: int = 0
    daily_days: int = 0
    last_activity_id: str | None = None
    errors: list[str] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return bool(self.new_activities or self.updated_details or self.daily_days)


def _safe(result: SyncResult, label: str, fn: Callable[[], Any]) -> Any:
    """Einzelne Endpunkte dürfen ausfallen, ohne den ganzen Sync zu kippen."""

    try:
        return fn()
    except Exception as exc:  # noqa: BLE001 - Garmin wirft querbeet
        log.warning("%s fehlgeschlagen: %s", label, exc)
        result.errors.append(f"{label}: {exc}")
        return None


def sync(
    config: Config,
    store: Store,
    *,
    client: Any | None = None,
    today: dt.date | None = None,
    full: bool = False,
) -> SyncResult:
    """Cache gegen Garmin aktualisieren."""

    from .garmin_client import connect

    result = SyncResult()
    client = client or connect()
    today = today or dt.date.today()

    known = store.activities()
    if full or not known:
        since = today - dt.timedelta(days=config.fetch.backfill_days)
    else:
        newest = max((str(a.get("date") or "") for a in known.values()), default="")
        try:
            since = dt.date.fromisoformat(newest) - dt.timedelta(days=config.fetch.refetch_recent_days)
        except ValueError:
            since = today - dt.timedelta(days=config.fetch.backfill_days)

    # ------------------------------------------------------------ Aktivitäten
    raw_activities = _safe(
        result,
        "Aktivitäten",
        lambda: client.get_activities_by_date(since.isoformat(), today.isoformat()),
    ) or []

    normalized = [normalize_activity(a) for a in raw_activities if isinstance(a, dict)]
    normalized = [a for a in normalized if a["id"]]
    result.new_activities = store.merge_activities(normalized)
    if normalized:
        newest_activity = max(normalized, key=lambda a: a["start"])
        result.last_activity_id = newest_activity["id"]

    # ------------------------------------------------------- Aktivitätsdetails
    threshold = float(config.athlete.threshold_hr)
    all_activities = store.activities()
    runs = sorted(
        (a for a in all_activities.values() if a.get("is_run")),
        key=lambda a: str(a.get("start") or ""),
        reverse=True,
    )
    # Details nur für den Auswertungszeitraum — alles Ältere bleibt, wie es ist.
    detail_cutoff = (today - dt.timedelta(weeks=config.analysis.history_weeks)).isoformat()

    for activity in runs:
        aid = activity["id"]
        if str(activity.get("date") or "") < detail_cutoff:
            continue
        if store.has_detail(aid):
            continue

        zones_raw = _safe(result, f"HF-Zonen {aid}", lambda: client.get_activity_hr_in_timezones(aid))
        zones = _zone_rows(zones_raw)
        detail: dict[str, Any] = {
            "id": aid,
            "hr_zones": zones,
            "seconds_above_threshold": seconds_above(zones, threshold),
            "threshold_hr": threshold,
        }

        # Der Detail-Endpunkt ist teuer; nur Long Runs brauchen ihn.
        if float(activity.get("duration_s") or 0) >= config.analysis.long_run_min_s:
            payload = _safe(
                result, f"Verlauf {aid}", lambda: client.get_activity_details(aid, maxchart=2000, maxpoly=0)
            )
            if isinstance(payload, dict):
                series = decoupling_from_series(*_detail_series(payload))
                if series:
                    detail.update(series)

        store.save_detail(aid, detail)
        result.updated_details += 1

    # ------------------------------------------------------------- Tageswerte
    # Fehlende Tage werden nachgeholt, die jüngsten immer neu geholt — Garmin
    # korrigiert Schlaf und HRV noch Stunden später nach.
    day = today - dt.timedelta(days=config.fetch.backfill_days)
    refetch_from = today - dt.timedelta(days=config.fetch.refetch_recent_days)
    while day <= today:
        needs = day >= refetch_from or not store.has_daily(day)
        if needs:
            key = day.isoformat()
            payload = normalize_daily(
                day,
                sleep=_safe(result, f"Schlaf {key}", lambda: client.get_sleep_data(key)),
                hrv=_safe(result, f"HRV {key}", lambda: client.get_hrv_data(key)),
                rhr=_safe(result, f"Ruhepuls {key}", lambda: client.get_rhr_day(key)),
                max_metrics=_safe(result, f"VO2max {key}", lambda: client.get_max_metrics(key)),
                training_status=_safe(
                    result, f"Trainingsstatus {key}", lambda: client.get_training_status(key)
                ),
            )
            store.save_daily(day, payload)
            result.daily_days += 1
        day += dt.timedelta(days=1)

    # --------------------------------------------------------- Renn-Prognosen
    predictions = _safe(result, "Wettkampfprognosen", lambda: client.get_race_predictions())
    if predictions is not None:
        store.save_predictions(normalize_predictions(predictions))

    if not config.athlete.name:
        name = _safe(result, "Profil", lambda: client.get_full_name())
        if name:
            store.update_meta(athlete_name=str(name))

    store.touch_sync(result.last_activity_id)
    return result


def latest_activity_id(client: Any) -> str | None:
    """Nur die ID der jüngsten Aktivität — der billige Poll für den Watcher."""

    try:
        latest = client.get_activities(0, 1)
    except Exception as exc:  # noqa: BLE001
        log.warning("Poll fehlgeschlagen: %s", exc)
        return None
    if isinstance(latest, dict):
        latest = latest.get("activityList") or []
    if not isinstance(latest, list) or not latest:
        return None
    first = latest[0]
    return str(first.get("activityId")) if isinstance(first, dict) else None
