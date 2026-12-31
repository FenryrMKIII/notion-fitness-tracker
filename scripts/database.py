"""Local SQLite storage shared by the sync commands and static site builder."""

import os
import sqlite3
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

INITIAL_DAYS = 30

Table = Literal["sessions", "health"]


class ConfigurationError(Exception):
    """Missing source credentials."""


SCHEMA = """
CREATE TABLE IF NOT EXISTS tracking (
    id INTEGER PRIMARY KEY CHECK(id=1), first_day TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    external_id TEXT PRIMARY KEY NOT NULL CHECK(length(external_id)>0),
    date TEXT NOT NULL, name TEXT, training_type TEXT, source TEXT,
    duration_min REAL, distance_km REAL, avg_hr REAL, volume_kg REAL,
    exercise_details TEXT, notes TEXT, feeling TEXT, power_w REAL, rss REAL,
    critical_power_w REAL, cadence_spm REAL, stride_length_m REAL,
    ground_contact_ms REAL, vertical_oscillation_cm REAL,
    leg_spring_stiffness REAL, rpe REAL, temperature_c REAL, wind_speed REAL,
    started_at INTEGER, stryd_id TEXT UNIQUE
);
CREATE INDEX IF NOT EXISTS sessions_date ON sessions(date, training_type);
CREATE TABLE IF NOT EXISTS health (
    external_id TEXT PRIMARY KEY NOT NULL CHECK(length(external_id)>0),
    date TEXT NOT NULL, date_label TEXT, sleep_hours REAL, sleep_quality TEXT,
    steps INTEGER, resting_hr INTEGER, body_battery INTEGER,
    status TEXT, conditions TEXT, severity TEXT, notes TEXT
);
CREATE INDEX IF NOT EXISTS health_date ON health(date);
"""


class Database:
    def __init__(self, path: str | None = None, *, readonly: bool = False) -> None:
        path = path or os.environ.get("FITNESS_DB") or "fitness.sqlite3"
        if readonly:
            path = Path(path).resolve().as_uri() + "?mode=ro"
        else:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, uri=readonly, timeout=30)
        self.conn.row_factory = sqlite3.Row
        if not readonly:
            self.conn.executescript(SCHEMA)
            # Anchor once, even if a provider has no records in the initial window.
            with self.conn:
                first = datetime.now(UTC).date() - timedelta(days=INITIAL_DAYS)
                self.conn.execute(
                    "INSERT OR IGNORE INTO tracking VALUES (1, ?)", (first.isoformat(),)
                )

    @property
    def first_day(self) -> date:
        return date.fromisoformat(self.conn.execute("SELECT first_day FROM tracking").fetchone()[0])

    @property
    def initial_end(self) -> date:
        """Exclusive upper bound for the first 30 complete UTC days."""
        return self.first_day + timedelta(days=INITIAL_DAYS)

    def exists(self, external_id: str, table: Table = "sessions") -> bool:
        return (
            self.conn.execute(
                f"SELECT 1 FROM {table} WHERE external_id=?", (external_id,)
            ).fetchone()
            is not None
        )

    def insert(self, row: dict[str, Any], table: Table = "sessions") -> None:
        # Column names come only from the fixed source mappings.
        columns = ", ".join(row)
        params = ", ".join("?" for _ in row)
        with self.conn:
            self.conn.execute(
                f"INSERT INTO {table} ({columns}) VALUES ({params})", tuple(row.values())
            )

    def records(self, table: Table, since: str) -> list[dict[str, Any]]:
        return [
            dict(row)
            for row in self.conn.execute(
                f"SELECT * FROM {table} WHERE date >= ? ORDER BY date, external_id", (since,)
            )
        ]

    def fill_health(self, row: dict[str, Any]) -> None:
        """Retry incomplete days without replacing measurements or manual fields."""
        columns = ", ".join(row)
        params = ", ".join("?" for _ in row)
        updates = ", ".join(f"{key}=coalesce({key}, excluded.{key})" for key in row)
        with self.conn:
            self.conn.execute(
                f"INSERT INTO health ({columns}) VALUES ({params}) "
                f"ON CONFLICT(external_id) DO UPDATE SET {updates}",
                tuple(row.values()),
            )

    def _match(self, source: str, day: str, distance: float, start: int | None) -> str | None:
        """Use time when available, falling back to date and distance for older rows."""
        row = self.conn.execute(
            """SELECT external_id FROM sessions
               WHERE date=? AND training_type='Running' AND source=? AND stryd_id IS NULL
                 AND (? IS NULL OR started_at IS NULL OR abs(started_at - ?) <= 1800)
                 AND (? <= 0 OR distance_km IS NULL
                      OR abs(distance_km - ?) <= 0.15*max(distance_km, ?))
               ORDER BY started_at IS NULL, abs(started_at - ?),
                        distance_km IS NULL, abs(distance_km - ?), external_id LIMIT 1""",
            (day, source, start, start, distance, distance, distance, start, distance),
        ).fetchone()
        return str(row[0]) if row else None

    def add_garmin(self, row: dict[str, Any]) -> None:
        """Attach a late Garmin ID to a standalone Stryd recording if present."""
        match = None
        if row["training_type"] == "Running":
            match = self._match(
                "Stryd", row["date"], row.get("distance_km") or 0, row.get("started_at")
            )
        if not match:
            self.insert(row)
            return
        with self.conn:
            self.conn.execute(
                """UPDATE sessions SET stryd_id=external_id, external_id=?, source='Garmin',
                   avg_hr=coalesce(?, avg_hr), distance_km=coalesce(?, distance_km),
                   duration_min=coalesce(?, duration_min), notes=coalesce(notes, ?)
                   WHERE external_id=?""",
                (
                    row["external_id"],
                    row.get("avg_hr"),
                    row.get("distance_km"),
                    row.get("duration_min"),
                    row.get("notes"),
                    match,
                ),
            )

    def enrich_run(
        self,
        day: str,
        distance_km: float,
        stryd_id: str,
        metrics: dict[str, Any],
        start: int | None = None,
    ) -> bool:
        prior = self.conn.execute(
            "SELECT external_id FROM sessions WHERE stryd_id=?", (stryd_id,)
        ).fetchone()
        match = prior[0] if prior else self._match("Garmin", day, distance_km, start)
        if not match:
            return False
        fields = {"stryd_id": stryd_id, **metrics}
        assignments = ", ".join(f"{key}=coalesce({key}, ?)" for key in fields)
        with self.conn:
            self.conn.execute(
                f"UPDATE sessions SET {assignments} WHERE external_id=?",
                (*fields.values(), match),
            )
        return True
