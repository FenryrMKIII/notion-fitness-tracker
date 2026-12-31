"""Optional one-time read-only import of historical data."""

import json
import logging
import os
import time
from datetime import date
from typing import Any

import requests
from dotenv import load_dotenv
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from scripts.database import ConfigurationError, Database, Table

NOTION_API_URL = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"

logger = logging.getLogger(__name__)


def _build_session() -> requests.Session:
    """Create a requests.Session with retry/backoff for Notion API calls."""
    session = requests.Session()
    retry_strategy = Retry(
        total=3,
        backoff_factor=1,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["POST"],
    )
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


class NotionClient:
    """Thin wrapper around the Notion REST API with rate-limit throttling."""

    def __init__(self) -> None:
        self.session = _build_session()
        self._headers = self.get_headers()
        self._db_id = self.get_db_id()

    # ------------------------------------------------------------------
    # Configuration helpers
    # ------------------------------------------------------------------

    @staticmethod
    def get_headers() -> dict[str, str]:
        """Return Notion API headers.  Raises ConfigurationError if the key is missing."""
        api_key = os.environ.get("NOTION_API_KEY")
        if not api_key:
            raise ConfigurationError("NOTION_API_KEY environment variable is not set")
        return {
            "Authorization": f"Bearer {api_key}",
            "Notion-Version": NOTION_VERSION,
            "Content-Type": "application/json",
        }

    @staticmethod
    def get_db_id() -> str:
        """Return the Notion Training DB ID.  Raises ConfigurationError if missing."""
        db_id = os.environ.get("NOTION_TRAINING_DB_ID")
        if not db_id:
            raise ConfigurationError("NOTION_TRAINING_DB_ID environment variable is not set")
        return db_id

    # ------------------------------------------------------------------
    # API helpers
    # ------------------------------------------------------------------

    def _rate_limit(self) -> None:
        """Sleep briefly to stay within the Notion 3-req/s rate limit."""
        time.sleep(0.35)

    def query_database(
        self,
        db_id: str,
        filter_obj: dict[str, Any] | None = None,
        sorts: list[dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:
        """Query a Notion database with optional filter/sorts. Handles pagination."""
        results: list[dict[str, Any]] = []
        payload: dict[str, Any] = {}
        if filter_obj:
            payload["filter"] = filter_obj
        if sorts:
            payload["sorts"] = sorts

        has_more = True
        while has_more:
            self._rate_limit()
            resp = self.session.post(
                f"{NOTION_API_URL}/databases/{db_id}/query",
                headers=self._headers,
                json=payload,
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
            results.extend(data["results"])
            has_more = data.get("has_more", False)
            if has_more:
                payload["start_cursor"] = data["next_cursor"]
        return results


def _get_text(prop: dict[str, Any]) -> str:
    """Extract plain text from a rich_text or title property."""
    for key in ("title", "rich_text"):
        items = prop.get(key, [])
        if items:
            return "".join(item.get("plain_text", "") for item in items)
    return ""


def _get_number(prop: dict[str, Any]) -> float | None:
    """Extract number value from a number property."""
    val = prop.get("number")
    if val is not None:
        return float(val)
    return None


def _get_date(prop: dict[str, Any]) -> str | None:
    """Extract date string from a date property."""
    date_obj = prop.get("date")
    if date_obj and date_obj.get("start"):
        return str(date_obj["start"])
    return None


def _get_select(prop: dict[str, Any]) -> str | None:
    """Extract select name from a select property."""
    select_obj = prop.get("select")
    if select_obj:
        return str(select_obj.get("name", ""))
    return None


def extract_training_props(page: dict[str, Any]) -> dict[str, Any]:
    """Flatten a Training Sessions page into a simple dict."""
    props = page.get("properties", {})
    return {
        "name": _get_text(props.get("Name", {})),
        "date": _get_date(props.get("Date", {})),
        "training_type": _get_select(props.get("Training Type", {})),
        "duration_min": _get_number(props.get("Duration (min)", {})),
        "distance_km": _get_number(props.get("Distance (km)", {})),
        "volume_kg": _get_number(props.get("Volume (kg)", {})),
        "feeling": _get_select(props.get("Feeling", {})),
        "avg_hr": _get_number(props.get("Avg Heart Rate", {})),
        "power_w": _get_number(props.get("Power (W)", {})),
        "rss": _get_number(props.get("RSS", {})),
        "critical_power_w": _get_number(props.get("Critical Power (W)", {})),
        "cadence_spm": _get_number(props.get("Cadence (spm)", {})),
        "stride_length_m": _get_number(props.get("Stride Length (m)", {})),
        "ground_contact_ms": _get_number(props.get("Ground Contact (ms)", {})),
        "vertical_oscillation_cm": _get_number(props.get("Vertical Oscillation (cm)", {})),
        "leg_spring_stiffness": _get_number(props.get("Leg Spring Stiffness", {})),
        "rpe": _get_number(props.get("RPE", {})),
        "temperature_c": _get_number(props.get("Temperature (C)", {})),
        "wind_speed": _get_number(props.get("Wind Speed", {})),
        "source": _get_select(props.get("Source", {})),
    }


def extract_health_props(page: dict[str, Any]) -> dict[str, Any]:
    """Flatten a Health Status Log page into a simple dict."""
    props = page.get("properties", {})
    return {
        "date": _get_date(props.get("Date", {})),
        "sleep_hours": _get_number(props.get("Sleep Duration (h)", {})),
        "sleep_quality": _get_select(props.get("Sleep Quality", {})),
        "resting_hr": _get_number(props.get("Resting HR", {})),
        "steps": _get_number(props.get("Steps", {})),
        "body_battery": _get_number(props.get("Body Battery", {})),
        "status": _get_select(props.get("Status", {})),
    }


def import_pages(db: Database, table: Table, pages: list[dict[str, Any]]) -> int:
    """Use a stable page ID for manual entries without an external ID."""
    inserted = 0
    for page in pages:
        props = page["properties"]
        external_id = _get_text(props.get("External ID", {})) or f"manual-{page['id']}"
        if db.exists(external_id, table):
            continue
        if table == "sessions":
            row = extract_training_props(page)
            row["exercise_details"] = _get_text(props.get("Exercise Details", {}))
        else:
            row = extract_health_props(page)
            row["date_label"] = _get_text(props.get("Date Label", {}))
            row["severity"] = _get_select(props.get("Severity", {}))
            row["conditions"] = json.dumps(
                [item["name"] for item in props.get("Condition", {}).get("multi_select", [])]
            )
        row["notes"] = _get_text(props.get("Notes", {}))
        row["external_id"] = external_id
        if not row["date"]:
            raise ValueError(f"Missing date on {table} page {page['id']}")
        row["date"] = date.fromisoformat(row["date"][:10]).isoformat()
        db.insert(row, table)
        inserted += 1
    return inserted


def main() -> None:
    load_dotenv()
    client = NotionClient()
    db = Database()
    sources: dict[Table, str] = {
        "sessions": client.get_db_id(),
        "health": os.environ["NOTION_HEALTH_DB_ID"],
    }
    for table, source in sources.items():
        pages = client.query_database(source)
        count = import_pages(db, table, pages)
        print(
            f"{table}: imported {count} of {len(pages)}, skipped {len(pages) - count} existing IDs"
        )
    db.conn.close()


if __name__ == "__main__":
    main()
