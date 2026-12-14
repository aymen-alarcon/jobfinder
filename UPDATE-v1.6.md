# JobFinder AI v1.6 — Applied / Sent

Requires v1.5.1. Extract into the existing project root and replace the listed files. No .env, compose, CV files or database schema changes are needed.

```powershell
docker compose --profile airflow up -d --build --force-recreate api web
```

Refresh the browser (Ctrl+F5). Existing sent/manual_sent records appear immediately in Applied / Sent. Discover and Saved lists filter out these records before pagination, and notifications exclude them. Uncertain/sending attempts remain available for review; do not resend them without verification.

- Applied / Sent lists all confirmed applications newest application time first, independently of current preference keywords. Search and category filters remain available.
- Easy Apply moves a job out of discovery once SMTP acceptance is recorded, regardless of whether Sheets synchronization succeeds.
- Mark as applied on an existing job records only after confirmation, without sending mail. Clear the suggested recipient if you applied through a portal and have no recruiter address.
- Add application in Applied / Sent records an external job. Enter company, title and original HTTP(S) job URL (required to deduplicate); optional recruiter email, location, original posting date and historical application time. Historical application time uses your browser's local timezone; display uses Africa/Casablanca. If omitted, current time is recorded.
- View application / sync opens the stored status and recipient, and Retry tracker sync does not send mail. Existing attempts with the same normalized URL are rejected rather than silently duplicated.
- Manual and SMTP records reuse the existing Google Sheets integration and the spreadsheet ID from your .env. Failed sheet sync does not lose local history. Retry after fixing credentials/access.

No real mail or sheet writes were performed during testing. Backend tests: 16 passed using SQLite and mocked SMTP/Sheets. JSX syntax parsed successfully; full frontend build, PostgreSQL/Docker runtime and live Sheets synchronization still require local verification. Existing database backups are recommended before updates. No schema migration is introduced by this patch.
