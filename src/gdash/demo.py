"""Synthetische Daten für Vorschau und Tests.

Damit lässt sich das Dashboard ansehen und testen, ohne ein Garmin-Konto
anzufassen. Die Zahlen sind erfunden, aber plausibel: ein Marathonaufbau mit
Entlastungswochen, schwankender HRV und einem Ruhepuls, der in harten Wochen
nach oben geht.
"""

from __future__ import annotations

import datetime as dt
import math
import random
from pathlib import Path
from typing import Any

from .cache import Store

THRESHOLD_HR = 168
MAX_HR = 190
REST_HR = 48

# Wochenumfang in Kilometern. Eine Woche mehr als das Auswertungsfenster,
# damit im Dashboard kein leerer Balken am linken Rand steht.
WEEK_KM = [42, 46, 52, 58, 44, 62, 68, 50, 72, 78, 58, 64, 55]


def _zone_rows(avg_hr: float, duration_s: float, hard_share: float) -> list[dict[str, Any]]:
    """HF-Zonen so verteilen, dass der Anteil oberhalb der Schwelle stimmt."""

    above = duration_s * hard_share
    below = duration_s - above
    return [
        {"zone": 1, "secs": round(below * 0.18, 1), "low_hr": 96.0},
        {"zone": 2, "secs": round(below * 0.52, 1), "low_hr": 124.0},
        {"zone": 3, "secs": round(below * 0.30, 1), "low_hr": 143.0},
        {"zone": 4, "secs": round(above * 0.78, 1), "low_hr": float(THRESHOLD_HR)},
        {"zone": 5, "secs": round(above * 0.22, 1), "low_hr": 178.0},
    ]


def _session_plan(rng: random.Random, weekday: int, week_km: float) -> dict[str, Any] | None:
    """Ein Wochenprofil: zwei Ruhetage, eine harte Einheit, ein Long Run."""

    if weekday in (0, 4):  # Montag und Freitag frei
        return None
    if weekday == 6:  # Sonntag: Long Run
        return {"share": 0.30, "hard": rng.uniform(0.0, 0.03), "pace": 345, "name": "Long Run"}
    if weekday == 2:  # Mittwoch: Qualität
        return {"share": 0.20, "hard": rng.uniform(0.28, 0.42), "pace": 285, "name": "Tempoeinheit"}
    if weekday == 5:  # Samstag: zügiger Dauerlauf
        return {"share": 0.18, "hard": rng.uniform(0.05, 0.12), "pace": 320, "name": "Dauerlauf"}
    return {"share": 0.16, "hard": rng.uniform(0.0, 0.02), "pace": 360, "name": "Lockerer Lauf"}


def generate(store: Store, *, today: dt.date | None = None, seed: int = 7) -> dict[str, int]:
    """Einen kompletten Demo-Cache schreiben."""

    today = today or dt.date.today()
    rng = random.Random(seed)
    weeks = len(WEEK_KM)
    # Die letzte Woche ist die laufende — sonst enden die Daten mitten in der
    # Vergangenheit und die aktuelle Woche steht leer da.
    this_monday = today - dt.timedelta(days=today.weekday())
    start = this_monday - dt.timedelta(days=(weeks - 1) * 7)

    activities: dict[str, dict[str, Any]] = {}
    activity_id = 900000000

    for week_index, week_km in enumerate(WEEK_KM):
        for weekday in range(7):
            day = start + dt.timedelta(days=week_index * 7 + weekday)
            if day > today:
                continue
            profile = _session_plan(rng, weekday, week_km)
            if profile is None:
                continue
            # Ein paar Einheiten fallen aus — sonst sieht der Plan-Abgleich zu brav aus.
            if rng.random() < 0.06:
                continue

            distance = week_km * 1000 * profile["share"] * rng.uniform(0.94, 1.06)
            pace = profile["pace"] * rng.uniform(0.97, 1.04)
            duration = distance / 1000 * pace
            hard_share = min(0.75, max(0.0, profile["hard"]))
            avg_hr = 128 + hard_share * 62 + rng.uniform(-4, 4)
            # In hohen Wochen kostet dasselbe Tempo mehr Puls.
            avg_hr += (week_km - 55) * 0.12
            max_hr_run = min(MAX_HR, avg_hr + 14 + hard_share * 18)

            activity_id += 1
            hour = 6 if weekday != 6 else 8
            activities[str(activity_id)] = {
                "id": str(activity_id),
                "name": profile["name"],
                "start": f"{day.isoformat()}T{hour:02d}:32:00",
                "date": day.isoformat(),
                "type": "running",
                "is_run": True,
                "distance_m": round(distance, 1),
                "duration_s": round(duration, 1),
                "elapsed_s": round(duration * 1.02, 1),
                "avg_hr": int(round(avg_hr)),
                "max_hr": int(round(max_hr_run)),
                "avg_speed_mps": round(distance / duration, 3),
                "max_speed_mps": round(distance / duration * 1.25, 3),
                "elev_gain_m": round(rng.uniform(20, 180), 1),
                "calories": round(distance / 1000 * 68, 0),
                "training_load": round(duration / 60 * (0.6 + hard_share * 2.2), 1),
                "aerobic_te": round(2.0 + hard_share * 2.4, 1),
                "anaerobic_te": round(hard_share * 2.0, 1),
                "vo2max": None,
                "cadence_spm": round(rng.uniform(172, 182), 1),
                "avg_power_w": None,
            }

            detail: dict[str, Any] = {
                "id": str(activity_id),
                "hr_zones": _zone_rows(avg_hr, duration, hard_share),
                "seconds_above_threshold": round(duration * hard_share, 1),
                "threshold_hr": float(THRESHOLD_HR),
            }
            if duration >= 4200:
                # Decoupling sinkt über den Aufbau — die Grundlage trägt zunehmend.
                drift = max(1.2, 8.5 - week_index * 0.55 + rng.uniform(-1.2, 1.2))
                detail.update(
                    {
                        "decoupling_pct": round(drift, 2),
                        "first_half_hr": round(avg_hr - drift * 0.4, 1),
                        "second_half_hr": round(avg_hr + drift * 0.4, 1),
                        "first_half_speed_mps": round(distance / duration * 1.01, 3),
                        "second_half_speed_mps": round(distance / duration * 0.99, 3),
                        "samples": 900,
                    }
                )
            store.save_detail(activity_id, detail)

    store.save_activities(activities)

    # ---------------------------------------------------------- Tageswerte
    days = 0
    day = start
    while day <= today:
        index = (day - start).days
        week_km = WEEK_KM[min(len(WEEK_KM) - 1, index // 7)]
        strain = (week_km - 55) / 20.0

        sleep_total = 7.1 * 3600 + math.sin(index / 4.0) * 1500 + rng.uniform(-1800, 1500)
        sleep_total = max(4.5 * 3600, sleep_total)
        deep = sleep_total * rng.uniform(0.16, 0.22)
        rem = sleep_total * rng.uniform(0.18, 0.24)
        awake = sleep_total * rng.uniform(0.03, 0.07)
        light = sleep_total - deep - rem - awake

        hrv = 62 - strain * 5 + math.sin(index / 6.0) * 4 + rng.uniform(-5, 5)
        rhr = REST_HR + strain * 2.4 + math.sin(index / 9.0) * 1.4 + rng.uniform(-1.5, 1.5)
        vo2 = 51.0 + index * 0.022 + rng.uniform(-0.25, 0.25)

        store.save_daily(
            day,
            {
                "date": day.isoformat(),
                "sleep_total_s": round(sleep_total),
                "sleep_deep_s": round(deep),
                "sleep_light_s": round(light),
                "sleep_rem_s": round(rem),
                "sleep_awake_s": round(awake),
                "sleep_score": round(rng.uniform(68, 92)),
                "hrv_last_night": round(hrv, 1),
                "hrv_7d": round(hrv + rng.uniform(-2, 2), 1),
                "hrv_baseline_low": 52.0,
                "hrv_baseline_high": 72.0,
                "hrv_status": "BALANCED",
                "resting_hr": round(rhr),
                "vo2max": round(vo2, 1),
                "vo2max_running": round(vo2, 1),
                "garmin_fitness": None,
            },
        )
        days += 1
        day += dt.timedelta(days=1)

    store.save_predictions(
        {
            "date": today.isoformat(),
            "time_5k_s": 1178,
            "time_10k_s": 2456,
            "time_half_s": 5424,
            "time_marathon_s": 11460,
        }
    )
    store.update_meta(
        athlete_name="Demo-Läufer",
        synced_at=dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        demo=True,
    )
    return {"activities": len(activities), "days": days}


def demo_plan_text(today: dt.date | None = None, weeks: int = 8) -> str:
    """Einen Plan erzeugen, der auf den Demo-Zeitraum passt."""

    today = today or dt.date.today()
    monday = today - dt.timedelta(days=today.weekday())
    start = monday - dt.timedelta(days=(weeks - 2) * 7)

    profile = [
        ("rest", 0, None),
        ("easy", 0.16, 360),
        ("intervals", 0.20, 285),
        ("easy", 0.16, 360),
        ("rest", 0, None),
        ("easy", 0.18, 330),
        ("long", 0.30, 345),
    ]
    focus = ["Grundlage", "Umfang", "Umfang", "Entlastung", "Schlüsselwoche",
             "Höchster Umfang", "Taper", "Rennwoche"]

    lines = ["[plan]", f'start_date = "{start.isoformat()}"', 'name = "Demo-Aufbau"', ""]
    for week_index in range(weeks):
        week_km = WEEK_KM[min(len(WEEK_KM) - 1, week_index)]
        total = sum(int(week_km * 1000 * share) for _, share, _ in profile)
        lines += [
            "[[week]]",
            f"number = {week_index + 1}",
            f'focus = "{focus[week_index % len(focus)]}"',
            f"target_distance_m = {total}",
            "",
        ]
        for weekday, (kind, share, pace) in enumerate(profile):
            day = start + dt.timedelta(days=week_index * 7 + weekday)
            lines += ["[[session]]", f'date = "{day.isoformat()}"', f'type = "{kind}"']
            if share:
                lines.append(f"distance_m = {int(week_km * 1000 * share)}")
            if pace:
                lines.append(f"pace_s_per_km = {pace}")
            if kind == "intervals":
                lines += ["warmup_m = 3000", "reps = 5", "rep_distance_m = 1000",
                          "rep_pace_s_per_km = 262", "recovery_s = 120", "cooldown_m = 2000"]
            lines.append("")
    return "\n".join(lines)


def write_demo_plan(path: Path | str, today: dt.date | None = None) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(demo_plan_text(today), encoding="utf-8")
    return target
