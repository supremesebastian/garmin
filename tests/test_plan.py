import datetime as dt

import pytest

from gdash import plan as plan_module

TODAY = dt.date(2026, 8, 12)  # Mittwoch

PLAN_TOML = """
[plan]
start_date = "2026-08-10"
name = "Testplan"

[[week]]
number = 1
focus = "Grundlage"
target_distance_m = 30000

[[session]]
date = "2026-08-10"
type = "rest"

[[session]]
date = "2026-08-11"
type = "easy"
distance_m = 10000
pace_s_per_km = 360
note = "Locker bleiben."

[[session]]
date = "2026-08-12"
type = "intervals"
distance_m = 12000
warmup_m = 3000
reps = 5
rep_distance_m = 1000
rep_pace_s_per_km = 260
recovery_s = 120
cooldown_m = 2000

[[session]]
date = "2026-08-13"
type = "easy"
distance_m = 8000

[[session]]
date = "2026-08-16"
type = "long"
distance_m = 20000
"""


@pytest.fixture
def training_plan(tmp_path):
    path = tmp_path / "plan.toml"
    path.write_text(PLAN_TOML, encoding="utf-8")
    return plan_module.load_plan(path)


def run(date: str, distance: float, **extra):
    return {"date": date, "distance_m": distance, "duration_s": distance / 1000 * 330, **extra}


class TestLoad:
    def test_reads_sessions_and_weeks(self, training_plan):
        assert training_plan.name == "Testplan"
        assert len(training_plan.sessions) == 5
        assert training_plan.weeks[0]["focus"] == "Grundlage"
        assert not training_plan.missing

    def test_keeps_structured_fields(self, training_plan):
        session = training_plan.session_on(dt.date(2026, 8, 12))
        assert session["reps"] == 5
        assert session["rep_distance_m"] == 1000
        assert session["warmup_m"] == 3000

    def test_missing_file_is_not_an_error(self, tmp_path):
        empty = plan_module.load_plan(tmp_path / "gibtsnicht.toml")
        assert empty.missing
        assert empty.sessions == []


class TestMatching:
    def test_completed_session(self, training_plan):
        matched = plan_module.match(training_plan, [run("2026-08-11", 9800)], today=TODAY)
        row = next(r for r in matched if r["date"] == "2026-08-11")
        assert row["status"] == "done"
        assert row["completion"] == pytest.approx(0.98)

    def test_partial_session(self, training_plan):
        matched = plan_module.match(training_plan, [run("2026-08-11", 6000)], today=TODAY)
        row = next(r for r in matched if r["date"] == "2026-08-11")
        assert row["status"] == "partial"

    def test_far_too_short_session(self, training_plan):
        matched = plan_module.match(training_plan, [run("2026-08-11", 2000)], today=TODAY)
        row = next(r for r in matched if r["date"] == "2026-08-11")
        assert row["status"] == "short"

    def test_past_day_without_run_is_missed(self, training_plan):
        matched = plan_module.match(training_plan, [], today=TODAY)
        row = next(r for r in matched if r["date"] == "2026-08-11")
        assert row["status"] == "missed"

    def test_today_without_run_is_still_open(self, training_plan):
        # Der Tag läuft noch — verpasst ist er frühestens morgen.
        matched = plan_module.match(training_plan, [], today=TODAY)
        row = next(r for r in matched if r["date"] == "2026-08-12")
        assert row["status"] == "upcoming"
        assert row["is_today"]

    def test_future_day_is_upcoming(self, training_plan):
        matched = plan_module.match(training_plan, [], today=TODAY)
        assert next(r for r in matched if r["date"] == "2026-08-16")["status"] == "upcoming"

    def test_rest_day_stays_rest(self, training_plan):
        matched = plan_module.match(training_plan, [], today=TODAY)
        assert next(r for r in matched if r["date"] == "2026-08-10")["status"] == "rest"

    def test_run_on_a_rest_day_counts_as_extra(self, training_plan):
        matched = plan_module.match(training_plan, [run("2026-08-10", 5000)], today=TODAY)
        assert next(r for r in matched if r["date"] == "2026-08-10")["status"] == "extra"

    def test_two_runs_on_one_day_are_summed(self, training_plan):
        runs = [run("2026-08-11", 6000), run("2026-08-11", 4000)]
        matched = plan_module.match(training_plan, runs, today=TODAY)
        row = next(r for r in matched if r["date"] == "2026-08-11")
        assert row["actual_distance_m"] == 10000
        assert row["actual_count"] == 2
        assert row["status"] == "done"


class TestRollups:
    def test_weekly_rollup(self, training_plan):
        matched = plan_module.match(training_plan, [run("2026-08-11", 10000)], today=TODAY)
        weeks = plan_module.weekly_rollup(matched, training_plan)
        assert len(weeks) == 1
        week = weeks[0]
        assert week["planned_distance_m"] == 50000
        assert week["actual_distance_m"] == 10000
        assert week["planned_sessions"] == 4
        assert week["done"] == 1
        assert week["upcoming"] == 3  # heute plus zwei Tage in der Zukunft

    def test_adherence_ignores_the_future(self, training_plan):
        matched = plan_module.match(training_plan, [run("2026-08-11", 10000)], today=TODAY)
        stats = plan_module.adherence(matched, today=TODAY)
        # Nur der 11. und der 12. liegen in der Vergangenheit oder sind heute.
        assert stats["planned_distance_m"] == 22000
        assert stats["actual_distance_m"] == 10000
        assert stats["sessions_done"] == 1

    def test_upcoming_window(self, training_plan):
        matched = plan_module.match(training_plan, [], today=TODAY)
        rows = plan_module.upcoming(matched, today=TODAY, days=3)
        assert [r["date"] for r in rows] == ["2026-08-12", "2026-08-13"]

    def test_current_week_is_monday_to_sunday(self, training_plan):
        matched = plan_module.match(training_plan, [], today=TODAY)
        rows = plan_module.current_week(matched, today=TODAY)
        assert [r["date"] for r in rows] == [
            "2026-08-10", "2026-08-11", "2026-08-12", "2026-08-13", "2026-08-16"
        ]
