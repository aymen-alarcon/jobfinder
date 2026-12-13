# JobFinder AI — expanded local release

FastAPI, PostgreSQL, React/Vite, Apache Airflow LocalExecutor, Remotive and Arbeitnow public API adapters, optional OpenAI, Telegram and SMTP. Intended for a private single-user installation. This is an expanded implementation, not a certified production release.

## Start on Windows 11 / Docker Desktop

1. Extract the ZIP. Open PowerShell inside the folder containing `compose.yaml`.
2. Start Docker Desktop in Linux-container mode; run `docker info` to verify connectivity.
3. Run `Copy-Item .env.example .env`. Open `.env` in a text editor. Replace POSTGRES_PASSWORD and APP_TOKEN with strong unique URL-safe random values. Replace AIRFLOW_ADMIN_PASSWORD too. Compose builds the database URL from these settings. Do not share the .env file. No API keys are necessary for rules-based collection.
4. Run:

```powershell
docker compose up --build -d
docker compose ps
curl.exe http://localhost:8000/api/health
```

5. Visit http://localhost:3000 and enter the APP_TOKEN. Click Run collection. Actual source results depend on network and API availability. API documentation: http://localhost:8000/docs. For protected endpoints, supply the Authorization header `Bearer YOUR_TOKEN`.
6. Stop with `docker compose down`. This preserves data. Never use `down -v` unless you intend to erase stored data.

## Enable daily automation

```powershell
docker compose --profile airflow up --build -d
docker compose --profile airflow ps
```

Airflow 2.10.5 is pinned for compatibility with the included DAG, not claimed to be the latest or a currently supported production version. Open http://localhost:8080 and log in as admin with AIRFLOW_ADMIN_PASSWORD. Trigger `jobfinder_daily` manually to verify. The DAG runs at 08:00 Africa/Casablanca each day, no historical catchup. Your computer and Docker must be running. The 8 GB PC may struggle with all services; start without Airflow first. The DAG calls the private collection API. The application uses one API process and a process-local collection lock. Do not scale it horizontally without a distributed lock. Airflow metadata is in a separate database on the same PostgreSQL server. Existing volumes may need manual creation of the airflow database (`docker compose exec db createdb -U jobfinder airflow`).

## Optional AI and digests

Set OPENAI_API_KEY and OPENAI_MODEL to a model available in your account that supports JSON mode. AI_MAX_CALLS_PER_RUN defaults to 5 and is capped at 50; this is a per-run call cap, not a monetary or daily cap. Only changed/new records encountered within the first N records are eligible for AI; otherwise rules apply. Results are cached by content fingerprint; changing the model does not automatically invalidate the cache. Listing content is sent to OpenAI when enabled. Invalid responses fall back to rules. No model is downloaded locally.

For Telegram, supply TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID for your own chat. For email, supply SMTP_HOST, SMTP_PORT, SMTP_FROM, DIGEST_TO and SMTP_USER/SMTP_PASSWORD if authentication is required. SMTP uses STARTTLS. Restart containers after changing configuration (`docker compose --profile airflow up -d`). Digests send during collection, up to five unseen matching jobs per channel from the last seven days. Preferences control keyword, remote-only and minimum-score filtering for digests. Pending/uncertain delivery records prevent automatic duplicate sends; review `/api/notifications` before manually retrying. No notification is sent without configured credentials. Telegram text is capped at 4000 characters.

## Tests and troubleshooting

```powershell
docker compose exec api python -m pytest -q
# If tests are not copied into the image, run locally instead:
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m pytest -q
```

Five tests passed in the authoring environment: normalization/classification/scoring, authentication, CRUD and deduplication, partial source failure and notification idempotency. API tests use SQLite and mock external calls. Docker, PostgreSQL, frontend build, Airflow execution and real external services were not executed here. Before using live credentials, verify each manually. Check errors with `docker compose logs --tail=100 api web` and `docker compose --profile airflow logs --tail=100 scheduler airflow`. If ports conflict, change the host-side port in compose.yaml.

## Backup and restore

From the project folder: `docker compose exec db pg_dump -U jobfinder -d jobfinder -Fc -f /tmp/jobfinder.dump` then `docker compose cp db:/tmp/jobfinder.dump ./jobfinder.dump`. To restore to a fresh empty database, copy the file back and use `pg_restore -U jobfinder -d jobfinder --clean --if-exists /tmp/jobfinder.dump` inside the db container. Restore is destructive to existing tables; test on a disposable separate database first. Adjust database/user names if customized. Protect backup files.

## Remaining production gates

- Live source terms, API availability, full-stack Docker integration and load tests must be verified. LinkedIn/Indeed are not integrated; no restricted scraping. Current adapters fetch a limited first page. Cross-source deduplication is URL-based only.
- Single-user bearer token; no JWT, multi-user RBAC, TLS termination, distributed job queue or public deployment hardening. All published ports bind to loopback. Do not expose publicly. Airflow version must be reviewed for security support before production.
- Database tables are created on startup; versioned migrations and automated restore tests remain pending. Tailwind is not included; dashboard uses CSS. Advanced eligibility extraction, per-source provenance for duplicates, language/experience UI filtering, monitoring and full daily cost budgets remain pending. No Vast.ai benchmark performed.
- Manual collection invokes the backend directly instead of triggering Airflow; long requests can time out. AI and delivery are synchronous within the collection. No guarantee of bug-free operation.
