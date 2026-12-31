# One-time GitHub setup

1. In the GitHub `prod` environment, add `FITNESS_DB_KEY`. Generate a unique
   random value with a password manager or `openssl rand -hex 32`. Save an
   independent copy in your password manager. Losing it prevents recovery.
   Changing only the secret will break decryption of existing snapshots.
2. Keep the existing source secrets. Hevy uses `HEVY_API_KEY`, Garmin uses
   `GARMIN_EMAIL`, `GARMIN_PASSWORD` and `GARMIN_TOKENS`, and Stryd uses
   `STRYD_EMAIL` and `STRYD_PASSWORD`. To refresh Garmin tokens locally,
   run `uv run python -m scripts.refresh_garmin_tokens --upload`.
3. Ensure Actions can write the `fitness-data` branch and set Pages to
   **GitHub Actions**. Once the workflows are on the default branch, run
   **Actions → Initialize Fitness Database** once, before running any sync.
   Leave **Import existing Notion history** enabled to copy both databases
   using the existing `NOTION_API_KEY`, `NOTION_TRAINING_DB_ID` and
   `NOTION_HEALTH_DB_ID` secrets. Disable it for a fresh empty database.
   Initialization cannot overwrite an existing data branch.
4. Check imported counts and skipped IDs in the logs. The import uses
   each page's external ID, falling back to the page ID for manual entries.
   Duplicate IDs keep the first record. Undated entries stop the import.
   Weekly metrics are recalculated. Page bodies and custom columns are excluded.
5. Run **Running Sync** and **Hevy Sync**. Check **Deploy Charts Dashboard**
   and verify the charts before retiring the three legacy secrets or disabling
   the old Zapier connection. Keep the original data until verified.

For a local import, put the three temporary Notion settings in `.env`, run
`uv run python -m scripts.import_notion` and remove them after validation.
For a local copy of the Actions database, start in a clean checkout without
a local database and run the following. GPG will prompt for the saved key.

```sh
git fetch --depth=1 origin refs/heads/fitness-data
git show FETCH_HEAD:fitness.sqlite3.gpg | gpg --output fitness.sqlite3 --decrypt
uv run python -m scripts.generate_charts_data --dry-run
```
