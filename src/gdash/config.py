"""Konfiguration laden.

Eine TOML-Datei, feste Defaults für alles. Absichtlich ohne Zugangsdaten —
die Anmeldung läuft über die Tokens in ``~/.garminconnect``.
"""

from __future__ import annotations

import datetime as dt
import os
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

try:  # Python 3.11+
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - nur auf 3.10
    import tomli as tomllib  # type: ignore[no-redef]

DEFAULT_CONFIG_NAMES = ("config.toml", "config.example.toml")


@dataclass(frozen=True)
class AthleteConfig:
    name: str = ""
    max_hr: int = 190
    threshold_hr: int = 168
    resting_hr: int = 50


@dataclass(frozen=True)
class RaceConfig:
    name: str = ""
    date: dt.date | None = None
    distance_m: float = 42195.0
    goal_time_s: int = 0


@dataclass(frozen=True)
class EffortConfig:
    easy_max_ratio: float = 0.05
    hard_min_ratio: float = 0.25
    target_easy_share: float = 0.80


@dataclass(frozen=True)
class LoadConfig:
    fitness_days: int = 42
    fatigue_days: int = 7


@dataclass(frozen=True)
class AnalysisConfig:
    long_run_min_s: int = 4200
    decoupling_warn_pct: float = 5.0
    history_weeks: int = 12
    runs_window_days: int = 28


@dataclass(frozen=True)
class FetchConfig:
    backfill_days: int = 120
    refetch_recent_days: int = 3


@dataclass(frozen=True)
class McpConfig:
    transport: str = "stdio"
    host: str = "127.0.0.1"
    port: int = 8765
    path: str = "/mcp"


@dataclass(frozen=True)
class Config:
    root: Path = field(default_factory=Path.cwd)
    source: Path | None = None
    athlete: AthleteConfig = field(default_factory=AthleteConfig)
    race: RaceConfig = field(default_factory=RaceConfig)
    effort: EffortConfig = field(default_factory=EffortConfig)
    load: LoadConfig = field(default_factory=LoadConfig)
    analysis: AnalysisConfig = field(default_factory=AnalysisConfig)
    fetch: FetchConfig = field(default_factory=FetchConfig)
    mcp: McpConfig = field(default_factory=McpConfig)
    default_unit: str = "km"
    data_dir: Path = Path("data")
    output: Path = Path("out/dashboard.html")
    plan_path: Path = Path("plan.toml")
    watch_interval_s: int = 600

    def resolve(self, p: Path | str) -> Path:
        p = Path(p)
        return p if p.is_absolute() else (self.root / p)

    @property
    def data_path(self) -> Path:
        return self.resolve(self.data_dir)

    @property
    def output_path(self) -> Path:
        return self.resolve(self.output)

    @property
    def plan_file(self) -> Path:
        return self.resolve(self.plan_path)

    def with_unit(self, unit: str) -> "Config":
        return replace(self, default_unit=_clean_unit(unit))


def _clean_unit(value: Any) -> str:
    text = str(value or "km").strip().lower()
    if text in {"mi", "mile", "miles", "imperial"}:
        return "mi"
    return "km"


def _parse_date(value: Any) -> dt.date | None:
    if value in (None, ""):
        return None
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    return dt.date.fromisoformat(str(value).strip())


def find_config(explicit: Path | str | None = None, start: Path | None = None) -> Path | None:
    """Erste passende Konfigurationsdatei suchen.

    Reihenfolge: expliziter Pfad, ``$GDASH_CONFIG``, dann ``config.toml`` bzw.
    ``config.example.toml`` im Start- und in jedem Elternverzeichnis.
    """

    if explicit:
        p = Path(explicit).expanduser()
        return p if p.exists() else None

    env = os.environ.get("GDASH_CONFIG")
    if env:
        p = Path(env).expanduser()
        if p.exists():
            return p

    here = (start or Path.cwd()).resolve()
    for directory in [here, *here.parents]:
        for name in DEFAULT_CONFIG_NAMES:
            candidate = directory / name
            if candidate.exists():
                return candidate
    return None


def load_config(path: Path | str | None = None, start: Path | None = None) -> Config:
    """Konfiguration laden; ohne Datei gelten reine Defaults im CWD."""

    found = find_config(path, start=start)
    if found is None:
        return Config(root=(start or Path.cwd()).resolve())

    with open(found, "rb") as fh:
        raw: dict[str, Any] = tomllib.load(fh)

    root = found.resolve().parent
    athlete_raw = raw.get("athlete", {}) or {}
    race_raw = raw.get("race", {}) or {}
    effort_raw = raw.get("effort", {}) or {}
    load_raw = raw.get("load", {}) or {}
    analysis_raw = raw.get("analysis", {}) or {}
    paths_raw = raw.get("paths", {}) or {}
    fetch_raw = raw.get("fetch", {}) or {}
    watch_raw = raw.get("watch", {}) or {}
    mcp_raw = raw.get("mcp", {}) or {}
    units_raw = raw.get("units", {}) or {}

    defaults = Config()
    return Config(
        root=root,
        source=found.resolve(),
        athlete=AthleteConfig(
            name=str(athlete_raw.get("name", "") or ""),
            max_hr=int(athlete_raw.get("max_hr") or defaults.athlete.max_hr),
            threshold_hr=int(athlete_raw.get("threshold_hr") or defaults.athlete.threshold_hr),
            resting_hr=int(athlete_raw.get("resting_hr") or defaults.athlete.resting_hr),
        ),
        race=RaceConfig(
            name=str(race_raw.get("name", "") or ""),
            date=_parse_date(race_raw.get("date")),
            distance_m=float(race_raw.get("distance_m") or defaults.race.distance_m),
            goal_time_s=int(race_raw.get("goal_time_s") or 0),
        ),
        effort=EffortConfig(
            easy_max_ratio=float(effort_raw.get("easy_max_ratio", defaults.effort.easy_max_ratio)),
            hard_min_ratio=float(effort_raw.get("hard_min_ratio", defaults.effort.hard_min_ratio)),
            target_easy_share=float(
                effort_raw.get("target_easy_share", defaults.effort.target_easy_share)
            ),
        ),
        load=LoadConfig(
            fitness_days=int(load_raw.get("fitness_days") or defaults.load.fitness_days),
            fatigue_days=int(load_raw.get("fatigue_days") or defaults.load.fatigue_days),
        ),
        analysis=AnalysisConfig(
            long_run_min_s=int(analysis_raw.get("long_run_min_s") or defaults.analysis.long_run_min_s),
            decoupling_warn_pct=float(
                analysis_raw.get("decoupling_warn_pct", defaults.analysis.decoupling_warn_pct)
            ),
            history_weeks=int(analysis_raw.get("history_weeks") or defaults.analysis.history_weeks),
            runs_window_days=int(
                analysis_raw.get("runs_window_days") or defaults.analysis.runs_window_days
            ),
        ),
        fetch=FetchConfig(
            backfill_days=int(fetch_raw.get("backfill_days") or defaults.fetch.backfill_days),
            refetch_recent_days=int(
                fetch_raw.get("refetch_recent_days", defaults.fetch.refetch_recent_days)
            ),
        ),
        mcp=McpConfig(
            transport=str(mcp_raw.get("transport", defaults.mcp.transport) or "stdio").lower(),
            host=str(mcp_raw.get("host", defaults.mcp.host) or defaults.mcp.host),
            port=int(mcp_raw.get("port") or defaults.mcp.port),
            path=str(mcp_raw.get("path", defaults.mcp.path) or defaults.mcp.path),
        ),
        default_unit=_clean_unit(units_raw.get("default", defaults.default_unit)),
        data_dir=Path(paths_raw.get("data_dir", defaults.data_dir)),
        output=Path(paths_raw.get("output", defaults.output)),
        plan_path=Path(paths_raw.get("plan", defaults.plan_path)),
        watch_interval_s=int(watch_raw.get("interval_s") or defaults.watch_interval_s),
    )
