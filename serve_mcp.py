#!/usr/bin/env python3
"""MCP-Server starten.

    python serve_mcp.py                     # stdio, für Claude Desktop / Claude Code
    python serve_mcp.py --transport http    # http://127.0.0.1:8765/mcp
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from gdash.mcp_server import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
