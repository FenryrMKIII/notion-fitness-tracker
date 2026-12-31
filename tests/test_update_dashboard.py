"""Tests for scripts/update_dashboard.py — all pure functions."""

from datetime import date
from typing import Any

from scripts.update_dashboard import (
    HealthWeek,
    RunningPeriod,
    TrainingLoad,
    TrainingWeek,
    _most_common,
    _safe_avg,
    calculate_health_week,
    calculate_running_period,
    calculate_training_load,
    calculate_training_week,
    detect_overreaching,
    generate_correlation_insights,
    generate_health_insights,
    generate_health_takeaway,
    generate_hr_insight,
    generate_recovery_health_insight,
    generate_recovery_insight,
    generate_running_biomechanics_insight,
    generate_running_power_insight,
    generate_running_takeaway,
    generate_running_trend_insight,
    generate_sleep_insight,
    generate_strength_insight,
    generate_training_insights,
    generate_training_takeaway,
    get_period_boundaries,
    get_week_boundaries,
    group_by_period,
    group_by_week,
    trend_direction,
)


class TestGetWeekBoundaries:
    def test_returns_4_weeks(self) -> None:
        weeks = get_week_boundaries(date(2026, 2, 8))  # Sunday
        assert len(weeks) == 4

    def test_weeks_are_monday_to_sunday(self) -> None:
        weeks = get_week_boundaries(date(2026, 2, 5))  # Thursday
        for monday, sunday, _ in weeks:
            assert monday.weekday() == 0  # Monday
            assert sunday.weekday() == 6  # Sunday

    def test_most_recent_first(self) -> None:
        weeks = get_week_boundaries(date(2026, 2, 5))
        mondays = [m for m, _s, _l in weeks]
        assert mondays == sorted(mondays, reverse=True)

    def test_labels_contain_dates(self) -> None:
        weeks = get_week_boundaries(date(2026, 2, 5))
        for _m, _s, label in weeks:
            assert "\u2013" in label

    def test_current_week_includes_today(self) -> None:
        today = date(2026, 2, 5)  # Thursday
        weeks = get_week_boundaries(today)
        monday, sunday, _ = weeks[0]
        assert monday <= today <= sunday


# ---------------------------------------------------------------------------
# get_period_boundaries (month / quarter / year)
# ---------------------------------------------------------------------------


class TestGetPeriodBoundaries:
    def test_month_count_and_labels(self) -> None:
        periods = get_period_boundaries(date(2026, 3, 15), "month", 6)
        assert len(periods) == 6
        assert periods[0][2] == "Mar 2026"
        assert periods[5][2] == "Oct 2025"

    def test_month_start_end(self) -> None:
        periods = get_period_boundaries(date(2026, 2, 15), "month", 1)
        start, end, _ = periods[0]
        assert start == date(2026, 2, 1)
        assert end == date(2026, 2, 28)

    def test_quarter_count_and_labels(self) -> None:
        periods = get_period_boundaries(date(2026, 5, 1), "quarter", 4)
        assert len(periods) == 4
        assert periods[0][2] == "Q2 2026"
        assert periods[1][2] == "Q1 2026"
        assert periods[2][2] == "Q4 2025"
        assert periods[3][2] == "Q3 2025"

    def test_quarter_boundaries(self) -> None:
        periods = get_period_boundaries(date(2026, 7, 15), "quarter", 1)
        start, end, label = periods[0]
        assert label == "Q3 2026"
        assert start == date(2026, 7, 1)
        assert end == date(2026, 9, 30)

    def test_year_count_and_labels(self) -> None:
        periods = get_period_boundaries(date(2026, 6, 1), "year", 2)
        assert len(periods) == 2
        assert periods[0][2] == "2026"
        assert periods[1][2] == "2025"

    def test_year_boundaries(self) -> None:
        periods = get_period_boundaries(date(2026, 1, 1), "year", 1)
        start, end, _ = periods[0]
        assert start == date(2026, 1, 1)
        assert end == date(2026, 12, 31)

    def test_month_wraps_year(self) -> None:
        periods = get_period_boundaries(date(2026, 1, 15), "month", 3)
        labels = [p[2] for p in periods]
        assert labels == ["Jan 2026", "Dec 2025", "Nov 2025"]


# ---------------------------------------------------------------------------
# group_by_week / group_by_period
# ---------------------------------------------------------------------------


class TestGroupByWeek:
    def test_basic_grouping(self) -> None:
        weeks = get_week_boundaries(date(2026, 2, 8))
        records = [
            {"date": "2026-02-03"},  # Week of Feb 2
            {"date": "2026-02-07"},  # Week of Feb 2
            {"date": "2026-01-27"},  # Week of Jan 26
        ]
        buckets = group_by_week(records, weeks)
        assert len(buckets[0]) == 2  # current week
        assert len(buckets[1]) == 1  # prior week

    def test_records_outside_range_excluded(self) -> None:
        weeks = get_week_boundaries(date(2026, 2, 8))
        records = [{"date": "2025-01-01"}]
        buckets = group_by_week(records, weeks)
        total = sum(len(b) for b in buckets)
        assert total == 0

    def test_none_date_skipped(self) -> None:
        weeks = get_week_boundaries(date(2026, 2, 8))
        records = [{"date": None}, {"date": "2026-02-03"}]
        buckets = group_by_week(records, weeks)
        total = sum(len(b) for b in buckets)
        assert total == 1

    def test_date_objects_accepted(self) -> None:
        weeks = get_week_boundaries(date(2026, 2, 8))
        records = [{"date": date(2026, 2, 3)}]
        buckets = group_by_week(records, weeks)
        total = sum(len(b) for b in buckets)
        assert total == 1


class TestGroupByPeriod:
    def test_monthly_grouping(self) -> None:
        periods = get_period_boundaries(date(2026, 2, 15), "month", 2)
        records = [
            {"date": "2026-02-10"},
            {"date": "2026-01-15"},
        ]
        buckets = group_by_period(records, periods)
        assert len(buckets[0]) == 1
        assert len(buckets[1]) == 1

    def test_yearly_grouping(self) -> None:
        periods = get_period_boundaries(date(2026, 6, 1), "year", 2)
        records = [
            {"date": "2026-03-01"},
            {"date": "2025-06-15"},
        ]
        buckets = group_by_period(records, periods)
        assert len(buckets[0]) == 1
        assert len(buckets[1]) == 1


class TestCalculateTrainingWeek:
    def test_basic_metrics(self) -> None:
        records = [
            {
                "date": "2026-02-03",
                "training_type": "Running",
                "duration_min": 45,
                "distance_km": 8.0,
                "volume_kg": 0,
                "feeling": "Good",
            },
            {
                "date": "2026-02-04",
                "training_type": "Gym-Strength",
                "duration_min": 60,
                "distance_km": 0,
                "volume_kg": 5000,
                "feeling": "Great",
            },
        ]
        tw = calculate_training_week(records, "Feb 03 \u2013 Feb 09")
        assert tw.sessions == 2
        assert tw.active_days == 2
        assert tw.running_km == 8.0
        assert tw.running_count == 1
        assert tw.gym_sessions == 1
        assert tw.gym_volume == 5000.0
        assert tw.gym_volume_per_session == 5000.0
        assert tw.total_duration_min == 105
        assert tw.feeling_avg == 4.5  # (4+5)/2

    def test_empty_week(self) -> None:
        tw = calculate_training_week([], "Empty Week")
        assert tw.sessions == 0
        assert tw.active_days == 0
        assert tw.running_km == 0.0
        assert tw.gym_volume == 0.0
        assert tw.feeling_avg == 0.0
        assert tw.gym_volume_per_session == 0.0

    def test_tough_sessions(self) -> None:
        records = [
            {
                "date": "2026-02-03",
                "training_type": "Running",
                "duration_min": 30,
                "distance_km": 5,
                "volume_kg": 0,
                "feeling": "Tired",
            },
            {
                "date": "2026-02-04",
                "training_type": "Running",
                "duration_min": 30,
                "distance_km": 5,
                "volume_kg": 0,
                "feeling": "Exhausted",
            },
        ]
        tw = calculate_training_week(records, "test")
        assert tw.tough_sessions == 2

    def test_same_day_multiple_sessions(self) -> None:
        records = [
            {
                "date": "2026-02-03",
                "training_type": "Running",
                "duration_min": 30,
                "distance_km": 5,
                "volume_kg": 0,
                "feeling": "Good",
            },
            {
                "date": "2026-02-03",
                "training_type": "Gym-Strength",
                "duration_min": 60,
                "distance_km": 0,
                "volume_kg": 3000,
                "feeling": "Good",
            },
        ]
        tw = calculate_training_week(records, "test")
        assert tw.sessions == 2
        assert tw.active_days == 1  # same day

    def test_none_values_handled(self) -> None:
        records = [
            {
                "date": "2026-02-03",
                "training_type": None,
                "duration_min": None,
                "distance_km": None,
                "volume_kg": None,
                "feeling": None,
            },
        ]
        tw = calculate_training_week(records, "test")
        assert tw.sessions == 1
        assert tw.total_duration_min == 0
        assert tw.feeling_avg == 0.0

    def test_longest_run(self) -> None:
        records = [
            {
                "date": "2026-02-03",
                "training_type": "Running",
                "duration_min": 30,
                "distance_km": 5.0,
                "volume_kg": 0,
                "feeling": None,
            },
            {
                "date": "2026-02-04",
                "training_type": "Running",
                "duration_min": 60,
                "distance_km": 12.5,
                "volume_kg": 0,
                "feeling": None,
            },
        ]
        tw = calculate_training_week(records, "test")
        assert tw.longest_run_km == 12.5


# ---------------------------------------------------------------------------
# feeling_pct
# ---------------------------------------------------------------------------


class TestFeelingPct:
    def test_all_good_great(self) -> None:
        records = [
            {
                "date": "2026-02-03",
                "training_type": "Running",
                "duration_min": 30,
                "distance_km": 5,
                "volume_kg": 0,
                "feeling": "Good",
            },
            {
                "date": "2026-02-04",
                "training_type": "Running",
                "duration_min": 30,
                "distance_km": 5,
                "volume_kg": 0,
                "feeling": "Great",
            },
        ]
        tw = calculate_training_week(records, "test")
        assert tw.feeling_pct == 100.0

    def test_mixed_feelings(self) -> None:
        records = [
            {
                "date": "2026-02-03",
                "training_type": "Running",
                "duration_min": 30,
                "distance_km": 5,
                "volume_kg": 0,
                "feeling": "Good",
            },
            {
                "date": "2026-02-04",
                "training_type": "Running",
                "duration_min": 30,
                "distance_km": 5,
                "volume_kg": 0,
                "feeling": "Okay",
            },
            {
                "date": "2026-02-05",
                "training_type": "Running",
                "duration_min": 30,
                "distance_km": 5,
                "volume_kg": 0,
                "feeling": "Tired",
            },
            {
                "date": "2026-02-06",
                "training_type": "Running",
                "duration_min": 30,
                "distance_km": 5,
                "volume_kg": 0,
                "feeling": "Great",
            },
        ]
        tw = calculate_training_week(records, "test")
        assert tw.feeling_pct == 50.0  # 2 out of 4

    def test_no_feelings(self) -> None:
        records = [
            {
                "date": "2026-02-03",
                "training_type": "Running",
                "duration_min": 30,
                "distance_km": 5,
                "volume_kg": 0,
                "feeling": None,
            },
        ]
        tw = calculate_training_week(records, "test")
        assert tw.feeling_pct == 0.0

    def test_all_tough(self) -> None:
        records = [
            {
                "date": "2026-02-03",
                "training_type": "Running",
                "duration_min": 30,
                "distance_km": 5,
                "volume_kg": 0,
                "feeling": "Tired",
            },
            {
                "date": "2026-02-04",
                "training_type": "Running",
                "duration_min": 30,
                "distance_km": 5,
                "volume_kg": 0,
                "feeling": "Exhausted",
            },
        ]
        tw = calculate_training_week(records, "test")
        assert tw.feeling_pct == 0.0


# ---------------------------------------------------------------------------
# calculate_running_period
# ---------------------------------------------------------------------------


class TestCalculateRunningPeriod:
    def _make_run(self, **kwargs: float | int | str | None) -> dict[str, Any]:
        base: dict[str, Any] = {
            "date": "2026-02-03",
            "training_type": "Running",
            "duration_min": 45,
            "distance_km": 8.0,
            "volume_kg": 0,
            "feeling": "Good",
            "power_w": 250,
            "rss": 80,
            "critical_power_w": 240,
            "cadence_spm": 178,
            "stride_length_m": 1.15,
            "ground_contact_ms": 215,
            "vertical_oscillation_cm": 7.2,
            "leg_spring_stiffness": 10.5,
            "rpe": 6,
            "avg_hr": 155,
            "temperature_c": 12,
            "wind_speed": 15,
            "source": "Garmin",
        }
        base.update(kwargs)
        return base

    def test_basic_running_period(self) -> None:
        records = [self._make_run(), self._make_run(distance_km=10.0)]
        rp = calculate_running_period(records, "W1")
        assert rp.run_count == 2
        assert rp.total_km == 18.0
        assert rp.total_duration_min == 90
        assert rp.avg_power_w == 250.0
        assert rp.total_rss == 160.0
        assert rp.avg_rss_per_run == 80.0

    def test_empty_records(self) -> None:
        rp = calculate_running_period([], "empty")
        assert rp.run_count == 0
        assert rp.total_km == 0.0
        assert rp.avg_power_w == 0.0

    def test_no_running_records(self) -> None:
        records = [
            {
                "date": "2026-02-03",
                "training_type": "Gym-Strength",
                "duration_min": 60,
                "distance_km": 0,
                "volume_kg": 5000,
                "feeling": "Good",
            },
        ]
        rp = calculate_running_period(records, "W1")
        assert rp.run_count == 0
        assert rp.total_km == 0.0

    def test_power_to_hr_ratio(self) -> None:
        records = [self._make_run(power_w=200, avg_hr=160)]
        rp = calculate_running_period(records, "W1")
        assert rp.power_to_hr_ratio == 1.25

    def test_power_to_hr_zero_hr(self) -> None:
        records = [self._make_run(avg_hr=None)]
        rp = calculate_running_period(records, "W1")
        assert rp.power_to_hr_ratio == 0.0

    def test_avg_pace(self) -> None:
        records = [self._make_run(duration_min=50, distance_km=10.0)]
        rp = calculate_running_period(records, "W1")
        assert rp.avg_pace_min_per_km == 5.0

    def test_avg_pace_zero_distance(self) -> None:
        records = [self._make_run(distance_km=0)]
        rp = calculate_running_period(records, "W1")
        assert rp.avg_pace_min_per_km == 0.0

    def test_none_power_values(self) -> None:
        records = [self._make_run(power_w=None, rss=None, cadence_spm=None)]
        rp = calculate_running_period(records, "W1")
        assert rp.avg_power_w == 0.0
        assert rp.total_rss == 0.0
        assert rp.avg_cadence_spm == 0.0


# ---------------------------------------------------------------------------
# calculate_health_week
# ---------------------------------------------------------------------------


class TestMostCommon:
    def test_single_value(self) -> None:
        assert _most_common(["GOOD"]) == "GOOD"

    def test_mode(self) -> None:
        assert _most_common(["GOOD", "FAIR", "GOOD"]) == "GOOD"

    def test_empty(self) -> None:
        assert _most_common([]) == ""

    def test_tie_returns_one(self) -> None:
        result = _most_common(["GOOD", "FAIR"])
        assert result in ("GOOD", "FAIR")


class TestCalculateHealthWeek:
    def test_basic_averages(self) -> None:
        records = [
            {
                "sleep_hours": 7.0,
                "sleep_quality": "GOOD",
                "resting_hr": 55,
                "steps": 8000,
                "body_battery": 65,
                "status": "Normal",
            },
            {
                "sleep_hours": 8.0,
                "sleep_quality": "EXCELLENT",
                "resting_hr": 52,
                "steps": 10000,
                "body_battery": 80,
                "status": "Normal",
            },
        ]
        hw = calculate_health_week(records, "test")
        assert hw.entries == 2
        assert hw.avg_sleep_hours == 7.5
        assert hw.sleep_quality_mode in ("GOOD", "EXCELLENT")
        assert hw.avg_resting_hr == 53.5
        assert hw.avg_steps == 9000.0
        assert hw.avg_body_battery == 72.5

    def test_sleep_quality_mode(self) -> None:
        records = [
            {
                "sleep_hours": 7.0,
                "sleep_quality": "GOOD",
                "resting_hr": None,
                "steps": None,
                "body_battery": None,
                "status": None,
            },
            {
                "sleep_hours": 7.5,
                "sleep_quality": "GOOD",
                "resting_hr": None,
                "steps": None,
                "body_battery": None,
                "status": None,
            },
            {
                "sleep_hours": 8.0,
                "sleep_quality": "EXCELLENT",
                "resting_hr": None,
                "steps": None,
                "body_battery": None,
                "status": None,
            },
        ]
        hw = calculate_health_week(records, "test")
        assert hw.sleep_quality_mode == "GOOD"

    def test_empty_week(self) -> None:
        hw = calculate_health_week([], "empty")
        assert hw.entries == 0
        assert hw.avg_sleep_hours == 0.0
        assert hw.sleep_quality_mode == ""

    def test_none_values_excluded(self) -> None:
        records = [
            {
                "sleep_hours": 7.0,
                "sleep_quality": None,
                "resting_hr": None,
                "steps": None,
                "body_battery": None,
                "status": None,
            },
        ]
        hw = calculate_health_week(records, "test")
        assert hw.avg_sleep_hours == 7.0
        assert hw.sleep_quality_mode == ""

    def test_status_counts(self) -> None:
        records = [
            {
                "sleep_hours": None,
                "sleep_quality": None,
                "resting_hr": None,
                "steps": None,
                "body_battery": None,
                "status": "Sick",
            },
            {
                "sleep_hours": None,
                "sleep_quality": None,
                "resting_hr": None,
                "steps": None,
                "body_battery": None,
                "status": "Sick",
            },
            {
                "sleep_hours": None,
                "sleep_quality": None,
                "resting_hr": None,
                "steps": None,
                "body_battery": None,
                "status": "Injured",
            },
            {
                "sleep_hours": None,
                "sleep_quality": None,
                "resting_hr": None,
                "steps": None,
                "body_battery": None,
                "status": "Rest Day",
            },
        ]
        hw = calculate_health_week(records, "test")
        assert hw.sick_days == 2
        assert hw.injured_days == 1
        assert hw.rest_days == 1


# ---------------------------------------------------------------------------
# Training load & ACWR
# ---------------------------------------------------------------------------


class TestCalculateTrainingLoad:
    def test_optimal_load(self) -> None:
        periods = [
            RunningPeriod(label="W1", total_rss=100),
            RunningPeriod(label="W2", total_rss=90),
            RunningPeriod(label="W3", total_rss=95),
            RunningPeriod(label="W4", total_rss=100),
        ]
        tl = calculate_training_load(periods)
        assert tl.acute_load == 100.0
        assert tl.chronic_load == 95.0  # (90+95+100)/3
        assert 0.8 <= tl.acwr <= 1.3
        assert tl.load_status == "optimal"

    def test_danger_load(self) -> None:
        periods = [
            RunningPeriod(label="W1", total_rss=200),
            RunningPeriod(label="W2", total_rss=80),
            RunningPeriod(label="W3", total_rss=80),
            RunningPeriod(label="W4", total_rss=80),
        ]
        tl = calculate_training_load(periods)
        assert tl.acwr > 1.5
        assert tl.load_status == "danger"

    def test_detraining(self) -> None:
        periods = [
            RunningPeriod(label="W1", total_rss=30),
            RunningPeriod(label="W2", total_rss=100),
            RunningPeriod(label="W3", total_rss=100),
            RunningPeriod(label="W4", total_rss=100),
        ]
        tl = calculate_training_load(periods)
        assert tl.acwr < 0.8
        assert tl.load_status == "detraining"

    def test_caution_load(self) -> None:
        periods = [
            RunningPeriod(label="W1", total_rss=140),
            RunningPeriod(label="W2", total_rss=100),
            RunningPeriod(label="W3", total_rss=100),
            RunningPeriod(label="W4", total_rss=100),
        ]
        tl = calculate_training_load(periods)
        assert 1.3 < tl.acwr <= 1.5
        assert tl.load_status == "caution"

    def test_empty_periods(self) -> None:
        tl = calculate_training_load([])
        assert tl.acwr == 0.0
        assert tl.load_status == ""

    def test_single_period(self) -> None:
        periods = [RunningPeriod(label="W1", total_rss=100)]
        tl = calculate_training_load(periods)
        assert tl.acwr == 1.0
        assert tl.load_status == "optimal"


# ---------------------------------------------------------------------------
# Overreaching detection
# ---------------------------------------------------------------------------


class TestDetectOverreaching:
    def test_no_warnings_optimal(self) -> None:
        load = TrainingLoad(acwr=1.0, load_status="optimal")
        hws = [HealthWeek(avg_body_battery=70), HealthWeek(avg_body_battery=70)]
        assert detect_overreaching(load, hws) == []

    def test_warning_battery_declining(self) -> None:
        load = TrainingLoad(acwr=1.4, load_status="caution")
        hws = [
            HealthWeek(avg_body_battery=50, avg_sleep_hours=7, avg_resting_hr=55),
            HealthWeek(avg_body_battery=70, avg_sleep_hours=7, avg_resting_hr=55),
        ]
        warnings = detect_overreaching(load, hws)
        assert len(warnings) >= 1
        assert "battery" in warnings[0].lower()

    def test_warning_sleep_declining(self) -> None:
        load = TrainingLoad(acwr=1.4, load_status="caution")
        hws = [
            HealthWeek(avg_body_battery=70, avg_sleep_hours=5.5, avg_resting_hr=55),
            HealthWeek(avg_body_battery=70, avg_sleep_hours=7.5, avg_resting_hr=55),
        ]
        warnings = detect_overreaching(load, hws)
        assert any("sleep" in w.lower() for w in warnings)

    def test_warning_hr_elevated(self) -> None:
        load = TrainingLoad(acwr=1.4, load_status="caution")
        hws = [
            HealthWeek(avg_body_battery=70, avg_sleep_hours=7, avg_resting_hr=66),
            HealthWeek(avg_body_battery=70, avg_sleep_hours=7, avg_resting_hr=55),
        ]
        warnings = detect_overreaching(load, hws)
        assert any("hr" in w.lower() for w in warnings)

    def test_no_warnings_insufficient_data(self) -> None:
        load = TrainingLoad(acwr=1.5, load_status="caution")
        hws = [HealthWeek(avg_body_battery=50)]
        assert detect_overreaching(load, hws) == []


# ---------------------------------------------------------------------------
# trend_direction
# ---------------------------------------------------------------------------


class TestTrendDirection:
    def test_up(self) -> None:
        assert trend_direction(110, 100) == "up"

    def test_down(self) -> None:
        assert trend_direction(90, 100) == "down"

    def test_stable(self) -> None:
        assert trend_direction(102, 100) == "stable"

    def test_zero_prev_with_current(self) -> None:
        assert trend_direction(5, 0) == "up"

    def test_zero_both(self) -> None:
        assert trend_direction(0, 0) == "stable"

    def test_exact_threshold_up(self) -> None:
        # 5.1% increase
        assert trend_direction(105.1, 100) == "up"

    def test_exact_threshold_down(self) -> None:
        # 5.1% decrease
        assert trend_direction(94.9, 100) == "down"


class TestSafeAvg:
    def test_normal(self) -> None:
        assert _safe_avg([10.0, 20.0]) == 15.0

    def test_empty(self) -> None:
        assert _safe_avg([]) == 0.0

    def test_single(self) -> None:
        assert _safe_avg([5.0]) == 5.0


class TestGenerateTrainingInsights:
    def test_with_prior_weeks(self) -> None:
        weeks = [
            TrainingWeek(
                label="W1", sessions=5, total_duration_min=300, gym_volume=10000, running_km=20
            ),
            TrainingWeek(
                label="W2", sessions=3, total_duration_min=200, gym_volume=8000, running_km=15
            ),
            TrainingWeek(
                label="W3", sessions=3, total_duration_min=200, gym_volume=8000, running_km=15
            ),
        ]
        insights = generate_training_insights(weeks)
        assert len(insights) == 4
        assert "Sessions" in insights[0]
        assert "Duration" in insights[1]

    def test_single_week(self) -> None:
        weeks = [TrainingWeek(label="W1", sessions=3)]
        insights = generate_training_insights(weeks)
        assert len(insights) == 4
        assert "3" in insights[0]

    def test_empty(self) -> None:
        assert generate_training_insights([]) == []


class TestGenerateHealthInsights:
    def test_with_prior_weeks(self) -> None:
        weeks = [
            HealthWeek(
                label="W1",
                avg_sleep_hours=7.5,
                avg_resting_hr=55,
                avg_steps=9000,
                avg_body_battery=70,
            ),
            HealthWeek(
                label="W2",
                avg_sleep_hours=7.0,
                avg_resting_hr=58,
                avg_steps=8000,
                avg_body_battery=65,
            ),
        ]
        insights = generate_health_insights(weeks)
        assert len(insights) == 4
        assert "Sleep" in insights[0]

    def test_empty(self) -> None:
        assert generate_health_insights([]) == []


class TestGenerateTrainingTakeaway:
    def test_with_data(self) -> None:
        weeks = [
            TrainingWeek(
                label="W1",
                sessions=4,
                active_days=3,
                gym_volume=8000,
                running_km=15,
                feeling_avg=4.2,
            ),
        ]
        takeaway = generate_training_takeaway(weeks)
        assert "4 sessions" in takeaway
        assert "8000kg" in takeaway.replace(",", "")

    def test_no_sessions(self) -> None:
        weeks = [TrainingWeek(label="W1")]
        takeaway = generate_training_takeaway(weeks)
        assert "No training data" in takeaway

    def test_empty(self) -> None:
        assert "No training data" in generate_training_takeaway([])


class TestGenerateHealthTakeaway:
    def test_with_data(self) -> None:
        weeks = [
            HealthWeek(
                label="W1", avg_sleep_hours=7.5, avg_resting_hr=55, avg_steps=9000, entries=7
            ),
        ]
        takeaway = generate_health_takeaway(weeks)
        assert "7.5h" in takeaway

    def test_no_data(self) -> None:
        weeks = [HealthWeek(label="W1")]
        assert "No health data" in generate_health_takeaway(weeks)


# ---------------------------------------------------------------------------
# New themed insight generators
# ---------------------------------------------------------------------------


class TestRunningPowerInsight:
    def test_with_data(self) -> None:
        periods = [
            RunningPeriod(
                label="W1",
                run_count=3,
                avg_power_w=250,
                total_rss=120,
                avg_rss_per_run=40,
                power_to_hr_ratio=1.5,
            ),
            RunningPeriod(
                label="W2", run_count=2, avg_power_w=240, total_rss=100, avg_rss_per_run=50
            ),
        ]
        result = generate_running_power_insight(periods)
        assert "250" in result
        assert "RSS" in result
        assert "Power:HR" in result

    def test_no_data(self) -> None:
        result = generate_running_power_insight([])
        assert "No running data" in result

    def test_no_runs(self) -> None:
        periods = [RunningPeriod(label="W1", run_count=0)]
        result = generate_running_power_insight(periods)
        assert "No running data" in result


class TestRunningBiomechanicsInsight:
    def test_with_data(self) -> None:
        periods = [
            RunningPeriod(
                label="W1",
                run_count=3,
                avg_cadence_spm=178,
                avg_stride_length_m=1.15,
                avg_ground_contact_ms=215,
                avg_vertical_oscillation_cm=7.2,
                avg_leg_spring_stiffness=10.5,
            ),
        ]
        result = generate_running_biomechanics_insight(periods)
        assert "Cadence" in result
        assert "178" in result

    def test_no_data(self) -> None:
        result = generate_running_biomechanics_insight([])
        assert "No running" in result


class TestRunningTakeaway:
    def test_with_data(self) -> None:
        periods = [
            RunningPeriod(
                label="W1",
                run_count=3,
                total_km=25,
                avg_power_w=250,
                avg_pace_min_per_km=5.5,
                avg_rpe=6,
            ),
        ]
        result = generate_running_takeaway(periods)
        assert "3 runs" in result
        assert "25km" in result

    def test_no_runs(self) -> None:
        periods = [RunningPeriod(label="W1", run_count=0)]
        result = generate_running_takeaway(periods)
        assert "No runs" in result


class TestSleepInsight:
    def test_with_data(self) -> None:
        weeks = [
            HealthWeek(label="W1", entries=7, avg_sleep_hours=7.5, sleep_quality_mode="GOOD"),
            HealthWeek(label="W2", entries=7, avg_sleep_hours=7.0),
        ]
        result = generate_sleep_insight(weeks)
        assert "7.5" in result
        assert "GOOD" in result

    def test_no_data(self) -> None:
        result = generate_sleep_insight([])
        assert "No sleep data" in result


class TestHrInsight:
    def test_with_data(self) -> None:
        weeks = [
            HealthWeek(label="W1", entries=7, avg_resting_hr=55),
            HealthWeek(label="W2", entries=7, avg_resting_hr=58),
        ]
        result = generate_hr_insight(weeks)
        assert "55" in result

    def test_no_data(self) -> None:
        result = generate_hr_insight([])
        assert "No HR data" in result


class TestRecoveryHealthInsight:
    def test_with_data(self) -> None:
        weeks = [
            HealthWeek(label="W1", entries=7, avg_body_battery=70, avg_steps=9000),
            HealthWeek(label="W2", entries=7, avg_body_battery=65, avg_steps=8000),
        ]
        result = generate_recovery_health_insight(weeks)
        assert "70" in result
        assert "Steps" in result

    def test_no_data(self) -> None:
        result = generate_recovery_health_insight([])
        assert "No recovery data" in result


class TestRunningTrendInsight:
    def test_with_data(self) -> None:
        weeks = [
            TrainingWeek(label="W1", running_km=25, longest_run_km=12),
            TrainingWeek(label="W2", running_km=20),
        ]
        periods = [
            RunningPeriod(label="W1", run_count=3, total_km=25, avg_power_w=250),
        ]
        result = generate_running_trend_insight(weeks, periods)
        assert "3 runs" in result
        assert "25km" in result

    def test_no_data(self) -> None:
        result = generate_running_trend_insight([], [])
        assert "No running data" in result


class TestStrengthInsight:
    def test_with_data(self) -> None:
        weeks = [
            TrainingWeek(label="W1", gym_sessions=3, gym_volume=15000, gym_volume_per_session=5000),
            TrainingWeek(label="W2", gym_sessions=2, gym_volume=10000),
        ]
        result = generate_strength_insight(weeks)
        assert "3 sessions" in result
        assert "15000" in result

    def test_no_gym(self) -> None:
        weeks = [TrainingWeek(label="W1", gym_sessions=0)]
        result = generate_strength_insight(weeks)
        assert "No gym" in result


class TestRecoveryInsight:
    def test_with_data(self) -> None:
        weeks = [TrainingWeek(label="W1", feeling_pct=75, tough_sessions=1)]
        health = [HealthWeek(label="W1", entries=7, avg_body_battery=70, avg_resting_hr=55)]
        result = generate_recovery_insight(weeks, health)
        assert "75" in result
        assert "battery" in result.lower()

    def test_no_data(self) -> None:
        result = generate_recovery_insight([], [])
        assert "No data" in result


class TestCorrelationInsights:
    def test_optimal_load(self) -> None:
        load = TrainingLoad(acwr=1.1, load_status="optimal")
        result = generate_correlation_insights([], [], [], load)
        assert "optimal" in result.lower()

    def test_volume_up_battery_down(self) -> None:
        weeks = [
            TrainingWeek(label="W1", total_duration_min=400),
            TrainingWeek(label="W2", total_duration_min=200),
        ]
        health = [
            HealthWeek(label="W1", avg_body_battery=50),
            HealthWeek(label="W2", avg_body_battery=70),
        ]
        load = TrainingLoad(acwr=1.1, load_status="optimal")
        result = generate_correlation_insights(weeks, health, [], load)
        assert "overtraining" in result.lower()

    def test_insufficient_data(self) -> None:
        result = generate_correlation_insights([], [], [], TrainingLoad())
        assert "Insufficient" in result
