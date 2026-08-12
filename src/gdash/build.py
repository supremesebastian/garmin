"""Das eine Skript: Daten holen, rechnen, eine HTML-Datei schreiben."""

from __future__ import annotations

import argparse
import datetime as dt
import logging
import sys
import webbrowser
from dataclasses import replace
from pathlib import Path

from .cache import Store
from .config import Config, load_config
from .render import write
from .snapshot import build_snapshot

log = logging.getLogger("gdash.build")


def build(
    config: Config,
    *,
    sync: bool = True,
    full: bool = False,
    today: dt.date | None = None,
) -> tuple[Path, dict]:
    """Cache aktualisieren (optional) und das Dashboard schreiben."""

    store = Store(config.data_path)

    if sync:
        from .collect import sync as run_sync

        result = run_sync(config, store, today=today, full=full)
        log.info(
            "Sync: %d neue Aktivitäten, %d Details, %d Tage",
            result.new_activities,
            result.updated_details,
            result.daily_days,
        )
        for problem in result.errors[:5]:
            log.warning("  %s", problem)

    snapshot = build_snapshot(config, store, today=today)
    target = write(snapshot, config.output_path)
    return target, snapshot


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gdash-build",
        description="Baut aus Garmin-Connect-Daten ein einzelnes HTML-Dashboard.",
    )
    parser.add_argument("--config", help="Pfad zur config.toml")
    parser.add_argument("--output", help="Zieldatei, überschreibt die Konfiguration")
    parser.add_argument("--unit", choices=["km", "mi"], help="Starteinheit der Seite")
    parser.add_argument(
        "--no-sync",
        action="store_true",
        help="Nur aus dem lokalen Cache bauen, Garmin gar nicht erst fragen",
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="Kompletten Zeitraum neu holen statt nur der Lücken",
    )
    parser.add_argument("--open", action="store_true", help="Datei danach im Browser öffnen")
    parser.add_argument("--quiet", action="store_true", help="Nur Fehler ausgeben")
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Mit erfundenen Daten bauen — zum Ansehen, ohne Garmin-Konto",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.ERROR if args.quiet else logging.INFO,
        format="%(message)s",
    )

    config = load_config(args.config)
    if args.unit:
        config = config.with_unit(args.unit)
    if args.output:
        config = replace(config, output=Path(args.output))

    sync = not args.no_sync
    if args.demo:
        from .demo import generate, write_demo_plan

        config = replace(
            config,
            data_dir=Path("data/demo"),
            output=Path(args.output) if args.output else Path("out/demo.html"),
            plan_path=Path("data/demo/plan.toml"),
        )
        generate(Store(config.data_path))
        write_demo_plan(config.plan_file)
        sync = False

    try:
        target, snapshot = build(config, sync=sync, full=args.full)
    except Exception as exc:  # noqa: BLE001 - eine Zeile Fehler ist hier hilfreicher als ein Traceback
        print(f"Build fehlgeschlagen: {exc}", file=sys.stderr)
        return 1

    runs = len(snapshot.get("runs") or [])
    if not args.quiet:
        print(f"Geschrieben: {target}  ({runs} Läufe im Zeitfenster)")
    if args.open:
        webbrowser.open(target.resolve().as_uri())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
