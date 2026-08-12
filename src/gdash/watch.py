"""Hintergrundjob: alle zehn Minuten nachsehen, bei neuer Aktivität neu bauen.

Der Poll ist bewusst billig — eine Anfrage nach der jüngsten Aktivität. Erst
wenn sich deren ID geändert hat (oder die Zeit für den täglichen Pflicht-Sync
gekommen ist), läuft der volle Abgleich mitsamt Rebuild.
"""

from __future__ import annotations

import argparse
import logging
import signal
import time
from dataclasses import replace

from .build import build
from .cache import Store
from .config import Config, load_config

log = logging.getLogger("gdash.watch")

# Auch ohne neue Aktivität einmal am Tag durchziehen: Schlaf, HRV und
# Ruhepuls kommen erst am Morgen danach in Garmin an.
FORCED_REBUILD_S = 6 * 3600

_stop = False


def _handle_signal(signum, frame):  # noqa: ANN001, ARG001 - Signatur gibt das Signalmodul vor
    global _stop
    _stop = True
    log.info("Beende nach dem laufenden Durchgang …")


def tick(config: Config, store: Store, *, last_seen: str | None, last_build: float) -> tuple[str | None, float, bool]:
    """Ein Durchgang. Gibt (letzte Aktivitäts-ID, Zeit des Builds, gebaut?) zurück."""

    from .collect import latest_activity_id
    from .garmin_client import connect

    now = time.time()
    try:
        client = connect()
    except Exception as exc:  # noqa: BLE001
        log.warning("Keine Verbindung: %s", exc)
        return last_seen, last_build, False

    newest = latest_activity_id(client)
    due = (now - last_build) >= FORCED_REBUILD_S
    changed = newest is not None and newest != last_seen

    if not changed and not due:
        log.debug("Nichts Neues (jüngste Aktivität %s)", newest)
        return newest or last_seen, last_build, False

    reason = "neue Aktivität" if changed else "täglicher Abgleich"
    log.info("Rebuild (%s) …", reason)
    target, _ = build(config, sync=True)
    log.info("Geschrieben: %s", target)
    return newest or last_seen, now, True


def run(config: Config, *, once: bool = False) -> int:
    store = Store(config.data_path)
    meta = store.meta()
    last_seen = meta.get("last_activity_id")
    last_build = 0.0

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    interval = max(60, config.watch_interval_s)
    log.info(
        "Watcher läuft, Intervall %d s, Ziel %s",
        interval,
        config.output_path,
    )

    while not _stop:
        started = time.time()
        try:
            last_seen, last_build, _ = tick(
                config, store, last_seen=last_seen, last_build=last_build
            )
        except Exception as exc:  # noqa: BLE001 - der Watcher darf nie sterben
            log.exception("Durchgang fehlgeschlagen: %s", exc)

        if once:
            break

        # Schlafen, aber auf Signale reagieren.
        remaining = interval - (time.time() - started)
        while remaining > 0 and not _stop:
            time.sleep(min(1.0, remaining))
            remaining -= 1.0

    log.info("Watcher beendet.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gdash-watch",
        description="Pollt Garmin und baut das Dashboard neu, sobald eine Aktivität landet.",
    )
    parser.add_argument("--config", help="Pfad zur config.toml")
    parser.add_argument("--interval", type=int, help="Intervall in Sekunden (Standard 600)")
    parser.add_argument("--once", action="store_true", help="Nur einen Durchgang machen")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s  %(message)s",
        datefmt="%H:%M:%S",
    )

    config = load_config(args.config)
    if args.interval:
        config = replace(config, watch_interval_s=args.interval)
    return run(config, once=args.once)


if __name__ == "__main__":
    raise SystemExit(main())
