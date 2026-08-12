import datetime as dt

from gdash import advice

TODAY = dt.date(2026, 8, 12)


def base(**overrides):
    """Ein Datensatz, bei dem keine Regel anspringt — Tests kippen gezielt Werte."""

    args = dict(
        load=[{"date": "2026-08-12", "fitness": 50.0, "fatigue": 48.0, "form": 2.0, "load": 60.0}],
        weeks=[
            {"week_start": "2026-07-27", "distance_m": 50000},
            {"week_start": "2026-08-03", "distance_m": 52000},
            {"week_start": "2026-08-10", "distance_m": 20000},
        ],
        ramp=4.0,
        distribution={
            "total_distance_m": 100000,
            "share_distance": {"easy": 0.82, "moderate": 0.10, "hard": 0.08},
        },
        recovery=[],
        decoupling=[],
        runs=[],
        adherence=None,
        target_easy_share=0.80,
        decoupling_warn_pct=5.0,
        long_run_min_s=4200,
        days_to_race=60,
        today=TODAY,
    )
    args.update(overrides)
    return args


def keys(tips):
    return [tip["key"] for tip in tips]


class TestFormRules:
    def test_deep_hole_is_critical(self):
        load = [{"date": "2026-08-12", "fitness": 50.0, "fatigue": 85.0, "form": -35.0}]
        tips = advice.build(**base(load=load))
        assert "form_deep_hole" in keys(tips)
        assert tips[0]["key"] == "form_deep_hole"  # steht ganz oben
        assert tips[0]["severity"] == advice.CRITICAL

    def test_loaded_block_is_serious(self):
        load = [{"date": "2026-08-12", "fitness": 50.0, "fatigue": 72.0, "form": -22.0}]
        assert "form_loaded" in keys(advice.build(**base(load=load)))

    def test_high_form_far_from_race_is_stale(self):
        load = [{"date": "2026-08-12", "fitness": 30.0, "fatigue": 8.0, "form": 22.0}]
        assert "form_stale" in keys(advice.build(**base(load=load, days_to_race=60)))

    def test_high_form_before_the_race_is_good_news(self):
        load = [{"date": "2026-08-12", "fitness": 55.0, "fatigue": 45.0, "form": 10.0}]
        tips = advice.build(**base(load=load, days_to_race=7))
        assert "form_race_ready" in keys(tips)


class TestVolumeRules:
    def test_steep_ramp(self):
        weeks = [
            {"distance_m": 40000},
            {"distance_m": 50000},
            {"distance_m": 60000},
            {"distance_m": 10000},
        ]
        assert "ramp_steep" in keys(advice.build(**base(weeks=weeks, ramp=20.0)))

    def test_moderate_ramp_is_only_a_warning(self):
        tips = advice.build(**base(ramp=12.0))
        assert "ramp_watch" in keys(tips)

    def test_collapse_in_volume(self):
        assert "ramp_drop" in keys(advice.build(**base(ramp=-30.0)))

    def test_normal_ramp_stays_quiet(self):
        assert not {"ramp_steep", "ramp_watch", "ramp_drop"} & set(keys(advice.build(**base())))


class TestEffortRule:
    def test_too_little_easy_volume(self):
        dist = {
            "total_distance_m": 100000,
            "share_distance": {"easy": 0.60, "moderate": 0.20, "hard": 0.20},
        }
        tips = advice.build(**base(distribution=dist))
        tip = next(t for t in tips if t["key"] == "easy_not_easy")
        assert tip["severity"] == advice.SERIOUS
        # Die Zahlen im Text sind die tatsächlichen Anteile.
        assert tip["values"][0]["v"] == 60.0

    def test_polarised_training_stays_quiet(self):
        assert "easy_not_easy" not in keys(advice.build(**base()))


class TestRecoveryRules:
    def test_hrv_below_baseline_two_of_three_days(self):
        recovery = [
            {"date": "2026-08-10", "hrv": 45.0, "hrv_baseline_low": 52.0},
            {"date": "2026-08-11", "hrv": 60.0, "hrv_baseline_low": 52.0},
            {"date": "2026-08-12", "hrv": 44.0, "hrv_baseline_low": 52.0},
        ]
        assert "hrv_below_baseline" in keys(advice.build(**base(recovery=recovery)))

    def test_single_bad_night_is_not_enough(self):
        recovery = [
            {"date": "2026-08-10", "hrv": 60.0, "hrv_baseline_low": 52.0},
            {"date": "2026-08-11", "hrv": 61.0, "hrv_baseline_low": 52.0},
            {"date": "2026-08-12", "hrv": 44.0, "hrv_baseline_low": 52.0},
        ]
        assert "hrv_below_baseline" not in keys(advice.build(**base(recovery=recovery)))

    def test_elevated_resting_heart_rate(self):
        recovery = [{"date": f"2026-07-{d:02d}", "resting_hr": 48.0} for d in range(1, 31)]
        recovery.append({"date": "2026-08-12", "resting_hr": 55.0})
        tips = advice.build(**base(recovery=recovery))
        tip = next(t for t in tips if t["key"] == "rhr_elevated")
        assert tip["severity"] == advice.SERIOUS

    def test_sleep_debt(self):
        recovery = [{"date": f"2026-08-{d:02d}", "sleep_total_s": 6 * 3600} for d in range(6, 13)]
        assert "sleep_debt" in keys(advice.build(**base(recovery=recovery)))

    def test_vo2max_decline(self):
        recovery = [
            {"date": f"2026-06-{d:02d}", "vo2max": 55.0 - d * 0.1} for d in range(1, 26)
        ]
        assert "vo2max_down" in keys(advice.build(**base(recovery=recovery)))


class TestPlanRules:
    def test_behind_the_plan(self):
        stats = {
            "planned_distance_m": 200000,
            "actual_distance_m": 120000,
            "ratio": 0.6,
            "sessions_missed": 5,
        }
        tips = advice.build(**base(adherence=stats))
        tip = next(t for t in tips if t["key"] == "plan_behind")
        assert tip["severity"] == advice.SERIOUS

    def test_long_run_gap(self):
        runs = [{"date": "2026-07-01", "duration_s": 5400, "distance_m": 25000}]
        assert "long_run_gap" in keys(advice.build(**base(runs=runs)))

    def test_recent_long_run_stays_quiet(self):
        runs = [{"date": "2026-08-09", "duration_s": 5400, "distance_m": 25000}]
        assert "long_run_gap" not in keys(advice.build(**base(runs=runs)))

    def test_missing_taper_before_the_race(self):
        weeks = [
            {"distance_m": 60000},
            {"distance_m": 62000},
            {"distance_m": 61000},
            {"distance_m": 20000},
        ]
        assert "taper_missing" in keys(advice.build(**base(weeks=weeks, days_to_race=10, ramp=-1.6)))


class TestOrderingAndFallback:
    def test_all_clear_when_nothing_fires(self):
        tips = advice.build(**base())
        assert any(t["key"] == "all_clear" for t in tips)

    def test_sorted_by_severity(self):
        load = [{"date": "2026-08-12", "fitness": 50.0, "fatigue": 85.0, "form": -35.0}]
        dist = {
            "total_distance_m": 100000,
            "share_distance": {"easy": 0.70, "moderate": 0.20, "hard": 0.10},
        }
        tips = advice.build(**base(load=load, distribution=dist, ramp=12.0))
        severities = [t["severity"] for t in tips]
        assert severities == sorted(severities, reverse=True)

    def test_every_tip_carries_its_numbers(self):
        load = [{"date": "2026-08-12", "fitness": 50.0, "fatigue": 85.0, "form": -35.0}]
        tips = advice.build(**base(load=load))
        tip = next(t for t in tips if t["key"] == "form_deep_hole")
        # Der Text hat drei Platzhalter und bekommt drei Werte.
        assert tip["text"].count("{") == len(tip["values"]) == 3
