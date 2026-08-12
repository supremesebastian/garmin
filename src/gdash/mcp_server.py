"""MCP-Server auf den abgeleiteten Metriken.

Der Server von Taxuspt liefert Garmin roh. Dieser hier liefert das, was das
Dashboard zeigt: Fitness, Fatigue, Form, die Effort-Verteilung, den
Plan-Abgleich und die fertig formulierten Empfehlungen — damit Claude über
Training reden kann, ohne vorher hundert Rohwerte zusammenzurechnen.

Start als stdio-Server (Claude Desktop, Claude Code) oder auf einem Port::

    python -m gdash.mcp_server                       # stdio
    python -m gdash.mcp_server --transport http      # http://127.0.0.1:8765/mcp
"""

from __future__ import annotations

import argparse
import datetime as dt
import logging
import time
from typing import Any

from . import units
from .cache import Store
from .config import Config, load_config

log = logging.getLogger("gdash.mcp")

# Ein Snapshot wird kurz gehalten: mehrere Tool-Aufrufe in einer Antwort
# sollen nicht jedes Mal den kompletten Cache neu durchrechnen.
SNAPSHOT_TTL_S = 30

_config: Config | None = None
_snapshot: dict[str, Any] | None = None
_snapshot_at: float = 0.0


def _load_server_class():
    """Mit mcp 1.x wie mit 2.x zurechtkommen."""

    try:  # mcp >= 2.0
        from mcp.server import MCPServer  # type: ignore[attr-defined]

        return MCPServer
    except ImportError:
        pass
    try:  # mcp 1.x
        from mcp.server.fastmcp import FastMCP

        return FastMCP
    except ImportError as exc:  # pragma: no cover
        raise SystemExit(
            "Das Paket 'mcp' fehlt. Installieren mit: pip install 'gdash[mcp]'  "
            "oder: pip install mcp"
        ) from exc


def config() -> Config:
    global _config
    if _config is None:
        _config = load_config()
    return _config


def snapshot(force: bool = False) -> dict[str, Any]:
    """Aktuelles Datenpaket, kurz zwischengespeichert."""

    global _snapshot, _snapshot_at
    now = time.time()
    if force or _snapshot is None or (now - _snapshot_at) > SNAPSHOT_TTL_S:
        from .snapshot import build_snapshot

        cfg = config()
        _snapshot = build_snapshot(cfg, Store(cfg.data_path))
        _snapshot_at = now
    return _snapshot


def _unit(value: str | None) -> str:
    return units.clean(value or config().default_unit)


def _tail(rows: list[dict[str, Any]], days: int | None) -> list[dict[str, Any]]:
    if not days or days <= 0:
        return rows
    return rows[-days:]


def build_server():  # noqa: C901 - eine Registrierung je Tool, bewusst flach
    ServerClass = _load_server_class()
    server = ServerClass(
        name="gdash",
        instructions=(
            "Abgeleitete Trainingsmetriken aus Garmin Connect: Fitness/Fatigue/Form, "
            "Wochenumfang, Effort-Verteilung, Erholungswerte, Plan-Abgleich und gerankte "
            "Empfehlungen. Distanzen kommen in der angefragten Einheit (km oder mi); "
            "Rohwerte im Feld *_m bleiben immer in Metern."
        ),
    )

    @server.tool()
    def dashboard_summary(unit: str | None = None) -> dict[str, Any]:
        """Überblick: Wettkampf-Countdown, die acht Kennzahlen und die wichtigsten Empfehlungen."""

        data = snapshot()
        u = _unit(unit)
        tiles = []
        for tile in data.get("tiles", []):
            value = tile.get("value")
            tiles.append(
                {
                    "key": tile["key"],
                    "label": tile["label"],
                    "value": units.distance(value, u) if tile["kind"] == "distance" else value,
                    "unit": u if tile["kind"] == "distance" else tile["kind"],
                    "delta": tile.get("delta"),
                    "delta_label": tile.get("delta_label"),
                }
            )
        return {
            "generated_at": data.get("generated_at"),
            "synced_at": data.get("synced_at"),
            "today": data.get("today"),
            "athlete": data.get("athlete", {}).get("name"),
            "race": data.get("race"),
            "predictions": data.get("predictions"),
            "tiles": tiles,
            "top_recommendations": [
                {
                    "title": tip["title"],
                    "severity": tip["severity"],
                    "text": units.fill(tip["text"], tip.get("values", []), u),
                }
                for tip in data.get("advice", [])[:3]
            ],
        }

    @server.tool()
    def training_load(days: int = 84) -> dict[str, Any]:
        """Fitness (CTL), Fatigue (ATL) und Form (TSB) als Tagesreihe."""

        data = snapshot()
        series = _tail(list(data.get("load", [])), days)
        current = series[-1] if series else {}
        return {
            "fitness_days": data["settings"]["fitness_days"],
            "fatigue_days": data["settings"]["fatigue_days"],
            "current": current,
            "interpretation": (
                "Form über null heißt frisch, unter null belastet. "
                "Unter −25 ist ein Rückschalten fällig."
            ),
            "series": series,
        }

    @server.tool()
    def recommendations(unit: str | None = None) -> list[dict[str, Any]]:
        """Alle Empfehlungen, nach Dringlichkeit sortiert, mit den zugrunde liegenden Zahlen."""

        data = snapshot()
        u = _unit(unit)
        return [
            {
                "title": tip["title"],
                "severity": tip["severity"],
                "severity_label": {4: "dringend", 3: "wichtig", 2: "beobachten", 1: "passt"}.get(
                    tip["severity"], ""
                ),
                "text": units.fill(tip["text"], tip.get("values", []), u),
                "topic": tip.get("tab"),
                "raw_values": tip.get("values", []),
            }
            for tip in data.get("advice", [])
        ]

    @server.tool()
    def weekly_volume(unit: str | None = None) -> list[dict[str, Any]]:
        """Wochenumfang je Kalenderwoche samt Trendwert."""

        data = snapshot()
        u = _unit(unit)
        return [
            {
                "week_start": week["week_start"],
                "distance": units.distance(week["distance_m"], u),
                "unit": u,
                "duration_s": week["duration_s"],
                "runs": week["runs"],
                "load": week["load"],
                "trend_distance": units.distance(week.get("trend_distance_m"), u),
            }
            for week in data.get("weeks", [])
        ]

    @server.tool()
    def effort_distribution(unit: str | None = None) -> dict[str, Any]:
        """Verteilung des Volumens auf Easy, Moderate und Hard — die Polarisierungsfrage."""

        data = snapshot()
        u = _unit(unit)
        dist = data.get("distribution", {})
        return {
            "threshold_hr": data["settings"]["threshold_hr"],
            "target_easy_share": data["settings"]["target_easy_share"],
            "grades": {
                grade: {
                    "distance": units.distance(dist.get("distance_m", {}).get(grade), u),
                    "unit": u,
                    "share_of_distance": round(dist.get("share_distance", {}).get(grade, 0.0), 3),
                    "share_of_time": round(dist.get("share_time", {}).get(grade, 0.0), 3),
                    "runs": dist.get("count", {}).get(grade, 0),
                }
                for grade in ("easy", "moderate", "hard")
            },
            "ungraded_runs": dist.get("ungraded", 0),
        }

    @server.tool()
    def recovery_metrics(days: int = 28) -> dict[str, Any]:
        """HRV gegen Normalbereich, Ruhepuls, Schlafphasen und VO2max."""

        data = snapshot()
        series = _tail(list(data.get("recovery", [])), days)
        return {
            "series": series,
            "latest": series[-1] if series else {},
            "note": (
                "hrv_baseline_low/high sind Garmins persönlicher Normalbereich. "
                "Schlafwerte in Sekunden."
            ),
        }

    @server.tool()
    def recent_runs(days: int | None = None, unit: str | None = None) -> list[dict[str, Any]]:
        """Die letzten Läufe mit Tempo, Herzfrequenz, Effort-Anteil und Belastung."""

        data = snapshot()
        u = _unit(unit)
        rows = data.get("runs", [])
        if days:
            cutoff = (dt.date.fromisoformat(data["today"]) - dt.timedelta(days=days)).isoformat()
            rows = [row for row in rows if str(row.get("date", "")) >= cutoff]
        return [
            {
                "date": row.get("date"),
                "name": row.get("name"),
                "distance": units.distance(row.get("distance_m"), u),
                "unit": u,
                "duration_s": row.get("duration_s"),
                "pace": units.fmt_pace(row.get("pace_s_per_km"), u),
                "avg_hr": row.get("avg_hr"),
                "max_hr": row.get("max_hr"),
                "hard_time_share": row.get("hard_ratio"),
                "grade": row.get("grade"),
                "training_load": row.get("load"),
            }
            for row in rows
        ]

    @server.tool()
    def long_run_decoupling() -> dict[str, Any]:
        """Aerobes Decoupling der langen Läufe: driftet die Herzfrequenz bei gehaltenem Tempo?"""

        data = snapshot()
        return {
            "warn_above_pct": data["settings"]["decoupling_warn_pct"],
            "long_run_min_s": data["settings"]["long_run_min_s"],
            "points": data.get("decoupling", []),
        }

    @server.tool()
    def plan_status(unit: str | None = None) -> dict[str, Any]:
        """Trainingsplan gegen Realität: Erfüllungsgrad, nächste zehn Tage, Woche für Woche."""

        data = snapshot()
        u = _unit(unit)
        plan = data.get("plan", {})
        if plan.get("missing"):
            return {"missing": True, "hint": "plan.example.toml nach plan.toml kopieren."}

        def describe(row: dict[str, Any]) -> dict[str, Any]:
            return {
                "date": row.get("date"),
                "type": row.get("type"),
                "workout": units.session_text(row, u),
                "planned_distance": units.distance(row.get("distance_m"), u),
                "actual_distance": units.distance(row.get("actual_distance_m"), u),
                "unit": u,
                "status": row.get("status"),
                "note": row.get("note"),
            }

        return {
            "missing": False,
            "name": plan.get("name"),
            "adherence": {
                "planned_distance": units.distance(plan["adherence"].get("planned_distance_m"), u),
                "actual_distance": units.distance(plan["adherence"].get("actual_distance_m"), u),
                "unit": u,
                "ratio": plan["adherence"].get("ratio"),
                "sessions_done": plan["adherence"].get("sessions_done"),
                "sessions_missed": plan["adherence"].get("sessions_missed"),
            },
            "next_10_days": [describe(row) for row in plan.get("upcoming", [])],
            "weeks": plan.get("weeks", []),
        }

    @server.tool()
    def todays_session(unit: str | None = None) -> dict[str, Any]:
        """Was heute ansteht, im Klartext — plus was davon schon gelaufen ist."""

        data = snapshot()
        u = _unit(unit)
        session = data.get("todays_session")
        return {
            "date": data.get("today"),
            "workout": units.session_text(session, u),
            "note": (session or {}).get("note"),
            "status": (session or {}).get("status"),
            "logged_runs": [
                {
                    "name": run.get("name"),
                    "distance": units.distance(run.get("distance_m"), u),
                    "unit": u,
                    "duration_s": run.get("duration_s"),
                    "pace": units.fmt_pace(run.get("pace_s_per_km"), u),
                    "avg_hr": run.get("avg_hr"),
                }
                for run in data.get("todays_runs", [])
            ],
            "next_session": {
                "date": (data.get("next_session") or {}).get("date"),
                "workout": units.session_text(data.get("next_session"), u),
            } if data.get("next_session") else None,
        }

    @server.tool()
    def race_readiness(unit: str | None = None) -> dict[str, Any]:
        """Countdown, Garmins Prognosen und der aktuelle Formstand."""

        data = snapshot()
        u = _unit(unit)
        load = data.get("load", [])
        current = load[-1] if load else {}
        race = data.get("race", {})
        goal = race.get("goal_time_s")
        distance_m = race.get("distance_m") or 0
        return {
            "race": race,
            "goal_pace": units.fmt_pace(goal / (distance_m / 1000), u) if goal and distance_m else None,
            "predictions": data.get("predictions"),
            "form": current.get("form"),
            "fitness": current.get("fitness"),
            "fatigue": current.get("fatigue"),
            "adherence_ratio": (data.get("plan", {}).get("adherence") or {}).get("ratio"),
        }

    @server.tool()
    def refresh_data(full: bool = False) -> dict[str, Any]:
        """Frische Daten von Garmin holen (Tokens aus ~/.garminconnect) und den Cache aktualisieren."""

        from .collect import sync as run_sync

        cfg = config()
        store = Store(cfg.data_path)
        result = run_sync(cfg, store, full=full)
        snapshot(force=True)
        return {
            "new_activities": result.new_activities,
            "updated_details": result.updated_details,
            "daily_days": result.daily_days,
            "errors": result.errors[:10],
        }

    @server.tool()
    def rebuild_dashboard(sync: bool = False) -> dict[str, Any]:
        """Die HTML-Datei neu schreiben und den Pfad zurückgeben."""

        from .build import build

        target, data = build(config(), sync=sync)
        snapshot(force=True)
        return {
            "path": str(target),
            "url": target.resolve().as_uri(),
            "runs_in_window": len(data.get("runs", [])),
        }

    return server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gdash-mcp",
        description="MCP-Server für die abgeleiteten Trainingsmetriken.",
    )
    parser.add_argument("--config", help="Pfad zur config.toml")
    parser.add_argument("--transport", choices=["stdio", "http"], help="Standard: aus der Konfiguration")
    parser.add_argument("--host")
    parser.add_argument("--port", type=int)
    parser.add_argument("--path", help="HTTP-Pfad, Standard /mcp")
    args = parser.parse_args(argv)

    # stdio ist ein Protokollkanal: Logs muessen auf stderr.
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    global _config
    _config = load_config(args.config)
    cfg = _config

    server = build_server()
    transport = args.transport or ("http" if cfg.mcp.transport in {"http", "streamable-http"} else "stdio")

    if transport == "stdio":
        server.run(transport="stdio")
        return 0

    host = args.host or cfg.mcp.host
    port = args.port or cfg.mcp.port
    path = args.path or cfg.mcp.path
    log.info("MCP über HTTP auf http://%s:%d%s", host, port, path)
    try:
        server.run(transport="streamable-http", host=host, port=port, streamable_http_path=path)
    except TypeError:
        # mcp 1.x nimmt Host und Port aus den Settings statt aus run().
        server.settings.host = host
        server.settings.port = port
        server.settings.streamable_http_path = path
        server.run(transport="streamable-http")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
