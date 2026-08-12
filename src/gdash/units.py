"""Einheiten und Formatierung für die Python-Seite.

Das Dashboard rechnet im Browser um; der MCP-Server braucht dieselbe Logik,
damit Claude Zahlen in der Einheit bekommt, nach der gefragt wurde.
"""

from __future__ import annotations

import datetime as dt
from typing import Any, Sequence

METERS_PER = {"km": 1000.0, "mi": 1609.344}
PACE_FACTOR = {"km": 1.0, "mi": 1.609344}


def clean(unit: str | None) -> str:
    text = str(unit or "km").strip().lower()
    return "mi" if text in {"mi", "mile", "miles", "imperial"} else "km"


def distance(meters: float | None, unit: str = "km", digits: int = 2) -> float | None:
    if meters is None:
        return None
    return round(float(meters) / METERS_PER[clean(unit)], digits)


def fmt_distance(meters: float | None, unit: str = "km", digits: int = 1) -> str:
    unit = clean(unit)
    value = distance(meters, unit, digits)
    return "–" if value is None else f"{value:.{digits}f} {unit}".replace(".", ",")


def fmt_pace(sec_per_km: float | None, unit: str = "km") -> str:
    if not sec_per_km or sec_per_km <= 0:
        return "–"
    unit = clean(unit)
    total = int(round(float(sec_per_km) * PACE_FACTOR[unit]))
    return f"{total // 60}:{total % 60:02d}/{unit}"


def fmt_duration(seconds: float | None) -> str:
    if seconds is None:
        return "–"
    total = int(round(float(seconds)))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def fmt_hours_minutes(seconds: float | None) -> str:
    if seconds is None:
        return "–"
    total = int(round(float(seconds) / 60))
    hours, minutes = divmod(total, 60)
    return f"{hours} h {minutes} min" if hours else f"{minutes} min"


def fmt_number(value: Any, digits: int = 1) -> str:
    if value is None:
        return "–"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if float(number).is_integer() and digits == 0:
        return str(int(number))
    return f"{number:.{digits}f}".replace(".", ",")


def fmt_date(value: Any) -> str:
    if isinstance(value, (dt.date, dt.datetime)):
        return value.strftime("%d.%m.%Y")
    text = str(value or "")
    try:
        return dt.date.fromisoformat(text[:10]).strftime("%d.%m.%Y")
    except ValueError:
        return text or "–"


def fmt_value(entry: dict[str, Any], unit: str = "km") -> str:
    """Einen typisierten Empfehlungswert ausformulieren."""

    kind = entry.get("kind")
    value = entry.get("v")
    if kind == "distance":
        return fmt_distance(value, unit)
    if kind == "pace":
        return fmt_pace(value, unit)
    if kind == "percent":
        digits = 1 if value is not None and abs(float(value)) < 10 else 0
        return f"{fmt_number(value, digits)} %"
    if kind == "duration":
        return fmt_hours_minutes(value)
    if kind == "date":
        return fmt_date(value)
    suffix = f" {entry['unit']}" if entry.get("unit") else ""
    digits = 0 if isinstance(value, int) else 1
    return fmt_number(value, digits) + suffix


def fill(template: str, values: Sequence[dict[str, Any]], unit: str = "km") -> str:
    """``{0}``-Platzhalter in einem Empfehlungstext ersetzen."""

    out = str(template or "")
    for index, entry in enumerate(values or []):
        out = out.replace("{" + str(index) + "}", fmt_value(entry, unit))
    return out


SESSION_NAMES = {
    "rest": "Ruhetag",
    "off": "Ruhetag",
    "recovery": "Regeneration",
    "easy": "Lockerer Dauerlauf",
    "long": "Long Run",
    "tempo": "Tempolauf",
    "intervals": "Intervalle",
    "race": "Wettkampf",
    "cross": "Alternativtraining",
}


def fmt_short_distance(meters: float | None, unit: str = "km") -> str:
    if meters is None:
        return "–"
    unit = clean(unit)
    if unit == "km":
        if meters < 2000:
            return f"{int(round(meters))} m"
        return fmt_distance(meters, "km", 1)
    miles = meters / METERS_PER["mi"]
    return fmt_distance(meters, "mi", 2 if miles < 1 else 1)


def session_text(session: dict[str, Any] | None, unit: str = "km") -> str:
    """Dieselbe Formulierung wie im Dashboard, für Claude."""

    if not session:
        return "Keine Einheit geplant."
    kind = str(session.get("type") or "easy")
    if kind in {"rest", "off"}:
        return "Ruhetag – keine Einheit geplant."
    if kind == "cross":
        extra = f" über {fmt_duration(session.get('duration_s'))}" if session.get("duration_s") else ""
        return f"Alternativtraining{extra}."

    parts: list[str] = []
    if session.get("warmup_m"):
        parts.append(f"{fmt_short_distance(session['warmup_m'], unit)} einlaufen")

    if kind == "intervals" and session.get("reps") and session.get("rep_distance_m"):
        core = f"{int(session['reps'])} × {fmt_short_distance(session['rep_distance_m'], unit)}"
        if session.get("rep_pace_s_per_km"):
            core += f" bei {fmt_pace(session['rep_pace_s_per_km'], unit)}"
        if session.get("recovery_s"):
            core += f" mit {fmt_duration(session['recovery_s'])} Trabpause"
        parts.append(core)
    elif session.get("steady_m"):
        steady = f"{fmt_short_distance(session['steady_m'], unit)} am Stück"
        if session.get("steady_pace_s_per_km"):
            steady += f" bei {fmt_pace(session['steady_pace_s_per_km'], unit)}"
        parts.append(steady)
    elif session.get("distance_m"):
        body = fmt_distance(session["distance_m"], unit)
        if session.get("pace_s_per_km"):
            body += f" bei {fmt_pace(session['pace_s_per_km'], unit)}"
        parts.append(body)

    if session.get("cooldown_m"):
        parts.append(f"{fmt_short_distance(session['cooldown_m'], unit)} auslaufen")

    label = SESSION_NAMES.get(kind, kind)
    if not parts:
        return f"{label}."
    if kind in {"easy", "long", "recovery", "race"}:
        return f"{label} über {', '.join(parts)}."
    return f"{label}: {', '.join(parts)}."
