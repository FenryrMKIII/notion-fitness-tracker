# Fitness tracker

Garmin, Hevy and Stryd sync to SQLite. Python reads the database and generates
`site/data.json` for the Chart.js dashboard on GitHub Pages. The browser only
needs static files. No database server or Notion account is required.

## First sync

Follow the [one-time setup checklist](remaining.md). Initialization fetches
the previous 30 complete UTC days from Garmin, Stryd and Hevy. The first
day is saved in SQLite. Retrying initialization uses the same dates.
Later syncs keep accumulated records and cannot fetch earlier history into
the database. Manual entries and Zapier data from Notion are excluded.

## Local use

Install Python 3.11+ and uv. Run these commands from the repository root.
Set the credentials in `.env` for the sources you want to run.

```sh
uv sync --frozen
cp .env.example .env  # only for a new installation
uv run python -m scripts.garmin_sync --initial
uv run python -m scripts.stryd_sync --initial
uv run python -m scripts.hevy_sync --initial
uv run python -m scripts.generate_charts_data
uv run python -m http.server 8000 --directory site
```

Open [the local dashboard](http://localhost:8000). Use `--dry-run` with
the generator to check counts without writing JSON. The default database is
`fitness.sqlite3`. Set `FITNESS_DB` to choose another local path outside
`site/`. Keep a private backup. Local edits stay local.

## Storage and sync

- `scripts/database.py` defines the sessions and health tables. Each table
  uses external IDs to prevent duplicate imports. Manual records need a
  unique ID and an ISO date. Missing measurements are stored as SQL NULL.
- Garmin defaults to yesterday. Use `--date YYYY-MM-DD --days N` to backfill.
  Health retries fill missing fields while retaining manual values.
- Stryd defaults to the last week. It matches Garmin
  runs by date, start time within 30 minutes and distance within 15% when
  available. Older entries without timestamps rely on date and distance.
  Stryd-only runs can receive a Garmin ID later. RPE and feeling are independent.
- Hevy stores gym volume and exercise details. By default it pages through
  the past week. Use `--since YYYY-MM-DD` with Hevy or Stryd to retry
  a longer period within the tracking window.
- The chart export covers the current and previous calendar years. SQLite
  retains older records. The dashboard includes an activity calendar,
  training load, running form, strength and recovery charts.

## GitHub Actions

Running Sync runs Garmin then Stryd daily at 07:00 UTC. Hevy Sync runs every
six hours. Source workflows also accept manual runs. All writers share a
concurrency group. Each restores the encrypted database from the dedicated
`fitness-data` branch, validates it and saves changed data using a fast-forward
push. A failed source can leave partial progress saved. Rerun failed dates.
A failed restore stops the job before sync or publication.

Deploy Charts Dashboard runs after successful syncs, Mondays at 08:30 UTC
and on demand. It reads a fresh snapshot and uploads only `site/`.
**The chart JSON is public**, including session names, dates, health metrics
and weekly summaries. Notes, exercise details, IDs and the database are
excluded. Encrypted snapshots remain in public Git history.

## Development

```sh
uv run pytest
uv run ruff check scripts tests
uv run mypy scripts
```
