"""Empfehlungen ableiten — gerankt, und immer mit den Zahlen dahinter.

Jede Regel liefert einen Eintrag mit Schweregrad, Kurztext und den Werten, aus
denen der Text entstanden ist. Texte enthalten Platzhalter ``{0}``, ``{1}``,
die erst im Browser mit der aktiven Einheit gefüllt werden — sonst würde der
km/mi-Schalter an den Empfehlungen vorbeigehen.
"""

from __future__ import annotations

import datetime as dt
from typing import Any, Sequence

from .metrics import EASY, HARD, mean, parse_date

# Schweregrade bilden direkt auf die Status-Farben des Dashboards ab.
CRITICAL, SERIOUS, WARNING, GOOD = 4, 3, 2, 1


def val(kind: str, value: Any, **extra: Any) -> dict[str, Any]:
    """Ein typisierter Wert für einen Textplatzhalter."""

    return {"kind": kind, "v": value, **extra}


def _tip(
    key: str,
    severity: int,
    title: str,
    text: str,
    values: Sequence[dict[str, Any]] = (),
    *,
    tab: str = "today",
    rank: float = 0.0,
) -> dict[str, Any]:
    return {
        "key": key,
        "severity": severity,
        "title": title,
        "text": text,
        "values": list(values),
        "tab": tab,
        "rank": rank,
    }


# --------------------------------------------------------------------------
# Regeln
# --------------------------------------------------------------------------


def _form_rules(load: Sequence[dict[str, Any]], days_to_race: int | None) -> list[dict[str, Any]]:
    if not load:
        return []
    now = load[-1]
    form = float(now.get("form") or 0.0)
    fitness = float(now.get("fitness") or 0.0)
    fatigue = float(now.get("fatigue") or 0.0)
    out: list[dict[str, Any]] = []

    if form <= -30:
        out.append(
            _tip(
                "form_deep_hole",
                CRITICAL,
                "Ein paar Tage zurückschalten",
                "Die Form steht bei {0}: die Fatigue ({1}) liegt deutlich vor der Fitness ({2}). "
                "Zwei bis drei lockere Tage holen mehr heraus als die nächste harte Einheit.",
                [val("number", round(form, 1)), val("number", round(fatigue, 1)), val("number", round(fitness, 1))],
                tab="fitness",
                rank=abs(form),
            )
        )
    elif form <= -20:
        out.append(
            _tip(
                "form_loaded",
                SERIOUS,
                "Du trägst gerade viel Last",
                "Form {0}, Fatigue {1} gegen Fitness {2}. Das ist ein normaler Belastungsblock — "
                "aber der nächste lockere Tag sollte wirklich locker sein.",
                [val("number", round(form, 1)), val("number", round(fatigue, 1)), val("number", round(fitness, 1))],
                tab="fitness",
                rank=abs(form),
            )
        )
    elif form >= 20 and (days_to_race is None or days_to_race > 21):
        out.append(
            _tip(
                "form_stale",
                WARNING,
                "Viel Frische, wenig Reiz",
                "Die Form liegt bei {0} und die Fitness ist zuletzt nicht gestiegen ({1}). "
                "Du verträgst gerade mehr, als du machst.",
                [val("number", round(form, 1)), val("number", round(fitness, 1))],
                tab="fitness",
                rank=form,
            )
        )
    elif days_to_race is not None and 0 <= days_to_race <= 10 and form >= 5:
        out.append(
            _tip(
                "form_race_ready",
                GOOD,
                "Der Taper greift",
                "Form {0} bei Fitness {1} — genau die Richtung, die man {2} Tage vor dem Start sehen will.",
                [
                    val("number", round(form, 1)),
                    val("number", round(fitness, 1)),
                    val("number", days_to_race),
                ],
                tab="fitness",
                rank=form,
            )
        )
    return out


def _ramp_rule(ramp: float | None, weeks: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    if ramp is None or len(weeks) < 3:
        return []
    last, previous = weeks[-2], weeks[-3]
    values = [
        val("percent", ramp),
        val("distance", previous.get("distance_m") or 0.0),
        val("distance", last.get("distance_m") or 0.0),
    ]
    if ramp >= 15:
        return [
            _tip(
                "ramp_steep",
                SERIOUS,
                "Der Umfang steigt zu schnell",
                "Plus {0} in einer Woche ({1} → {2}). Über zehn Prozent pro Woche fangen die "
                "Verletzungsrisiken an mitzuwachsen.",
                values,
                tab="fitness",
                rank=ramp,
            )
        ]
    if ramp >= 10:
        return [
            _tip(
                "ramp_watch",
                WARNING,
                "Umfangssprung im Blick behalten",
                "Plus {0} zur Vorwoche ({1} → {2}). Noch im Rahmen, aber die nächste Woche "
                "sollte nicht genauso zulegen.",
                values,
                tab="fitness",
                rank=ramp,
            )
        ]
    if ramp <= -25:
        return [
            _tip(
                "ramp_drop",
                WARNING,
                "Der Umfang ist eingebrochen",
                "Minus {0} zur Vorwoche ({1} → {2}). Wenn das keine geplante Entlastung war, "
                "fehlt hier gerade Grundlage.",
                [val("percent", abs(ramp)), values[1], values[2]],
                tab="fitness",
                rank=abs(ramp),
            )
        ]
    return []


def _easy_share_rule(distribution: dict[str, Any], target: float) -> list[dict[str, Any]]:
    total = float(distribution.get("total_distance_m") or 0.0)
    if total <= 0:
        return []
    share = float(distribution.get("share_distance", {}).get(EASY) or 0.0)
    hard_share = float(distribution.get("share_distance", {}).get(HARD) or 0.0)
    if share >= target:
        return []
    gap = target - share
    severity = SERIOUS if gap >= 0.15 else WARNING
    return [
        _tip(
            "easy_not_easy",
            severity,
            "Deine lockeren Tage sind nicht locker genug",
            "Nur {0} deines Volumens lagen im lockeren Bereich, angepeilt sind {1}. "
            "{2} liefen hart. Das Mittelfeld kostet Erholung, ohne den harten Reiz zu setzen.",
            [val("percent", share * 100), val("percent", target * 100), val("percent", hard_share * 100)],
            tab="effort",
            rank=gap * 100,
        )
    ]


def _hrv_rule(recovery: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    recent = [r for r in recovery if r.get("hrv") is not None][-3:]
    if len(recent) < 2:
        return []
    below = [
        r
        for r in recent
        if r.get("hrv_baseline_low") is not None and float(r["hrv"]) < float(r["hrv_baseline_low"])
    ]
    if len(below) < 2:
        return []
    last = recent[-1]
    return [
        _tip(
            "hrv_below_baseline",
            SERIOUS,
            "HRV liegt unter deinem Normalbereich",
            "Zuletzt {0} ms gegen eine Untergrenze von {1} ms, und das an {2} der letzten drei Tage. "
            "Der Körper meldet Erholungsbedarf, bevor die Beine es tun.",
            [
                val("number", round(float(last["hrv"]), 1), unit="ms"),
                val("number", round(float(last["hrv_baseline_low"]), 1), unit="ms"),
                val("number", len(below)),
            ],
            tab="recovery",
            rank=float(last["hrv_baseline_low"]) - float(last["hrv"]),
        )
    ]


def _rhr_rule(recovery: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    values = [r.get("resting_hr") for r in recovery if r.get("resting_hr") is not None]
    if len(values) < 10:
        return []
    current = float(values[-1])
    reference = mean(float(v) for v in values[-31:-1])
    if reference is None:
        return []
    delta = current - reference
    if delta < 3:
        return []
    return [
        _tip(
            "rhr_elevated",
            SERIOUS if delta >= 5 else WARNING,
            "Ruhepuls liegt über deinem Schnitt",
            "{0} bpm heute gegen {1} bpm im Monatsmittel, also {2} bpm darüber. Klassisch für "
            "Restermüdung, beginnende Infekte oder schlechten Schlaf.",
            [
                val("number", round(current)),
                val("number", round(reference, 1)),
                val("number", round(delta, 1)),
            ],
            tab="recovery",
            rank=delta,
        )
    ]


def _sleep_rule(recovery: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    nights = [r.get("sleep_total_s") for r in recovery[-7:] if r.get("sleep_total_s")]
    if len(nights) < 4:
        return []
    average = mean(float(v) for v in nights)
    if average is None or average >= 7 * 3600:
        return []
    return [
        _tip(
            "sleep_debt",
            WARNING if average >= 6.5 * 3600 else SERIOUS,
            "Zu wenig Schlaf für den Umfang",
            "Im Sieben-Tage-Schnitt {0} pro Nacht. Unter sieben Stunden verlangsamt sich die "
            "Anpassung genau dann, wenn du sie brauchst.",
            [val("duration", round(average))],
            tab="recovery",
            rank=(7 * 3600 - average) / 600,
        )
    ]


def _decoupling_rule(points: Sequence[dict[str, Any]], warn_pct: float) -> list[dict[str, Any]]:
    graded = [p for p in points if p.get("decoupling_pct") is not None]
    if not graded:
        return []
    last = graded[-1]
    value = float(last["decoupling_pct"])
    if value <= warn_pct:
        return []
    return [
        _tip(
            "decoupling_high",
            WARNING if value <= warn_pct * 2 else SERIOUS,
            "Die Herzfrequenz driftet im Long Run",
            "Letzter langer Lauf: {0} Entkopplung, HF von {1} auf {2} bpm bei gehaltenem Tempo. "
            "Ein Zeichen, dass die Grundlagenausdauer für diese Länge noch nicht trägt.",
            [
                val("percent", value),
                val("number", round(float(last.get("first_half_hr") or 0))),
                val("number", round(float(last.get("second_half_hr") or 0))),
            ],
            tab="effort",
            rank=value,
        )
    ]


def _vo2max_rule(recovery: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    values = [(r["date"], float(r["vo2max"])) for r in recovery if r.get("vo2max") is not None]
    if len(values) < 20:
        return []
    current = values[-1][1]
    earlier = values[0][1]
    delta = current - earlier
    if delta <= -1.0:
        return [
            _tip(
                "vo2max_down",
                WARNING,
                "VO₂max zeigt nach unten",
                "Von {0} auf {1} über den betrachteten Zeitraum, also {2} Punkte. Meist Folge von "
                "zu wenig Intensität oder zu viel Restermüdung.",
                [
                    val("number", round(earlier, 1)),
                    val("number", round(current, 1)),
                    val("number", round(delta, 1)),
                ],
                tab="recovery",
                rank=abs(delta) * 5,
            )
        ]
    if delta >= 1.0:
        return [
            _tip(
                "vo2max_up",
                GOOD,
                "VO₂max steigt",
                "Von {0} auf {1}, also {2} Punkte im betrachteten Zeitraum. Was du machst, funktioniert.",
                [
                    val("number", round(earlier, 1)),
                    val("number", round(current, 1)),
                    val("number", round(delta, 1)),
                ],
                tab="recovery",
                rank=delta,
            )
        ]
    return []


def _plan_rules(
    adherence: dict[str, Any] | None, days_to_race: int | None
) -> list[dict[str, Any]]:
    if not adherence or adherence.get("ratio") is None:
        return []
    ratio = float(adherence["ratio"])
    if ratio >= 0.85:
        return []
    return [
        _tip(
            "plan_behind",
            SERIOUS if ratio < 0.7 else WARNING,
            "Du liegst hinter dem Plan",
            "Bisher {0} von geplanten {1} gelaufen, das sind {2} des Solls. "
            "{3} Einheiten stehen als verpasst im Kalender.",
            [
                val("distance", adherence.get("actual_distance_m") or 0.0),
                val("distance", adherence.get("planned_distance_m") or 0.0),
                val("percent", ratio * 100),
                val("number", adherence.get("sessions_missed") or 0),
            ],
            tab="plan",
            rank=(0.85 - ratio) * 100,
        )
    ]


def _long_run_rule(
    runs: Sequence[dict[str, Any]], *, long_run_min_s: int, today: dt.date
) -> list[dict[str, Any]]:
    cutoff = today - dt.timedelta(days=14)
    recent_long = [
        r
        for r in runs
        if float(r.get("duration_s") or 0) >= long_run_min_s
        and (parse_date(r.get("date")) or dt.date.min) >= cutoff
    ]
    if recent_long:
        return []
    all_long = [r for r in runs if float(r.get("duration_s") or 0) >= long_run_min_s]
    if not all_long:
        return []
    last_day = max(parse_date(r.get("date")) or dt.date.min for r in all_long)
    gap = (today - last_day).days
    return [
        _tip(
            "long_run_gap",
            WARNING,
            "Der letzte lange Lauf ist eine Weile her",
            "{0} Tage seit dem letzten Long Run ({1} am {2}). Für Halbmarathon und länger ist "
            "das die Einheit, die man nicht ausfallen lässt.",
            [
                val("number", gap),
                val("distance", max(all_long, key=lambda r: str(r.get("date"))).get("distance_m") or 0.0),
                val("date", last_day.isoformat()),
            ],
            tab="plan",
            rank=float(gap),
        )
    ]


def _taper_rule(
    weeks: Sequence[dict[str, Any]], days_to_race: int | None
) -> list[dict[str, Any]]:
    if days_to_race is None or not (0 <= days_to_race <= 14) or len(weeks) < 3:
        return []
    last, previous = weeks[-2], weeks[-3]
    last_km = float(last.get("distance_m") or 0.0)
    prev_km = float(previous.get("distance_m") or 0.0)
    if prev_km <= 0 or last_km <= prev_km * 0.85:
        return []
    return [
        _tip(
            "taper_missing",
            SERIOUS,
            "Der Taper hat noch nicht begonnen",
            "Noch {0} Tage bis zum Start, und die letzte Woche lag mit {1} praktisch auf dem "
            "Niveau der Vorwoche ({2}). Jetzt Umfang runter, Intensität kurz halten.",
            [
                val("number", days_to_race),
                val("distance", last_km),
                val("distance", prev_km),
            ],
            tab="plan",
            rank=100.0,
        )
    ]


# --------------------------------------------------------------------------
# Zusammenbau
# --------------------------------------------------------------------------


def build(
    *,
    load: Sequence[dict[str, Any]],
    weeks: Sequence[dict[str, Any]],
    ramp: float | None,
    distribution: dict[str, Any],
    recovery: Sequence[dict[str, Any]],
    decoupling: Sequence[dict[str, Any]],
    runs: Sequence[dict[str, Any]],
    adherence: dict[str, Any] | None,
    target_easy_share: float,
    decoupling_warn_pct: float,
    long_run_min_s: int,
    days_to_race: int | None,
    today: dt.date,
) -> list[dict[str, Any]]:
    """Alle Regeln laufen lassen und nach Dringlichkeit sortieren."""

    tips: list[dict[str, Any]] = []
    tips += _form_rules(load, days_to_race)
    tips += _ramp_rule(ramp, weeks)
    tips += _easy_share_rule(distribution, target_easy_share)
    tips += _hrv_rule(recovery)
    tips += _rhr_rule(recovery)
    tips += _sleep_rule(recovery)
    tips += _decoupling_rule(decoupling, decoupling_warn_pct)
    tips += _vo2max_rule(recovery)
    tips += _plan_rules(adherence, days_to_race)
    tips += _long_run_rule(runs, long_run_min_s=long_run_min_s, today=today)
    tips += _taper_rule(weeks, days_to_race)

    if not any(t["severity"] >= WARNING for t in tips):
        tips.append(
            _tip(
                "all_clear",
                GOOD,
                "Nichts, was gerade Aufmerksamkeit braucht",
                "Belastung, Erholung und Plan passen zusammen. Weitermachen wie bisher.",
                [],
                tab="today",
                rank=0.0,
            )
        )

    tips.sort(key=lambda t: (-t["severity"], -t["rank"]))
    return tips
