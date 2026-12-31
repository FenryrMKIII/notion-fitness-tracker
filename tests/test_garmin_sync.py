"""Tests for scripts.garmin_sync helper functions."""

from datetime import date
from pathlib import Path

import pytest

from scripts.garmin_sync import (
    GARMIN_TYPE_MAPPING,
    build_health_properties,
    extract_body_battery,
    extract_resting_hr,
    extract_sleep_data,
    extract_steps,
    garmin_type_to_training_type,
)

# ---------------------------------------------------------------------------
# garmin_type_to_training_type
# ---------------------------------------------------------------------------


class TestGarminTypeToTrainingType:
    def test_running(self) -> None:
        assert garmin_type_to_training_type("running") == "Running"

    def test_trail_running(self) -> None:
        assert garmin_type_to_training_type("trail_running") == "Running"

    def test_cycling_maps_to_specifics(self) -> None:
        """Cycling should map to 'Specifics', not 'Running' (bug fix)."""
        assert garmin_type_to_training_type("cycling") == "Specifics"

    def test_unknown_type_defaults_to_specifics(self) -> None:
        assert garmin_type_to_training_type("surfing") == "Specifics"

    def test_hiit(self) -> None:
        assert garmin_type_to_training_type("hiit") == "Gym-Crossfit"

    def test_strength_training(self) -> None:
        assert garmin_type_to_training_type("strength_training") == "Gym-Strength"

    def test_walking(self) -> None:
        assert garmin_type_to_training_type("walking") == "Mobility"

    def test_case_insensitive(self) -> None:
        assert garmin_type_to_training_type("RUNNING") == "Running"
        assert garmin_type_to_training_type("Cycling") == "Specifics"


class TestMappingCoverage:
    """Verify that every key in the mapping dict is exercised above."""

    def test_all_keys_have_expected_values(self) -> None:
        expected = {
            "running": "Running",
            "trail_running": "Running",
            "treadmill_running": "Running",
            "cycling": "Specifics",
            "walking": "Mobility",
            "strength_training": "Gym-Strength",
            "hiit": "Gym-Crossfit",
        }
        assert expected == GARMIN_TYPE_MAPPING

    def test_all_mapping_keys_return_via_function(self) -> None:
        for key, value in GARMIN_TYPE_MAPPING.items():
            assert garmin_type_to_training_type(key) == value


# ---------------------------------------------------------------------------
# extract_sleep_data
# ---------------------------------------------------------------------------


class TestExtractSleepData:
    def test_normal(self) -> None:
        data = {
            "dailySleepDTO": {
                "sleepTimeSeconds": 27000,  # 7.5 hours
                "sleepQualityType": "GOOD",
            }
        }
        hours, quality = extract_sleep_data(data)
        assert hours == 7.5
        assert quality == "GOOD"

    def test_missing_dto(self) -> None:
        hours, quality = extract_sleep_data({})
        assert hours is None
        assert quality is None

    def test_none_input(self) -> None:
        hours, quality = extract_sleep_data(None)
        assert hours is None
        assert quality is None

    def test_zero_seconds(self) -> None:
        data = {
            "dailySleepDTO": {
                "sleepTimeSeconds": 0,
                "sleepQualityType": "POOR",
            }
        }
        hours, quality = extract_sleep_data(data)
        assert hours is None
        assert quality is None

    def test_none_seconds(self) -> None:
        data = {
            "dailySleepDTO": {
                "sleepTimeSeconds": None,
                "sleepQualityType": "POOR",
            }
        }
        hours, quality = extract_sleep_data(data)
        assert hours is None
        assert quality is None

    def test_sleep_scores_fallback(self) -> None:
        """When sleepQualityType is None, fall back to sleepScores."""
        data = {
            "dailySleepDTO": {
                "sleepTimeSeconds": 27000,
                "sleepQualityType": None,
                "sleepScores": {
                    "overall": {
                        "value": 78,
                        "qualifierKey": "GOOD",
                    }
                },
            }
        }
        hours, quality = extract_sleep_data(data)
        assert hours == 7.5
        assert quality == "GOOD"

    def test_sleep_scores_fallback_missing(self) -> None:
        """When both sleepQualityType and sleepScores are absent."""
        data = {
            "dailySleepDTO": {
                "sleepTimeSeconds": 27000,
            }
        }
        hours, quality = extract_sleep_data(data)
        assert hours == 7.5
        assert quality is None


# ---------------------------------------------------------------------------
# extract_steps
# ---------------------------------------------------------------------------


class TestExtractSteps:
    def test_normal(self) -> None:
        data = [{"steps": 5000}, {"steps": 3000}]
        assert extract_steps(data) == 8000

    def test_empty_list(self) -> None:
        assert extract_steps([]) is None

    def test_none_input(self) -> None:
        assert extract_steps(None) is None

    def test_zero_steps(self) -> None:
        data = [{"steps": 0}]
        assert extract_steps(data) == 0


# ---------------------------------------------------------------------------
# extract_resting_hr
# ---------------------------------------------------------------------------


class TestExtractRestingHr:
    def test_normal(self) -> None:
        data = {"restingHeartRate": 55}
        assert extract_resting_hr(data) == 55

    def test_missing_key(self) -> None:
        assert extract_resting_hr({}) is None

    def test_none_input(self) -> None:
        assert extract_resting_hr(None) is None


# ---------------------------------------------------------------------------
# extract_body_battery
# ---------------------------------------------------------------------------


class TestExtractBodyBattery:
    def test_normal(self) -> None:
        data = [{"charged": 60}, {"charged": 80}, {"charged": 45}]
        assert extract_body_battery(data) == 80

    def test_empty_list(self) -> None:
        assert extract_body_battery([]) is None

    def test_none_input(self) -> None:
        assert extract_body_battery(None) is None

    def test_no_charged_keys(self) -> None:
        data = [{"drained": 10}]
        assert extract_body_battery(data) is None


# ---------------------------------------------------------------------------
# build_health_properties
# ---------------------------------------------------------------------------


class TestBuildHealthProperties:
    def test_all_fields(self) -> None:
        props = build_health_properties(
            target_date=date(2026, 2, 7),
            sleep_hours=7.5,
            sleep_quality="GOOD",
            steps=9200,
            resting_hr=55,
            body_battery=80,
        )
        assert props["date_label"] == "Health Log — 2026-02-07"
        assert props["date"] == "2026-02-07"
        assert props["external_id"] == "garmin-health-2026-02-07"
        assert props["sleep_hours"] == 7.5
        assert props["sleep_quality"] == "GOOD"
        assert props["steps"] == 9200
        assert props["resting_hr"] == 55
        assert props["body_battery"] == 80

    def test_some_none(self) -> None:
        props = build_health_properties(
            target_date=date(2026, 2, 7),
            sleep_hours=7.0,
            sleep_quality=None,
            steps=None,
            resting_hr=55,
            body_battery=None,
        )
        assert "sleep_hours" in props
        assert "sleep_quality" not in props
        assert "steps" not in props
        assert "resting_hr" in props
        assert "body_battery" not in props

    def test_external_id_format(self) -> None:
        props = build_health_properties(
            target_date=date(2026, 1, 15),
            sleep_hours=None,
            sleep_quality=None,
            steps=None,
            resting_hr=None,
            body_battery=None,
        )
        ext_id = props["external_id"]
        assert ext_id == "garmin-health-2026-01-15"


def test_garmin_archive_formats(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import base64
    import io
    import tarfile
    from unittest.mock import patch

    from scripts import garmin_sync

    monkeypatch.setenv("GARMIN_EMAIL", "synthetic@example.org")
    monkeypatch.setenv("GARMIN_PASSWORD", "synthetic")
    for idx, prefix in enumerate(("", "./", ".garmin_tokens/", "legacy")):
        folder = tmp_path / str(idx)
        monkeypatch.setattr(garmin_sync, "GARMIN_TOKEN_DIR", str(folder))
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w:gz") as tar:
            names = (
                ("oauth1_token.json", "oauth2_token.json")
                if prefix == "legacy"
                else ("garmin_tokens.json", "unused")
            )
            for name in names:
                info = tarfile.TarInfo(name if prefix == "legacy" else prefix + name)
                info.size = 2
                tar.addfile(info, io.BytesIO(b"{}"))
        monkeypatch.setenv("GARMIN_TOKENS", base64.b64encode(archive.getvalue()).decode())
        with patch.object(garmin_sync, "Garmin") as client:
            client.return_value.login.return_value = (None, None)
            garmin_sync.get_garmin_client()
            if prefix == "legacy":
                client.return_value.login.assert_called_once_with(None)
                continue
            client.return_value.login.assert_called_once_with(str(folder))
        assert sorted(p.name for p in folder.iterdir()) == ["garmin_tokens.json"]
