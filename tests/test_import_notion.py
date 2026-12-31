from typing import Any

from scripts.import_notion import extract_health_props, extract_training_props


class TestExtractTrainingProps:
    def test_full_page(self) -> None:
        page: dict[str, Any] = {
            "properties": {
                "Name": {"title": [{"plain_text": "Morning Run"}]},
                "Date": {"date": {"start": "2026-02-03"}},
                "Training Type": {"select": {"name": "Running"}},
                "Duration (min)": {"number": 45},
                "Distance (km)": {"number": 8.5},
                "Volume (kg)": {"number": 0},
                "Feeling": {"select": {"name": "Good"}},
            }
        }
        props = extract_training_props(page)
        assert props["name"] == "Morning Run"
        assert props["date"] == "2026-02-03"
        assert props["training_type"] == "Running"
        assert props["duration_min"] == 45.0
        assert props["distance_km"] == 8.5
        assert props["feeling"] == "Good"

    def test_empty_page(self) -> None:
        page: dict[str, Any] = {"properties": {}}
        props = extract_training_props(page)
        assert props["name"] == ""
        assert props["date"] is None
        assert props["training_type"] is None

    def test_missing_properties_key(self) -> None:
        props = extract_training_props({})
        assert props["name"] == ""

    def test_extended_running_properties(self) -> None:
        page: dict[str, Any] = {
            "properties": {
                "Name": {"title": [{"plain_text": "Tempo Run"}]},
                "Date": {"date": {"start": "2026-02-03"}},
                "Training Type": {"select": {"name": "Running"}},
                "Duration (min)": {"number": 50},
                "Distance (km)": {"number": 10.0},
                "Volume (kg)": {"number": None},
                "Feeling": {"select": {"name": "Good"}},
                "Power (W)": {"number": 250},
                "RSS": {"number": 85.5},
                "Critical Power (W)": {"number": 240},
                "Cadence (spm)": {"number": 178},
                "Stride Length (m)": {"number": 1.15},
                "Ground Contact (ms)": {"number": 215},
                "Vertical Oscillation (cm)": {"number": 7.2},
                "Leg Spring Stiffness": {"number": 10.5},
                "RPE": {"number": 6},
                "Temperature (C)": {"number": 12},
                "Wind Speed": {"number": 15},
                "Source": {"select": {"name": "Garmin"}},
                "Avg Heart Rate": {"number": 155},
            }
        }
        props = extract_training_props(page)
        assert props["power_w"] == 250.0
        assert props["rss"] == 85.5
        assert props["critical_power_w"] == 240.0
        assert props["cadence_spm"] == 178.0
        assert props["stride_length_m"] == 1.15
        assert props["ground_contact_ms"] == 215.0
        assert props["vertical_oscillation_cm"] == 7.2
        assert props["leg_spring_stiffness"] == 10.5
        assert props["rpe"] == 6.0
        assert props["temperature_c"] == 12.0
        assert props["wind_speed"] == 15.0
        assert props["source"] == "Garmin"
        assert props["avg_hr"] == 155.0

    def test_extended_properties_default_none(self) -> None:
        page: dict[str, Any] = {"properties": {}}
        props = extract_training_props(page)
        assert props["power_w"] is None
        assert props["rss"] is None
        assert props["rpe"] is None
        assert props["source"] is None
        assert props["avg_hr"] is None

    def test_partial_running_properties(self) -> None:
        """Some running properties present, others missing."""
        page: dict[str, Any] = {
            "properties": {
                "Name": {"title": [{"plain_text": "Easy Run"}]},
                "Power (W)": {"number": 200},
                "RPE": {"number": None},
            }
        }
        props = extract_training_props(page)
        assert props["power_w"] == 200.0
        assert props["rpe"] is None

    def test_source_property_extraction(self) -> None:
        page: dict[str, Any] = {
            "properties": {
                "Name": {"title": [{"plain_text": "Run"}]},
                "Source": {"select": {"name": "Stryd"}},
            }
        }
        props = extract_training_props(page)
        assert props["source"] == "Stryd"

    def test_avg_hr_extraction(self) -> None:
        page: dict[str, Any] = {
            "properties": {
                "Name": {"title": [{"plain_text": "Run"}]},
                "Avg Heart Rate": {"number": 162},
            }
        }
        props = extract_training_props(page)
        assert props["avg_hr"] == 162.0


# ---------------------------------------------------------------------------
# extract_health_props
# ---------------------------------------------------------------------------


class TestExtractHealthProps:
    def test_full_page(self) -> None:
        page: dict[str, Any] = {
            "properties": {
                "Date": {"date": {"start": "2026-02-03"}},
                "Sleep Duration (h)": {"number": 7.5},
                "Sleep Quality": {"select": {"name": "GOOD"}},
                "Resting HR": {"number": 55},
                "Steps": {"number": 9200},
                "Body Battery": {"number": 70},
                "Status": {"select": {"name": "Normal"}},
            }
        }
        props = extract_health_props(page)
        assert props["date"] == "2026-02-03"
        assert props["sleep_hours"] == 7.5
        assert props["sleep_quality"] == "GOOD"
        assert props["resting_hr"] == 55.0
        assert props["status"] == "Normal"

    def test_empty_page(self) -> None:
        page: dict[str, Any] = {"properties": {}}
        props = extract_health_props(page)
        assert props["sleep_hours"] is None
        assert props["sleep_quality"] is None
        assert props["status"] is None
