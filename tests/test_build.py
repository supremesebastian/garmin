"""End-to-End: aus einem Demo-Cache muss eine vollständige HTML-Datei fallen."""

import datetime as dt
import json
import re
from dataclasses import replace
from pathlib import Path

import pytest

from gdash import demo, render
from gdash.cache import Store
from gdash.config import Config, load_config
from gdash.snapshot import build_snapshot

TODAY = dt.date(2026, 8, 12)


@pytest.fixture
def project(tmp_path):
    """Ein vollständiges Projekt mit Demo-Daten und passendem Plan."""

    store = Store(tmp_path / "data")
    demo.generate(store, today=TODAY)
    demo.write_demo_plan(tmp_path / "plan.toml", today=TODAY)

    config = replace(
        Config(root=tmp_path),
        data_dir=Path("data"),
        plan_path=Path("plan.toml"),
        output=Path("out/dashboard.html"),
    )
    return config, store


@pytest.fixture
def snapshot(project):
    config, store = project
    return build_snapshot(config, store, today=TODAY)


class TestSnapshot:
    def test_has_every_section_the_page_needs(self, snapshot):
        for key in (
            "tiles", "load", "weeks", "distribution", "runs", "window_runs",
            "easy_hr", "decoupling", "recovery", "plan", "advice", "predictions",
        ):
            assert key in snapshot, f"{key} fehlt"

    def test_eight_tiles_with_sparklines(self, snapshot):
        tiles = snapshot["tiles"]
        assert len(tiles) == 8
        assert [t["key"] for t in tiles] == [
            "fitness", "fatigue", "form", "volume7", "vo2max", "rhr", "hrv", "sleep"
        ]
        for tile in tiles:
            assert tile["value"] is not None, tile["key"]
            assert len(tile["spark"]) > 1, tile["key"]

    def test_load_curve_covers_the_history_window(self, snapshot):
        load = snapshot["load"]
        weeks = snapshot["settings"]["history_weeks"]
        assert len(load) == weeks * 7 + 1
        assert load[-1]["date"] == TODAY.isoformat()
        assert load[-1]["fitness"] > 0

    def test_runs_are_graded(self, snapshot):
        graded = [r for r in snapshot["window_runs"] if r["grade"]]
        assert len(graded) > 20
        assert {r["grade"] for r in graded} == {"easy", "moderate", "hard"}

    def test_effort_shares_add_up(self, snapshot):
        shares = snapshot["distribution"]["share_distance"]
        assert sum(shares.values()) == pytest.approx(1.0)

    def test_decoupling_only_covers_long_runs(self, snapshot):
        minimum = snapshot["settings"]["long_run_min_s"]
        assert snapshot["decoupling"]
        assert all(p["duration_s"] >= minimum for p in snapshot["decoupling"])

    def test_plan_is_matched_against_reality(self, snapshot):
        plan = snapshot["plan"]
        assert not plan["missing"]
        assert plan["adherence"]["ratio"] is not None
        assert len(plan["current_week"]) == 7
        assert plan["weeks"]

    def test_advice_is_sorted_and_filled(self, snapshot):
        tips = snapshot["advice"]
        assert tips
        assert [t["severity"] for t in tips] == sorted(
            (t["severity"] for t in tips), reverse=True
        )
        for tip in tips:
            # Jeder Platzhalter im Text hat einen Wert.
            placeholders = {int(m) for m in re.findall(r"\{(\d+)\}", tip["text"])}
            assert placeholders <= set(range(len(tip["values"]))), tip["key"]

    def test_race_countdown(self, snapshot):
        # Ohne config.toml gibt es kein Renndatum — dann bleibt der Block leer.
        assert "days_to_go" in snapshot["race"]

    def test_is_json_serialisable_without_nan(self, snapshot):
        text = json.dumps(snapshot, allow_nan=False, default=str)
        assert "NaN" not in text
        assert "Infinity" not in text


class TestRender:
    def test_writes_one_self_contained_file(self, project, snapshot, tmp_path):
        config, _ = project
        target = render.write(snapshot, config.output_path)
        assert target.exists()
        html = target.read_text(encoding="utf-8")

        assert html.startswith("<!doctype html>")
        assert html.rstrip().endswith("</html>")

        # Kein Nachladen: nichts, was den Browser ins Netz schickt. Die
        # SVG-Namensraum-URL zählt nicht, sie wird nie abgerufen.
        assert "<script src=" not in html
        assert "<link " not in html
        assert "@import" not in html
        assert "url(http" not in html
        assert "<img" not in html
        assert "fetch(" not in html
        assert "XMLHttpRequest" not in html

    def test_contains_data_styles_and_scripts(self, snapshot):
        html = render.render(snapshot)
        assert "window.DASHBOARD_DATA =" in html
        assert "--series-1" in html          # Palette
        assert "window.Charts" in html       # Chart-Engine
        assert "DASHBOARD_DATA" in html

    def test_every_tab_has_a_panel(self, snapshot):
        html = render.render(snapshot)
        for key, label in render.TABS:
            assert f'data-tab="{key}"' in html
            assert f'id="panel-{key}"' in html
            assert f">{label}<" in html

    def test_unit_switch_is_present(self, snapshot):
        html = render.render(snapshot)
        assert 'data-unit="km"' in html
        assert 'data-unit="mi"' in html

    def test_embedded_json_cannot_break_out_of_the_script_tag(self):
        payload = {"name": "</script><script>alert(1)</script>"}
        html = render._embed_json(payload)
        assert "</script>" not in html
        assert "\\u003c" in html
        # Und es bleibt gültiges JSON mit dem ursprünglichen Wert.
        assert json.loads(html)["name"] == "</script><script>alert(1)</script>"

    def test_curly_braces_in_assets_survive(self, snapshot):
        # CSS und JavaScript stecken voller Klammern; sie dürfen nicht als
        # Platzhalter interpretiert werden.
        html = render.render(snapshot)
        assert "function" in html
        assert "{" in html


class TestDemo:
    def test_last_week_reaches_today(self, project):
        _, store = project
        dates = sorted(a["date"] for a in store.activities().values())
        assert dates[-1] >= (TODAY - dt.timedelta(days=3)).isoformat()

    def test_generates_daily_records_up_to_today(self, project):
        _, store = project
        assert store.has_daily(TODAY)

    def test_is_deterministic(self, tmp_path):
        a, b = Store(tmp_path / "a"), Store(tmp_path / "b")
        demo.generate(a, today=TODAY)
        demo.generate(b, today=TODAY)
        assert a.activities() == b.activities()


class TestConfig:
    def test_example_config_loads(self):
        root = Path(__file__).resolve().parent.parent
        config = load_config(root / "config.example.toml")
        assert config.athlete.threshold_hr == 168
        assert config.race.date == dt.date(2026, 10, 11)
        assert config.default_unit == "km"
        assert config.watch_interval_s == 600
        assert config.mcp.port == 8765

    def test_example_plan_parses(self):
        root = Path(__file__).resolve().parent.parent
        from gdash.plan import load_plan

        plan = load_plan(root / "plan.example.toml")
        assert not plan.missing
        assert len(plan.sessions) == 56       # acht Wochen
        assert len(plan.weeks) == 8
        assert plan.sessions[-1]["type"] == "race"

    def test_unit_switch_on_config(self):
        assert Config().with_unit("mi").default_unit == "mi"
        assert Config().with_unit("Meilen").default_unit == "km"
