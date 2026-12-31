# One-time GitHub setup

1. In the GitHub `prod` environment, add `FITNESS_DB_KEY`. Generate a unique
   random value with a password manager or `openssl rand -hex 32`. Save an
   independent copy in your password manager. Losing it prevents recovery.
   Changing only the secret will break decryption of existing snapshots.
2. Keep the existing source secrets. Hevy uses `HEVY_API_KEY`, Garmin uses
   `GARMIN_EMAIL`, `GARMIN_PASSWORD` and `GARMIN_TOKENS`, and Stryd uses
   `STRYD_EMAIL` and `STRYD_PASSWORD`. To refresh Garmin tokens locally,
   run `uv run python -m scripts.refresh_garmin_tokens --upload`. This replaces
   legacy OAuth archives with a native Garmin session. If the archive only
   contains legacy tokens, Actions attempts a fresh sign-in.
3. Ensure Actions can write the `fitness-data` branch and set Pages to
   **GitHub Actions**. Once the workflows are on the default branch, run
   **Actions → Initialize Fitness Database** once, before running any sync.
   It saves the previous 30 complete UTC days of Garmin activities and
   health measurements, Stryd runs and Hevy workouts. If one provider
   fails, the others still run. Fix the issue and rerun initialization
   to fill gaps in the same window. No Notion secrets are used.
4. Enable **Deploy Charts Dashboard**, **Running Sync** and **Hevy Sync**
   if disabled. Check the dashboard after initialization. Trigger a manual
   deployment if it was disabled when initialization finished.
5. The previous database and Zapier integration are independent of this
   tracker. Removing them will not affect future syncs. Any manual history
   there will be lost if the original database is deleted without a backup.

For a local copy of the Actions database, start in a clean checkout without
a local database and run the following. GPG will prompt for the saved key.

```sh
git fetch --depth=1 origin refs/heads/fitness-data
git show FETCH_HEAD:fitness.sqlite3.gpg | gpg --output fitness.sqlite3 --decrypt
uv run python -m scripts.generate_charts_data --dry-run
```
