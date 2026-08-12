#!/usr/bin/env python3
"""Ein Skript, eine HTML-Datei.

    python build_dashboard.py            # holen, rechnen, out/dashboard.html schreiben
    python build_dashboard.py --no-sync  # nur aus dem lokalen Cache bauen
    python build_dashboard.py --demo     # mit erfundenen Daten ansehen
    python build_dashboard.py --unit mi  # Meilen als Startansicht
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from gdash.build import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
