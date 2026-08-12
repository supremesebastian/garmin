import datetime as dt

import pytest

from gdash import collect

RAW_ACTIVITY = {
    "activityId": 12345678,
    "activityName": "Morgenlauf",
    "startTimeLocal": "2026-08-11 06:32:00",
    "activityType": {"typeKey": "running"},
    "distance": 10250.5,
    "duration": 3720.0,
    "movingDuration": 3660.0,
    "averageHR": 142,
    "maxHR": 168,
    "averageSpeed": 2.8,
    "elevationGain": 96.0,
    "calories": 720,
    "activityTrainingLoad": 88.4,
    "aerobicTrainingEffect": 3.2,
    "anaerobicTrainingEffect": 0.4,
    "averageRunningCadenceInStepsPerMinute": 176.5,
}


class TestNormalizeActivity:
    def test_maps_the_fields_that_matter(self):
        out = collect.normalize_activity(RAW_ACTIVITY)
        assert out["id"] == "12345678"
        assert out["date"] == "2026-08-11"
        assert out["start"] == "2026-08-11T06:32:00"
        assert out["is_run"] is True
        assert out["distance_m"] == pytest.approx(10250.5)
        assert out["training_load"] == pytest.approx(88.4)

    def test_prefers_moving_duration(self):
        assert collect.normalize_activity(RAW_ACTIVITY)["duration_s"] == 3660.0

    def test_derives_speed_when_garmin_omits_it(self):
        raw = dict(RAW_ACTIVITY)
        raw.pop("averageSpeed")
        out = collect.normalize_activity(raw)
        assert out["avg_speed_mps"] == pytest.approx(10250.5 / 3660.0)

    def test_non_running_activity(self):
        raw = dict(RAW_ACTIVITY, activityType={"typeKey": "cycling"})
        assert collect.normalize_activity(raw)["is_run"] is False

    def test_trail_running_counts_as_a_run(self):
        raw = dict(RAW_ACTIVITY, activityType={"typeKey": "trail_running"})
        assert collect.normalize_activity(raw)["is_run"] is True

    def test_survives_missing_fields(self):
        out = collect.normalize_activity({"activityId": 1})
        assert out["distance_m"] == 0.0
        assert out["avg_hr"] is None
        assert out["type"] == "unknown"


class TestHeartRateZones:
    def test_seconds_above_threshold(self):
        zones = [
            {"zone": 1, "secs": 600, "low_hr": 96},
            {"zone": 2, "secs": 1200, "low_hr": 124},
            {"zone": 3, "secs": 900, "low_hr": 143},
            {"zone": 4, "secs": 400, "low_hr": 168},
            {"zone": 5, "secs": 100, "low_hr": 178},
        ]
        assert collect.seconds_above(zones, 168) == 500.0
        assert collect.seconds_above(zones, 143) == 1400.0

    def test_zones_without_boundaries_are_ignored(self):
        assert collect.seconds_above([{"zone": 1, "secs": 600, "low_hr": None}], 168) == 0.0


class TestDecoupling:
    def test_positive_when_heart_rate_drifts_up(self):
        n = 100
        times = [float(i * 10) for i in range(n)]
        speeds = [3.0] * n
        # Zweite Hälfte: gleiches Tempo, höherer Puls.
        hrs = [140.0] * (n // 2) + [154.0] * (n // 2)
        out = collect.decoupling_from_series(times, hrs, speeds)
        assert out["decoupling_pct"] == pytest.approx(9.09, abs=0.1)
        assert out["first_half_hr"] == 140.0
        assert out["second_half_hr"] == 154.0

    def test_near_zero_when_nothing_drifts(self):
        n = 60
        out = collect.decoupling_from_series(
            [float(i) for i in range(n)], [140.0] * n, [3.0] * n
        )
        assert out["decoupling_pct"] == pytest.approx(0.0, abs=0.01)

    def test_negative_when_the_second_half_is_more_efficient(self):
        n = 80
        speeds = [3.0] * (n // 2) + [3.3] * (n // 2)
        out = collect.decoupling_from_series(
            [float(i) for i in range(n)], [140.0] * n, speeds
        )
        assert out["decoupling_pct"] < 0

    def test_too_few_samples(self):
        assert collect.decoupling_from_series([1.0, 2.0], [140.0, 141.0], [3.0, 3.0]) is None


class TestNormalizeDaily:
    def test_flattens_garmins_nesting(self):
        out = collect.normalize_daily(
            dt.date(2026, 8, 11),
            sleep={
                "dailySleepDTO": {
                    "sleepTimeSeconds": 27000,
                    "deepSleepSeconds": 5400,
                    "lightSleepSeconds": 15000,
                    "remSleepSeconds": 5400,
                    "awakeSleepSeconds": 1200,
                    "sleepScores": {"overall": {"value": 84}},
                }
            },
            hrv={
                "hrvSummary": {
                    "lastNightAvg": 62,
                    "weeklyAvg": 59,
                    "status": "BALANCED",
                    "baseline": {"balancedLow": 52, "balancedUpper": 72},
                }
            },
            rhr={"allMetrics": {"metricsMap": {"WELLNESS_RESTING_HEART_RATE": [{"value": 47}]}}},
            max_metrics={"generic": {"vo2MaxPreciseValue": 52.7, "vo2MaxValue": 53}},
        )
        assert out["date"] == "2026-08-11"
        assert out["sleep_total_s"] == 27000
        assert out["sleep_score"] == 84
        assert out["hrv_last_night"] == 62
        assert out["hrv_baseline_low"] == 52
        assert out["resting_hr"] == 47
        assert out["vo2max"] == 52.7

    def test_max_metrics_may_arrive_as_a_list(self):
        out = collect.normalize_daily(
            dt.date(2026, 8, 11), max_metrics=[{"generic": {"vo2MaxPreciseValue": 51.2}}]
        )
        assert out["vo2max"] == 51.2

    def test_empty_day_yields_only_nulls(self):
        out = collect.normalize_daily(dt.date(2026, 8, 11))
        assert out["date"] == "2026-08-11"
        assert all(value is None for key, value in out.items() if key != "date")

    def test_resting_hr_fallback_field(self):
        out = collect.normalize_daily(dt.date(2026, 8, 11), rhr={"restingHeartRate": 51})
        assert out["resting_hr"] == 51


class TestNormalizePredictions:
    def test_maps_the_four_distances(self):
        out = collect.normalize_predictions(
            {
                "calendarDate": "2026-08-11",
                "time5K": 1178,
                "time10K": 2456,
                "timeHalfMarathon": 5424,
                "timeMarathon": 11460,
            }
        )
        assert out["time_5k_s"] == 1178
        assert out["time_marathon_s"] == 11460
        assert out["date"] == "2026-08-11"

    def test_takes_the_newest_entry_from_a_list(self):
        out = collect.normalize_predictions(
            [{"time5K": 1200}, {"time5K": 1178, "calendarDate": "2026-08-11"}]
        )
        assert out["time_5k_s"] == 1178

    def test_empty_payload(self):
        assert collect.normalize_predictions(None) == {}
