import datetime as dt

import pytest

from gdash import metrics


def run(date: str, *, distance=10000.0, duration=3600.0, load=None, avg_hr=140, is_run=True):
    return {
        "id": date.replace("-", ""),
        "name": "Lauf",
        "date": date,
        "start": f"{date}T07:00:00",
        "is_run": is_run,
        "distance_m": distance,
        "duration_s": duration,
        "avg_hr": avg_hr,
        "avg_speed_mps": distance / duration if duration else None,
        "training_load": load,
    }


class TestTrimp:
    def test_scales_with_intensity(self):
        easy = metrics.trimp(3600, 130, 50, 190)
        hard = metrics.trimp(3600, 175, 50, 190)
        assert easy is not None and hard is not None
        assert hard > easy * 2

    def test_returns_none_without_heart_rate(self):
        assert metrics.trimp(3600, 0, 50, 190) is None

    def test_clamps_above_max(self):
        # Ein Ausreißer über der Maximalfrequenz darf nicht explodieren.
        value = metrics.trimp(3600, 240, 50, 190)
        assert value is not None and value < 2000


class TestActivityLoad:
    def test_prefers_garmin_value(self):
        assert metrics.activity_load(run("2026-01-01", load=88.0), resting_hr=50, max_hr=190) == 88.0

    def test_falls_back_to_trimp(self):
        value = metrics.activity_load(run("2026-01-01", load=None, avg_hr=150), resting_hr=50, max_hr=190)
        assert value > 0

    def test_falls_back_to_duration_without_heart_rate(self):
        activity = run("2026-01-01", load=None, avg_hr=None, duration=1800)
        assert metrics.activity_load(activity, resting_hr=50, max_hr=190) == 30.0


class TestLoadCurve:
    def test_constant_load_converges_to_that_load(self):
        days = [(dt.date(2026, 1, 1) + dt.timedelta(days=i), 60.0) for i in range(400)]
        curve = metrics.load_curve(days, fitness_days=42, fatigue_days=7)
        assert curve[-1].fitness == pytest.approx(60.0, abs=0.5)
        assert curve[-1].fatigue == pytest.approx(60.0, abs=0.5)
        assert curve[-1].form == pytest.approx(0.0, abs=0.5)

    def test_fatigue_reacts_faster_than_fitness(self):
        days = [(dt.date(2026, 1, 1) + dt.timedelta(days=i), 100.0) for i in range(10)]
        curve = metrics.load_curve(days)
        assert curve[-1].fatigue > curve[-1].fitness

    def test_form_is_negative_during_a_hard_block(self):
        days = [(dt.date(2026, 1, 1) + dt.timedelta(days=i), 120.0) for i in range(21)]
        curve = metrics.load_curve(days)
        assert curve[-1].form < 0

    def test_form_turns_positive_during_taper(self):
        block = [(dt.date(2026, 1, 1) + dt.timedelta(days=i), 120.0) for i in range(60)]
        taper = [(dt.date(2026, 3, 2) + dt.timedelta(days=i), 10.0) for i in range(14)]
        curve = metrics.load_curve(block + taper)
        assert curve[-1].form > 0

    def test_form_uses_yesterdays_state(self):
        # Am ersten Tag kann es noch keine Form geben — alles beginnt bei null.
        curve = metrics.load_curve([(dt.date(2026, 1, 1), 100.0)])
        assert curve[0].form == 0.0


class TestEffortGrading:
    def test_hard_ratio_from_seconds_above_threshold(self):
        activity = run("2026-01-01", duration=3600)
        detail = {"seconds_above_threshold": 900.0}
        assert metrics.hard_ratio(activity, detail) == pytest.approx(0.25)

    def test_hard_ratio_is_none_without_detail(self):
        assert metrics.hard_ratio(run("2026-01-01"), None) is None

    def test_grade_boundaries(self):
        assert metrics.grade(0.01, easy_max=0.05, hard_min=0.25) == metrics.EASY
        assert metrics.grade(0.05, easy_max=0.05, hard_min=0.25) == metrics.MODERATE
        assert metrics.grade(0.25, easy_max=0.05, hard_min=0.25) == metrics.MODERATE
        assert metrics.grade(0.26, easy_max=0.05, hard_min=0.25) == metrics.HARD
        assert metrics.grade(None, easy_max=0.05, hard_min=0.25) is None

    def test_enrich_runs_skips_non_runs_and_sorts_newest_first(self):
        activities = [
            run("2026-01-01"),
            run("2026-01-03"),
            run("2026-01-02", is_run=False),
        ]
        details = {"20260103": {"seconds_above_threshold": 1800.0}}
        out = metrics.enrich_runs(
            activities, details, easy_max=0.05, hard_min=0.25, resting_hr=50, max_hr=190
        )
        assert [r["date"] for r in out] == ["2026-01-03", "2026-01-01"]
        assert out[0]["grade"] == metrics.HARD
        assert out[1]["grade"] is None

    def test_distribution_shares_sum_to_one(self):
        runs = [
            {"grade": "easy", "distance_m": 8000, "duration_s": 2880},
            {"grade": "easy", "distance_m": 12000, "duration_s": 4320},
            {"grade": "hard", "distance_m": 5000, "duration_s": 1500},
            {"grade": None, "distance_m": 4000, "duration_s": 1400},
        ]
        dist = metrics.effort_distribution(runs)
        assert sum(dist["share_distance"].values()) == pytest.approx(1.0)
        assert dist["share_distance"]["easy"] == pytest.approx(20000 / 25000)
        assert dist["ungraded"] == 1
        assert dist["count"]["easy"] == 2


class TestWeeklyVolume:
    def test_buckets_by_monday(self):
        runs = [run("2026-08-12", distance=10000), run("2026-08-16", distance=20000)]
        weeks = metrics.weekly_volume(runs, dt.date(2026, 8, 10), dt.date(2026, 8, 16))
        assert len(weeks) == 1
        assert weeks[0]["week_start"] == "2026-08-10"
        assert weeks[0]["distance_m"] == 30000
        assert weeks[0]["runs"] == 2

    def test_empty_weeks_are_present(self):
        weeks = metrics.weekly_volume([], dt.date(2026, 8, 3), dt.date(2026, 8, 23))
        assert [w["week_start"] for w in weeks] == ["2026-08-03", "2026-08-10", "2026-08-17"]
        assert all(w["distance_m"] == 0 for w in weeks)

    def test_ramp_rate_compares_last_complete_week(self):
        weeks = [
            {"distance_m": 40000},
            {"distance_m": 50000},   # Vorwoche
            {"distance_m": 55000},   # letzte abgeschlossene Woche
            {"distance_m": 12000},   # laufende Woche, zählt nicht
        ]
        assert metrics.ramp_rate(weeks) == pytest.approx(10.0)

    def test_ramp_rate_needs_history(self):
        assert metrics.ramp_rate([{"distance_m": 1000}]) is None


class TestSeries:
    def test_rolling_mean_ignores_gaps(self):
        assert metrics.rolling_mean([2.0, None, 4.0], 3) == [2.0, 2.0, 3.0]

    def test_daily_series_fills_missing_days(self):
        daily = {"2026-08-11": {"resting_hr": 48, "hrv_last_night": 60}}
        series = metrics.daily_series(daily, dt.date(2026, 8, 10), dt.date(2026, 8, 12))
        assert [row["date"] for row in series] == ["2026-08-10", "2026-08-11", "2026-08-12"]
        assert series[0]["resting_hr"] is None
        assert series[1]["hrv"] == 60
        # Der 7-Tage-Schnitt trägt den letzten bekannten Wert weiter.
        assert series[2]["resting_hr_7d"] == 48.0

    def test_linear_trend_recovers_slope(self):
        slope, intercept = metrics.linear_trend([(0.0, 10.0), (1.0, 20.0), (2.0, 30.0)])
        assert slope == pytest.approx(10.0)
        assert intercept == pytest.approx(10.0)

    def test_pace_from_speed(self):
        assert metrics.pace_s_per_km(4.0) == pytest.approx(250.0)
        assert metrics.pace_s_per_km(0) is None

    def test_week_start_is_monday(self):
        assert metrics.week_start(dt.date(2026, 8, 12)) == dt.date(2026, 8, 10)
        assert metrics.week_start(dt.date(2026, 8, 10)) == dt.date(2026, 8, 10)
        assert metrics.week_start(dt.date(2026, 8, 16)) == dt.date(2026, 8, 10)
