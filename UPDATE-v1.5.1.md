# JobFinder AI v1.5.1 — Explicit Send fix

Requires installed v1.5. Extract into existing project root, overwrite files. Preserve .env, compose.yaml, database volumes and private CVs.

Run from PowerShell:

```powershell
docker compose --profile airflow up -d --build --force-recreate api web
```

Refresh localhost:3000 with Ctrl+F5. Open Easy Apply, verify recipient and text, choose CV, tick approval, then Send application. No application is sent by collection or draft creation. SMTP acceptance is recorded locally; Sheets sync is attempted afterwards. Retry tracker sync never sends email. External sending via .eml and manual confirmation remain available.

If SMTP reports uncertain delivery, check Gmail Sent. Do not resend automatically. Interrupted `sending` records need manual database reconciliation; no automatic resend. SMTP acceptance is not proof of inbox delivery. The new native spreadsheet ID is the default; existing GOOGLE_SPREADSHEET_ID in .env takes precedence. Keep your service-account credentials and SMTP password private.

Tests: 14 passed using SQLite and mocked SMTP/Sheets. Live delivery, frontend build and Docker runtime were not tested. No real emails were sent.
