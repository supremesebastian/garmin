"""Lokaler JSON-Cache.

Garmin wird einmal gefragt, danach liegt alles auf der Platte. Das macht den
Rebuild schnell genug, um ihn alle zehn Minuten laufen zu lassen, und erlaubt
Arbeiten am Dashboard ohne Netz.

Layout unter ``data/``::

    meta.json                Zeitstempel, letzte Aktivitäts-ID, Profil
    activities.json          Zusammenfassungen, Schlüssel ist die Aktivitäts-ID
    predictions.json         Garmins Wettkampfprognosen
    daily/2026-08-11.json    Tageswerte (Schlaf, HRV, RHR, VO2max, Status)
    detail/1234567.json      HF-Zonen und Verlaufsdaten einer Aktivität
"""

from __future__ import annotations

import datetime as dt
import json
import os
import tempfile
from pathlib import Path
from typing import Any


def _atomic_write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"), default=str)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _read_json(path: Path, fallback: Any) -> Any:
    if not path.exists():
        return fallback
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (json.JSONDecodeError, OSError):
        # Ein halb geschriebener Cache-Eintrag darf den Build nicht killen.
        return fallback


class Store:
    """Dateibasierter Cache. Kein Zustand außer dem Wurzelverzeichnis."""

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)
        self.daily_dir = self.root / "daily"
        self.detail_dir = self.root / "detail"

    # ---------------------------------------------------------------- meta

    @property
    def meta_path(self) -> Path:
        return self.root / "meta.json"

    def meta(self) -> dict[str, Any]:
        return _read_json(self.meta_path, {})

    def update_meta(self, **values: Any) -> dict[str, Any]:
        meta = self.meta()
        meta.update(values)
        _atomic_write(self.meta_path, meta)
        return meta

    def touch_sync(self, last_activity_id: str | int | None = None) -> None:
        values: dict[str, Any] = {"synced_at": dt.datetime.now().astimezone().isoformat()}
        if last_activity_id is not None:
            values["last_activity_id"] = str(last_activity_id)
        self.update_meta(**values)

    # ---------------------------------------------------------- activities

    @property
    def activities_path(self) -> Path:
        return self.root / "activities.json"

    def activities(self) -> dict[str, dict[str, Any]]:
        data = _read_json(self.activities_path, {})
        return data if isinstance(data, dict) else {}

    def save_activities(self, activities: dict[str, dict[str, Any]]) -> None:
        _atomic_write(self.activities_path, activities)

    def merge_activities(self, incoming: list[dict[str, Any]]) -> int:
        """Neue Aktivitäten einmischen. Gibt die Anzahl neuer IDs zurück."""

        known = self.activities()
        added = 0
        for item in incoming:
            key = str(item.get("activityId") or "").strip()
            if not key:
                continue
            if key not in known:
                added += 1
            known[key] = item
        self.save_activities(known)
        return added

    # -------------------------------------------------------------- detail

    def detail_path(self, activity_id: str | int) -> Path:
        return self.detail_dir / f"{activity_id}.json"

    def detail(self, activity_id: str | int) -> dict[str, Any] | None:
        data = _read_json(self.detail_path(activity_id), None)
        return data if isinstance(data, dict) else None

    def save_detail(self, activity_id: str | int, payload: dict[str, Any]) -> None:
        _atomic_write(self.detail_path(activity_id), payload)

    def has_detail(self, activity_id: str | int) -> bool:
        return self.detail_path(activity_id).exists()

    # --------------------------------------------------------------- daily

    def daily_path(self, day: dt.date | str) -> Path:
        key = day.isoformat() if isinstance(day, dt.date) else str(day)
        return self.daily_dir / f"{key}.json"

    def daily(self, day: dt.date | str) -> dict[str, Any] | None:
        data = _read_json(self.daily_path(day), None)
        return data if isinstance(data, dict) else None

    def save_daily(self, day: dt.date | str, payload: dict[str, Any]) -> None:
        _atomic_write(self.daily_path(day), payload)

    def has_daily(self, day: dt.date | str) -> bool:
        return self.daily_path(day).exists()

    def all_daily(self) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        if not self.daily_dir.exists():
            return out
        for path in sorted(self.daily_dir.glob("*.json")):
            data = _read_json(path, None)
            if isinstance(data, dict):
                out[path.stem] = data
        return out

    # --------------------------------------------------------- predictions

    @property
    def predictions_path(self) -> Path:
        return self.root / "predictions.json"

    def predictions(self) -> dict[str, Any]:
        data = _read_json(self.predictions_path, {})
        return data if isinstance(data, dict) else {}

    def save_predictions(self, payload: dict[str, Any]) -> None:
        _atomic_write(self.predictions_path, payload)
