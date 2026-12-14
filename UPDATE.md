# JobFinder AI v1.5 — Manual applications, posting dates and Sheets

Apply over the existing v1.4 folder. Back up the project and PostgreSQL first. Extract the patch into the project root, replacing the listed backend/frontend files. Do not replace .env, compose.yaml, or private CVs. From PowerShell run:

```powershell
docker compose --profile airflow up -d --build api web
docker compose --profile airflow ps -a
```

Refresh the browser. Startup adds nullable `jobs.posted_at` to the existing schema without dropping records. Run collection again to populate available posting dates. Remotive publication_date and Arbeitnow created_at are used; Jooble's update date is not treated as publication. Unknown dates remain unknown. Newest/oldest sort known posting dates first. Existing first_seen remains for notifications.

## Recruiter contact lookup

Easy Apply extracts a unique explicitly advertised recruitment-role inbox from listing text. It never guesses personal Gmail addresses. Optional public web search uses Brave Search API when `BRAVE_SEARCH_API_KEY` is configured in .env (authorized account; may cost money). It looks for a company-name match and a role inbox on a result with the matching domain. Suggestions are not verified ownership or deliverability; review the source. No result or multiple candidates leaves recipient blank. Do not send to private or unverified addresses. No API key is required for listing extraction.

## Google Sheets setup

Target ID: `1kXzdZVI_JRKJ8IayOpu5b-YpB8qZm_J0`. Connector access returned 404, so the original workbook could not be inspected or modified. The runtime uses a dedicated `JobFinder Applications` tab, preserving other tabs. If the supplied file is Excel in Drive rather than native Sheets, open it and use File > Save as Google Sheets, then copy the new spreadsheet ID into the setting below. Do not make the spreadsheet public.

Use an authorized Google Cloud project, enable Google Sheets API, create a dedicated service account and, if allowed by your organization's policies, download a JSON service account key. Share only the target spreadsheet with that service account email as Editor. Keep the JSON outside the project and never commit or paste it into chat. If key creation is prohibited, use an approved credential method instead; this patch expects a service account JSON key. Do not use Gmail SMTP app passwords for Sheets.

In PowerShell, substitute your private key path:

```powershell
[Convert]::ToBase64String([IO.File]::ReadAllBytes('C:\private\jobfinder-service-account.json')) | Set-Clipboard
```

Paste the clipboard value into your existing .env locally (base64 is not encryption):

```dotenv
GOOGLE_SPREADSHEET_ID=1kXzdZVI_JRKJ8IayOpu5b-YpB8qZm_J0
GOOGLE_SERVICE_ACCOUNT_B64=YOUR_PRIVATE_BASE64_KEY
BRAVE_SEARCH_API_KEY=
```

Then `docker compose up -d --force-recreate api`. The API service must use `env_file: .env` (as in the original compose). Clear clipboard and keep .env private.

## Manual workflow

Open Easy Apply, verify suggested contact and editable email, download .eml and open it in an email client that supports sending .eml drafts (or copy subject/body into Gmail and attach selected CV yourself). Send manually. Only after sending, check the confirmation box and click Confirm sent / sync tracker. No SMTP application sending endpoint remains active; daily notification SMTP remains unchanged. A record is saved in PostgreSQL before syncing. If sync fails, confirm again with the same recipient to retry without changing the timestamp. Do not send the email a second time. Spreadsheet rows contain stable ID, company, recipient, confirmation timestamp in Casablanca timezone, position, source URL, original posting date and status. Confirmation time is recorded, not a Gmail-verified send time. Single API instance supported; no multi-replica exactly-once guarantee. Existing sent attempts can be synced by confirming again. No automatic background retry.

## Verification

Run `docker compose exec api python -m pytest -q` only if tests are mounted/copied in the container; otherwise run locally from backend with requirements installed. The patch was tested using SQLite and mocked sync; no real email or Sheets writes were performed. Live PostgreSQL migration, frontend production build, external search and Google Sheets authorization require local testing. For a first test, use a synthetic job and your own email, not a recruiter. Do not confirm until you have actually sent it. Existing credentials should be rotated if previously exposed.
