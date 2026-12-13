# Morocco-first discovery update

Apply to your existing JobFinderAI_Production folder, not a new Compose project. Stop any active collection first. Back up your source and database. Extract the update archive and copy its backend/app, backend/tests and frontend/src files over the matching files in the existing folder. Keep your existing .env, compose.yaml (including the database URL fixes), volumes and DAG files. No database schema changes are needed.

Optional but essential for substantial local coverage: obtain an authorized Morocco-market Jooble REST API key at https://ma.jooble.org/api/about and add `JOOBLE_API_KEY=...` to your existing .env. Without it the two existing feeds remain active, but local coverage is likely sparse. Never share credentials.

Run from your existing PowerShell project directory:

```powershell
docker compose --profile airflow up -d --build api web
docker compose --profile airflow ps -a
```

Open http://localhost:3000, sign in, open Preferences. Save comma-separated keywords (up to 30 phrases, 1000 characters), uncheck remote-only for Moroccan on-site/hybrid listings, then click Run collection. The next scheduled DAG also reads the saved settings. Morocco locations rank first; broad international remote locations rank second, but eligibility is not verified. Existing listings and bookmarks are preserved. The Current preferences toggle filters the discovery list; turn off to see historical records. Minimum score affects the preferred view and notifications, not ingestion. Jooble uses one search request per phrase (first page); Remotive and Arbeitnow retrieve feeds and match locally. Other categories may now match and notify. Existing notification history prevents repeat deliveries. No LinkedIn/Indeed scraping.

Tests: seven backend tests passed using SQLite and mocked collectors; Docker build, live Jooble credentials and actual delivery not tested. Geography is heuristic, remote detection for Jooble is conservative, and source coverage is incomplete. The preferred view currently filters in memory, suitable for a small personal database, not large scale. No guarantee of zero bugs. Keep the daily scheduler and Docker running for automation.
