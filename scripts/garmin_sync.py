#!/usr/bin/env python3
"""Sync activities, sleep, and steps from Garmin Connect to SQLite."""

import argparse
import base64
import io
import logging
import os
import tarfile
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from garminconnect import Garmin  # type: ignore[import-untyped]

from scripts.database import ConfigurationError, Database

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Activity-type mapping
# ---------------------------------------------------------------------------

GARMIN_TYPE_MAPPING: dict[str, str] = {
    "running": "Running",
    "trail_running": "Running",
    "treadmill_running": "Running",
    "cycling": "Specifics",
    "walking": "Mobility",
    "strength_training": "Gym-Strength",
    "hiit": "Gym-Crossfit",
}


def garmin_type_to_training_type(activity_type: str) -> str:
    """Map Garmin activity types to Training Session types."""
    return GARMIN_TYPE_MAPPING.get(activity_type.lower(), "Specifics")


# ---------------------------------------------------------------------------
# Garmin client
# ---------------------------------------------------------------------------


GARMIN_TOKEN_DIR = os.environ.get("GARMIN_TOKEN_DIR", ".garmin_tokens")


def get_garmin_client() -> Garmin:
    """Authenticate with Garmin Connect using cached tokens or email/password.

    Garmin aggressively rate-limits SSO logins from cloud IPs (GitHub Actions).
    Token caching lets us skip SSO entirely on subsequent runs — garth
    auto-refreshes the access token using the stored OAuth1 token (~1 year
    lifetime).
    """
    email = os.environ.get("GARMIN_EMAIL")
    password = os.environ.get("GARMIN_PASSWORD")
    if not email or not password:
        raise ConfigurationError(
            "GARMIN_EMAIL and GARMIN_PASSWORD environment variables must be set"
        )

    token_dir = Path(GARMIN_TOKEN_DIR)
    client = Garmin(email, password)

    # CI receives a base64-encoded archive from refresh_garmin_tokens.py.
    # Only materialize the two OAuth files. Never publish them to the Actions cache.
    if encoded := os.environ.pop("GARMIN_TOKENS", None):
        token_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tarfile.open(fileobj=io.BytesIO(base64.b64decode(encoded)), mode="r:gz") as archive:
            for name in ("oauth1_token.json", "oauth2_token.json"):
                # Older tar -C DIR . archives prefix filenames with ./.
                matches = [m for m in archive if m.isfile() and Path(m.name).name == name]
                if len(matches) != 1:
                    raise ConfigurationError(f"Expected one {name} in the Garmin archive")
                stream = archive.extractfile(matches[0])
                if stream is None:
                    raise ConfigurationError("Missing Garmin token file")
                (token_dir / name).write_bytes(stream.read())

    # Try resuming from cached tokens first
    if token_dir.is_dir():
        try:
            client.login(str(token_dir))
            # Re-save tokens so refreshed access tokens are persisted
            client.garth.dump(str(token_dir))
            logger.info("Resumed Garmin session from cached tokens")
            return client
        except Exception as exc:
            logger.warning(
                "Cached tokens invalid, falling back to login: %s",
                type(exc).__name__,
            )

    # Fresh login — will fail on cloud IPs if rate-limited
    client.login()
    token_dir.mkdir(parents=True, exist_ok=True)
    client.garth.dump(str(token_dir))
    logger.info("Garmin login succeeded, tokens cached to %s", token_dir)
    return client


# ---------------------------------------------------------------------------
# Sync helpers
# ---------------------------------------------------------------------------


def sync_activities(
    client: Garmin,
    db: Database,
    target_date: date,
) -> int:
    """Sync Garmin activities for a given date."""
    activities: list[dict[str, Any]] = client.get_activities_by_date(
        target_date.isoformat(), target_date.isoformat()
    )

    synced = 0
    for activity in activities:
        activity_id = str(activity.get("activityId", ""))
        external_id = f"garmin-{activity_id}"

        if db.exists(external_id):
            continue

        duration_min = round(activity.get("duration", 0) / 60)
        distance_km = round(activity.get("distance", 0) / 1000, 2)
        avg_hr = activity.get("averageHR")
        activity_type: str = activity.get("activityType", {}).get("typeKey", "other")

        properties = {
            "external_id": external_id,
            "name": activity.get("activityName", "Garmin Activity"),
            "date": target_date.isoformat(),
            "source": "Garmin",
            "training_type": garmin_type_to_training_type(activity_type),
            "duration_min": duration_min,
            "distance_km": distance_km if distance_km > 0 else None,
            "avg_hr": int(avg_hr) if avg_hr else None,
        }

        notes_parts: list[str] = []
        calories = activity.get("calories")
        if calories:
            notes_parts.append(f"Calories: {calories}")
        max_hr = activity.get("maxHR")
        if max_hr:
            notes_parts.append(f"Max HR: {max_hr}")
        if notes_parts:
            properties["notes"] = " | ".join(notes_parts)

        if start := activity.get("startTimeGMT"):
            properties["started_at"] = int(
                datetime.fromisoformat(start).replace(tzinfo=UTC).timestamp()
            )
        db.add_garmin(properties)
        synced += 1

    return synced


# ---------------------------------------------------------------------------
# Health data extraction (pure functions)
# ---------------------------------------------------------------------------


def extract_sleep_data(
    sleep_data: dict[str, Any] | None,
) -> tuple[float | None, str | None]:
    """Extract sleep hours and quality from Garmin sleep data.

    Returns (hours, quality) where quality is one of EXCELLENT/GOOD/FAIR/POOR.
    """
    if not sleep_data or not sleep_data.get("dailySleepDTO"):
        return None, None
    dto = sleep_data["dailySleepDTO"]
    sleep_seconds = dto.get("sleepTimeSeconds") or 0
    if sleep_seconds == 0:
        return None, None
    hours = round(sleep_seconds / 3600, 1)
    # Try legacy field first, then modern sleepScores
    quality = dto.get("sleepQualityType")
    if quality is None:
        sleep_scores = dto.get("sleepScores")
        if sleep_scores and isinstance(sleep_scores, dict):
            overall = sleep_scores.get("overall")
            if overall and isinstance(overall, dict):
                quality = overall.get("qualifierKey")
    return hours, quality


def extract_steps(steps_data: list[dict[str, Any]] | None) -> int | None:
    """Extract total steps from Garmin steps data."""
    if not steps_data:
        return None
    values = [int(entry["steps"]) for entry in steps_data if entry.get("steps") is not None]
    return sum(values) if values else None


def extract_resting_hr(rhr_data: dict[str, Any] | None) -> int | None:
    """Extract resting heart rate from Garmin RHR data."""
    if not rhr_data:
        return None
    rhr = rhr_data.get("restingHeartRate")
    if rhr is None:
        return None
    return int(rhr)


def extract_body_battery(
    battery_data: list[dict[str, Any]] | None,
) -> int | None:
    """Extract max body battery from Garmin body battery data."""
    if not battery_data:
        return None
    charged = [
        entry.get("charged", 0) for entry in battery_data if entry.get("charged") is not None
    ]
    return max(charged) if charged else None


# ---------------------------------------------------------------------------
# Health properties builder
# ---------------------------------------------------------------------------


def build_health_properties(
    target_date: date,
    sleep_hours: float | None,
    sleep_quality: str | None,
    steps: int | None,
    resting_hr: int | None,
    body_battery: int | None,
) -> dict[str, Any]:
    row = {
        "external_id": f"garmin-health-{target_date}",
        "date": target_date.isoformat(),
        "date_label": f"Health Log — {target_date}",
        "sleep_hours": sleep_hours,
        "sleep_quality": sleep_quality,
        "steps": steps,
        "resting_hr": resting_hr,
        "body_battery": body_battery,
    }
    return {key: value for key, value in row.items() if value is not None}


def sync_sleep_and_steps(client: Garmin, db: Database, target_date: date) -> None:
    """Fetch health data from Garmin and create a Health Status Log entry."""
    # Fetch each endpoint independently
    sleep_data: dict[str, Any] | None = None
    try:
        sleep_data = client.get_sleep_data(target_date.isoformat())
    except Exception as exc:
        logger.warning("Could not fetch sleep data: %s", type(exc).__name__)

    steps_data: list[dict[str, Any]] | None = None
    try:
        steps_data = client.get_steps_data(target_date.isoformat())
    except Exception as exc:
        logger.warning("Could not fetch steps data: %s", type(exc).__name__)

    rhr_data: dict[str, Any] | None = None
    try:
        rhr_data = client.get_heart_rates(target_date.isoformat())
    except Exception as exc:
        logger.warning("Could not fetch resting HR data: %s", type(exc).__name__)

    battery_data: list[dict[str, Any]] | None = None
    try:
        battery_data = client.get_body_battery(target_date.isoformat())
    except Exception as exc:
        logger.warning("Could not fetch body battery data: %s", type(exc).__name__)

    # Extract values
    sleep_hours, sleep_quality = extract_sleep_data(sleep_data)
    steps = extract_steps(steps_data)
    resting_hr = extract_resting_hr(rhr_data)
    body_battery = extract_body_battery(battery_data)

    properties = build_health_properties(
        target_date, sleep_hours, sleep_quality, steps, resting_hr, body_battery
    )
    if any(v is not None for v in (sleep_hours, sleep_quality, steps, resting_hr, body_battery)):
        db.fill_health(properties)
    else:
        logger.warning("No Garmin health measurements for %s", target_date)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync Garmin data to SQLite")
    parser.add_argument(
        "--date",
        type=date.fromisoformat,
        help="Date to sync (YYYY-MM-DD). Defaults to yesterday.",
    )
    parser.add_argument(
        "--days",
        type=int,
        help="Number of days to sync (counting back from --date or yesterday).",
    )
    parser.add_argument("--verbose", "-v", action="store_true")
    parser.add_argument("--initial", action="store_true", help="Sync the first 30 complete days")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )

    load_dotenv()

    try:
        db = Database()
        client = get_garmin_client()
    except ConfigurationError as exc:
        logger.error("%s", exc)
        raise SystemExit(1) from None
    except Exception as exc:
        logger.error("Garmin setup failed (%s). Check credentials and tokens.", type(exc).__name__)
        raise SystemExit(1) from None

    if args.initial:
        start_date = db.first_day
        end_date = db.initial_end - timedelta(days=1)
    else:
        end_date = args.date or datetime.now(UTC).date() - timedelta(days=1)
        start_date = max(db.first_day, end_date - timedelta(days=(args.days or 1) - 1))
    if start_date > end_date:
        parser.error("Requested range ends before tracking starts or has invalid length")
    num_days = (end_date - start_date).days + 1

    logger.info("Syncing Garmin data from %s to %s (%d days)", start_date, end_date, num_days)

    total_synced = 0
    failed_days: list[date] = []
    current = start_date
    while current <= end_date:
        logger.info("--- %s ---", current)
        try:
            synced = sync_activities(client, db, current)
            sync_sleep_and_steps(client, db, current)
            total_synced += synced
        except Exception as exc:
            logger.error("Failed to sync %s: %s", current, type(exc).__name__)
            failed_days.append(current)
        current += timedelta(days=1)

    logger.info("Done: %d activities synced across %d days", total_synced, num_days)
    if failed_days:
        logger.warning("Failed days: %s", ", ".join(d.isoformat() for d in failed_days))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
