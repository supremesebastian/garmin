from gdash import units


class TestConversion:
    def test_kilometres(self):
        assert units.distance(10000, "km") == 10.0

    def test_miles(self):
        assert units.distance(1609.344, "mi") == 1.0

    def test_unit_aliases(self):
        assert units.clean("Miles") == "mi"
        assert units.clean("imperial") == "mi"
        assert units.clean(None) == "km"
        assert units.clean("blödsinn") == "km"

    def test_pace_converts_with_the_unit(self):
        assert units.fmt_pace(300, "km") == "5:00/km"
        # 5:00/km sind 8:03/mi.
        assert units.fmt_pace(300, "mi") == "8:03/mi"

    def test_pace_without_value(self):
        assert units.fmt_pace(None) == "–"
        assert units.fmt_pace(0) == "–"

    def test_duration_formats(self):
        assert units.fmt_duration(3661) == "1:01:01"
        assert units.fmt_duration(125) == "2:05"
        assert units.fmt_hours_minutes(27000) == "7 h 30 min"

    def test_short_distance_uses_metres_for_intervals(self):
        assert units.fmt_short_distance(1000, "km") == "1000 m"
        assert units.fmt_short_distance(3000, "km") == "3,0 km"
        assert units.fmt_short_distance(1000, "mi") == "0,62 mi"


class TestSessionText:
    def test_rest_day(self):
        assert "Ruhetag" in units.session_text({"type": "rest"})

    def test_easy_run_in_kilometres(self):
        text = units.session_text({"type": "easy", "distance_m": 10000, "pace_s_per_km": 360}, "km")
        assert text == "Lockerer Dauerlauf über 10,0 km bei 6:00/km."

    def test_easy_run_in_miles(self):
        text = units.session_text({"type": "easy", "distance_m": 10000, "pace_s_per_km": 360}, "mi")
        assert "6,2 mi" in text
        assert "/mi" in text
        assert "km" not in text

    def test_intervals_spell_out_the_structure(self):
        session = {
            "type": "intervals",
            "warmup_m": 3000,
            "reps": 5,
            "rep_distance_m": 1000,
            "rep_pace_s_per_km": 260,
            "recovery_s": 120,
            "cooldown_m": 2000,
        }
        text = units.session_text(session, "km")
        assert "3,0 km einlaufen" in text
        assert "5 × 1000 m" in text
        assert "4:20/km" in text
        assert "2:00 Trabpause" in text
        assert "2,0 km auslaufen" in text

    def test_tempo_session(self):
        session = {
            "type": "tempo",
            "warmup_m": 3000,
            "steady_m": 8000,
            "steady_pace_s_per_km": 280,
            "cooldown_m": 3000,
        }
        text = units.session_text(session, "km")
        assert "8,0 km am Stück bei 4:40/km" in text

    def test_no_session(self):
        assert units.session_text(None) == "Keine Einheit geplant."


class TestAdviceTemplates:
    def test_fill_replaces_every_placeholder(self):
        text = units.fill(
            "Bisher {0} von geplanten {1}, also {2}.",
            [
                {"kind": "distance", "v": 45000},
                {"kind": "distance", "v": 60000},
                {"kind": "percent", "v": 75},
            ],
            "km",
        )
        assert text == "Bisher 45,0 km von geplanten 60,0 km, also 75 %."

    def test_fill_respects_the_unit(self):
        text = units.fill("{0}", [{"kind": "distance", "v": 1609.344}], "mi")
        assert text == "1,0 mi"

    def test_number_with_explicit_unit(self):
        assert units.fmt_value({"kind": "number", "v": 52.0, "unit": "ms"}, "km") == "52,0 ms"

    def test_duration_value(self):
        assert units.fmt_value({"kind": "duration", "v": 23400}, "km") == "6 h 30 min"

    def test_unknown_placeholder_index_is_left_alone(self):
        assert units.fill("{0} und {1}", [{"kind": "number", "v": 3}]) == "3 und {1}"
