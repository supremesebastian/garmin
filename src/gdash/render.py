"""Eine einzige HTML-Datei schreiben.

Alles wird eingebettet: Stylesheet, Skripte, Daten. Kein CDN, kein
Nachladen — die Datei liegt danach auf der Platte und lässt sich per
Doppelklick öffnen, auch ohne Netz.
"""

from __future__ import annotations

import json
from html import escape
from pathlib import Path
from typing import Any

ASSETS = Path(__file__).parent / "assets"

TABS = [
    ("today", "Heute"),
    ("plan", "Plan"),
    ("fitness", "Fitness"),
    ("effort", "Effort"),
    ("recovery", "Recovery"),
    ("runs", "Runs"),
]


def _asset(name: str) -> str:
    return (ASSETS / name).read_text(encoding="utf-8")


def _embed_json(payload: Any) -> str:
    """JSON so einbetten, dass es kein Script-Tag aufbrechen kann."""

    text = json.dumps(payload, ensure_ascii=False, allow_nan=False, default=str)
    return (
        text.replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace(" ", "\\u2028")
        .replace(" ", "\\u2029")
    )


def _tab_buttons() -> str:
    rows = []
    for key, label in TABS:
        selected = "true" if key == "today" else "false"
        rows.append(
            f'<button type="button" role="tab" data-tab="{key}" aria-selected="{selected}" '
            f'aria-controls="panel-{key}">{label}</button>'
        )
    return "\n        ".join(rows)


PANELS = """
      <section class="panel active" data-tab="today" id="panel-today" role="tabpanel">
        <div id="today-session"></div>
        <section class="card">
          <header class="card-head">
            <div class="card-titles">
              <h3 class="card-title">Diese Woche</h3>
              <p class="card-sub">Sieben Tage, farblich markiert: erledigt, teilweise, verpasst.</p>
            </div>
          </header>
          <div id="today-week"></div>
        </section>
        <section class="card">
          <header class="card-head">
            <div class="card-titles">
              <h3 class="card-title">Empfehlungen</h3>
              <p class="card-sub">Nach Dringlichkeit sortiert, mit den Zahlen, aus denen sie stammen.</p>
            </div>
          </header>
          <div id="today-advice"></div>
        </section>
      </section>

      <section class="panel" data-tab="plan" id="panel-plan" role="tabpanel">
        <div id="plan-body"></div>
      </section>

      <section class="panel" data-tab="fitness" id="panel-fitness" role="tabpanel">
        <div id="fitness-body"></div>
      </section>

      <section class="panel" data-tab="effort" id="panel-effort" role="tabpanel">
        <div id="effort-body"></div>
      </section>

      <section class="panel" data-tab="recovery" id="panel-recovery" role="tabpanel">
        <div id="recovery-body"></div>
      </section>

      <section class="panel" data-tab="runs" id="panel-runs" role="tabpanel">
        <div id="runs-body"></div>
      </section>
"""


TEMPLATE = """<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>@@TITLE@@</title>
<style>
@@CSS@@
</style>
</head>
<body>
  <div class="wrap">
    <header class="topbar">
      <div>
        <h1 id="page-title">Training</h1>
        <div class="meta" id="head-meta"></div>
      </div>
      <div class="controls">
        <div class="seg" role="group" aria-label="Einheiten">
          <button type="button" data-unit="km">km</button>
          <button type="button" data-unit="mi">mi</button>
        </div>
        <div class="seg" role="group" aria-label="Darstellung">
          <button type="button" data-theme-set="auto">Auto</button>
          <button type="button" data-theme-set="light">Hell</button>
          <button type="button" data-theme-set="dark">Dunkel</button>
        </div>
      </div>
    </header>

    <div class="race" id="race"></div>
    <div class="tiles" id="tiles"></div>

    <nav class="tabs" role="tablist" aria-label="Bereiche">
        @@TABS@@
    </nav>
@@PANELS@@
    <footer class="site">
      <span>Privates Dashboard aus Garmin-Connect-Daten.</span>
      <span>Alle Werte lassen sich über die Schaltfläche „Tabelle" als Zahlen lesen.</span>
    </footer>
  </div>

<script>
window.DASHBOARD_DATA = @@DATA@@;
</script>
<script>
@@CHARTS_JS@@
</script>
<script>
@@DASHBOARD_JS@@
</script>
</body>
</html>
"""


def render(snapshot: dict[str, Any]) -> str:
    """Das komplette Dokument als Text."""

    athlete = (snapshot.get("athlete") or {}).get("name") or ""
    race = (snapshot.get("race") or {}).get("name") or ""
    title = " · ".join(part for part in [athlete or "Training", race] if part)

    # Kein str.format hier: CSS und JavaScript stecken voller geschweifter
    # Klammern, die es als Platzhalter missverstehen würde.
    parts = {
        "@@TITLE@@": escape(title),
        "@@CSS@@": _asset("dashboard.css"),
        "@@TABS@@": _tab_buttons(),
        "@@PANELS@@": PANELS,
        "@@DATA@@": _embed_json(snapshot),
        "@@CHARTS_JS@@": _asset("charts.js"),
        "@@DASHBOARD_JS@@": _asset("dashboard.js"),
    }
    out = TEMPLATE
    for token, value in parts.items():
        out = out.replace(token, value)
    return out


def write(snapshot: dict[str, Any], path: Path | str) -> Path:
    """Dokument schreiben und den Pfad zurückgeben."""

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render(snapshot), encoding="utf-8")
    return target
