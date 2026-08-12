#!/usr/bin/env python3
"""Hintergrundjob: alle zehn Minuten nachsehen, bei neuer Aktivität neu bauen.

    python watch_garmin.py                  # Intervall aus config.toml (600 s)
    python watch_garmin.py --interval 300
    python watch_garmin.py --once           # ein Durchgang, dann Schluss
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from gdash.watch import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
