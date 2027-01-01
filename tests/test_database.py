"""Integration tests with real SQLite files and offline source responses."""

import json
import sqlite3
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from scripts import garmin_sync, generate_charts_data, hevy_sync, stryd_sync
from scripts.database import Database
from tests.test_stryd_sync import SAMPLE_ACTIVITY


def test_sync_and_export(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FITNESS_DB", str(tmp_path / "private" / "tracker.sqlite3"))
    db = Database()
    day = datetime.now(UTC).date()
    garmin = Mock()
    garmin.get_activities_by_date.return_value = [
        {
            "activityId": i,
            "distance": distance,
            "activityType": {"typeKey": "running"},
            "activityName": "Run",
            "duration": 3600,
            "averageHR": 150,
        }
        for i, distance in enumerate([5000, 11580])
    ]
    garmin.get_sleep_data.side_effect = RuntimeError("unavailable")
    garmin.get_steps_data.return_value = [{"steps": 500}]
    garmin.get_heart_rates.return_value = {"restingHeartRate": 55}
    garmin.get_body_battery.return_value = []
    assert garmin_sync.sync_activities(garmin, db, day) == 2
    assert garmin_sync.sync_activities(garmin, db, day) == 0
    for _ in range(2):
        garmin_sync.sync_sleep_and_steps(garmin, db, day)
    activity = dict(SAMPLE_ACTIVITY, timestamp=(day - date(1970, 1, 1)).days * 86400)
    with patch.object(stryd_sync, "fetch_activities", return_value=[activity]):
        for _ in range(2):
            assert stryd_sync.sync_activities(db, Mock(), "", day, day + timedelta(days=1)) == (
                1,
                0,
                0,
            )
    workout = {
        "id": "abc",
        "start_time": f"{day}T08:00:00Z",
        "end_time": f"{day}T10:00:00Z",
        "exercises": [{"notes": "private", "sets": [{"weight_kg": 20, "reps": 5}]}],
    }
    with patch.object(hevy_sync, "fetch_hevy_workouts", return_value={"workouts": [workout]}):
        assert hevy_sync.sync_workouts(db, Mock(), {}) == (1, 0)
        assert hevy_sync.sync_workouts(db, Mock(), {}) == (0, 1)
    db.conn.close()

    output = tmp_path / "site" / "data.json"
    monkeypatch.setattr("sys.argv", ["generate", "--output", str(output)])
    generate_charts_data.main()
    data = json.loads(output.read_text())
    gym, short, long = data["sessions"]
    assert gym["duration_min"] == 60 and gym["volume_kg"] == 100
    assert short["power_w"] is None
    assert long["power_w"] == 230 and long["avg_hr"] == 150
    assert long["rpe"] == 5 and long["feeling"] == "Good"
    assert len(data["health"]) == 1
    assert data["health"][0]["resting_hr"] == 55
    assert "private" not in output.read_text()
    assert "external_id" not in output.read_text()


def test_tracking_boundary(tmp_path: Path) -> None:
    path = str(tmp_path / "test.sqlite3")
    db = Database(path)
    assert db.initial_end == datetime.now(UTC).date()
    assert db.first_day == db.initial_end - timedelta(days=30)
    db.conn.execute("UPDATE tracking SET first_day='2025-01-01'")
    db.conn.commit()
    db.conn.close()
    db = Database(path)
    assert db.first_day == date(2025, 1, 1)
    assert db.initial_end == date(2025, 1, 31)
    db.insert({"external_id": "garmin-42", "date": "2025-01-01"})
    assert not db.records("sessions", "2025-01-02")
    with pytest.raises(sqlite3.IntegrityError):
        db.insert({"external_id": "garmin-42", "date": "2025-01-01"})


def test_missing_database_does_not_create_empty_export(tmp_path: Path) -> None:
    path = tmp_path / "missing.sqlite3"
    with pytest.raises(sqlite3.OperationalError):
        Database(str(path), readonly=True)
    assert not path.exists()


def test_late_garmin_and_separate_runs() -> None:
    db = Database(":memory:")
    run = dict(date="2025-03-01", distance_km=5, training_type="Running")
    db.insert(dict(run, external_id="stryd-100", started_at=100, source="Stryd", rpe=4))
    db.add_garmin(dict(run, external_id="garmin-1", started_at=110, source="Garmin"))
    db.add_garmin(dict(run, external_id="garmin-2", started_at=3700, source="Garmin"))
    assert db.enrich_run("2025-03-01", 5, "stryd-100", {"rpe": 7, "power_w": 200}, 100)
    assert db.enrich_run("2025-03-01", 5, "stryd-3700", {"power_w": 220}, 3700)
    first, second = db.records("sessions", "")
    assert first["power_w"] == 200 and first["rpe"] == 4
    assert second["power_w"] == 220
    assert (
        len(
            stryd_sync.deduplicate_activities(
                [dict(timestamp=100, distance=5000), dict(timestamp=3700, distance=5000)]
            )
        )
        == 2
    )


def test_health_retry_keeps_manual_values() -> None:
    db = Database(":memory:")
    keys = dict(external_id="garmin-health-2025-02-01", date="2025-02-01")
    db.insert(dict(keys, notes="manual", steps=0), "health")
    db.fill_health(dict(keys, resting_hr=60, steps=5))
    (row,) = db.records("health", "")
    assert row["steps"] == 0 and row["resting_hr"] == 60 and row["notes"] == "manual"


def test_initial_hevy_paginates_and_stops_at_boundary() -> None:
    db = Database(":memory:")

    def workout(day: date) -> dict[str, str]:
        return {"id": str(day), "start_time": f"{day}T08:00:00Z", "end_time": f"{day}T09:00:00Z"}

    pages = [
        {
            "page_count": 3,
            "workouts": [workout(db.initial_end), workout(db.initial_end - timedelta(days=1))],
        },
        {
            "page_count": 3,
            "workouts": [workout(db.first_day), workout(db.first_day - timedelta(days=1))],
        },
    ]
    with patch.object(hevy_sync, "fetch_hevy_workouts", side_effect=pages) as fetch:
        assert hevy_sync.sync_workouts(db, Mock(), {}, date.min, db.initial_end) == (2, 0)
        assert fetch.call_count == 2
    assert [r["date"] for r in db.records("sessions", "")] == [
        str(db.first_day),
        str(db.initial_end - timedelta(days=1)),
    ]


def test_stryd_rejects_out_of_window_responses() -> None:
    db = Database(":memory:")
    activities = [
        dict(SAMPLE_ACTIVITY, timestamp=(day - date(1970, 1, 1)).days * 86400)
        for day in (db.first_day - timedelta(days=1), db.first_day, db.initial_end)
    ]
    with patch.object(stryd_sync, "fetch_activities", return_value=activities) as fetch:
        assert stryd_sync.sync_activities(db, Mock(), "", date.min, db.initial_end) == (0, 1, 0)
        assert fetch.call_args.args[2:4] == (db.first_day, db.initial_end)
    assert db.records("sessions", "")[0]["date"] == str(db.first_day)


def test_initial_garmin_continues_after_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FITNESS_DB", str(tmp_path / "test.sqlite3"))
    monkeypatch.setattr("sys.argv", ["garmin", "--initial"])
    db = Database()
    with (
        patch.object(garmin_sync, "get_garmin_client"),
        patch.object(
            garmin_sync, "sync_activities", side_effect=[RuntimeError(), *([0] * 29)]
        ) as sync,
        patch.object(garmin_sync, "sync_sleep_and_steps"),
        pytest.raises(SystemExit) as exc,
    ):
        garmin_sync.main()
    assert exc.value.code == 1
    assert [call.args[2] for call in sync.call_args_list] == [
        db.first_day + timedelta(days=i) for i in range(30)
    ]


def test_daily_summary_and_independent_fallbacks() -> None:
    db = Database(":memory:")
    garmin = Mock()
    garmin.get_sleep_data.return_value = None
    garmin.get_body_battery.return_value = []
    garmin.get_user_summary.side_effect = [
        {"totalSteps": 0, "restingHeartRate": 55},
        {"totalSteps": 900},
        RuntimeError("unavailable"),
    ]
    garmin.get_heart_rates.return_value = {"restingHeartRate": 60}
    garmin.get_steps_data.return_value = [{"steps": 200}]
    for offset in range(3):
        garmin_sync.sync_sleep_and_steps(garmin, db, db.first_day + timedelta(days=offset))
    assert [(r["steps"], r["resting_hr"]) for r in db.records("health", "")] == [
        (0, 55),
        (900, 60),
        (200, 60),
    ]
    assert garmin.get_steps_data.call_count == 1
    assert garmin.get_heart_rates.call_count == 2


def test_daily_ranges_preserve_zero_and_recover_missing_fields() -> None:
    garmin = Mock()
    garmin.connectapi.side_effect = [
        {"data": [{"calendarDate": "2026-12-01", "totalSteps": 0}]},
        {
            "allMetrics": {
                "metricsMap": {
                    "WELLNESS_RESTING_HEART_RATE": [
                        {"calendarDate": "2026-12-01", "value": 55},
                        {"calendarDate": "2026-12-02", "value": None},
                    ]
                }
            }
        },
    ]
    garmin.get_daily_steps.return_value = [
        {"calendarDate": "2026-12-01", "totalSteps": 10},
        {"calendarDate": "2026-12-02", "totalSteps": 1000},
        {"calendarDate": "2026-11-30", "totalSteps": 900},
    ]
    assert garmin_sync.fetch_daily_metrics(garmin, date(2026, 12, 1), date(2026, 12, 2)) == {
        "2026-12-01": {"totalSteps": 0, "restingHeartRate": 55},
        "2026-12-02": {"totalSteps": 1000},
    }


def test_manual_sync_includes_today_without_partial_health(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FITNESS_DB", str(tmp_path / "test.sqlite3"))
    monkeypatch.setattr("sys.argv", ["garmin", "--days", "3", "--today-activities"])
    today = datetime.now(UTC).date()
    completed = [today - timedelta(days=i) for i in (3, 2, 1)]
    with (
        patch.object(garmin_sync, "get_garmin_client"),
        patch.object(garmin_sync, "fetch_daily_metrics", return_value={}) as metrics,
        patch.object(garmin_sync, "sync_activities", return_value=0) as activities,
        patch.object(garmin_sync, "sync_sleep_and_steps") as health,
    ):
        garmin_sync.main()
    assert [call.args[2] for call in activities.call_args_list] == [*completed, today]
    assert [call.args[2] for call in health.call_args_list] == completed
    assert metrics.call_args.args[1:] == (completed[0], completed[-1])
