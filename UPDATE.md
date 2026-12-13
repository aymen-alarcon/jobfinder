# JobFinder AI — personal profile and Easy Apply update

Private local-use patch for Aymen Oumaalla. Includes all Morocco + sorting changes from the previous patch.

## Install (Windows PowerShell)
1. Back up your project directory and PostgreSQL database. Do not delete volumes.
2. Extract the patch into the existing JobFinderAI_Production directory, overwriting matching source files. The ZIP does not include `.env`, `compose.yaml` or database volumes. Keep your working configuration.
3. Add `backend/app/private/` to your existing `.gitignore` if missing. Do not publish the archive or Docker API image: it contains the supplied CVs and portfolio.
4. Run `docker compose --profile airflow up -d --build api web` from the project root. Then `docker compose --profile airflow ps -a` and `docker compose logs --tail=50 api`.
5. Refresh http://localhost:3000, log in, select My profile, and verify the skill groups. Existing scores are recalculated at API startup, and whenever Preferences are saved. New jobs are scored during collection. A new application_attempts table is created without deleting existing data.

## Match scoring
50 points: proportion of recognized technical skill mentions present in your CV/portfolio profile; zero if no recognized mentions. 25 points: a saved keyword in title (15 if description only). 15 points: Morocco (8 if potentially eligible international remote; zero when incompatible with remote-only). 10 points: entry-level signals (5 unknown, 0 senior signals). These weights are design choices. Recognized gaps are a limited dictionary, not comprehensive requirement extraction; mentions may be optional. No skill levels are inferred. Score is not a hiring probability or semantic embedding score. Use Why this match? on a job card to inspect evidence. Set remote-only off for local roles. Highest match sorts globally; Morocco first prioritizes geography. Jooble key is still needed for better Morocco coverage.

## Easy apply
Select Easy apply on a listing. A tailored French/English template uses job title, employer, recognized matched skills and documented training/project experience. Review and edit the email. Select the appropriate CV (AI or ServiceNow/web). The private portfolio HTML is also attached, and LinkedIn/GitHub links are in the draft. Both uploaded portfolios were identical; one copy is included and its placeholder contact email was corrected using the CV. Optionally set `PORTFOLIO_URL=https://your-actual-public-portfolio` in `.env` if you have a hosted portfolio. No public portfolio URL was supplied. HTML attachments may be rejected by some mail systems; use a hosted link and send the PDF via your email client instead if necessary.

Recipient is intentionally blank: verify an explicit recruitment email on the original job listing, or apply through the original portal. Do not guess recipients. No automatic applications, no bulk emailing, no LinkedIn Easy Apply automation. No email is sent by opening the draft. Download email (.eml) creates a MIME message with attachments; email clients vary in how they open/import EML, so verify attachments and recipient before sending manually. Direct Send application requires the confirmation checkbox and SMTP credentials in the API container. One direct send attempt per job is recorded (sent, pending or uncertain). If uncertain, check sent mail and avoid duplicate attempts; the app does not auto-retry.

For authorized SMTP, use the existing SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM variables. For Gmail use an eligible account and an app password rather than the regular password; SMTP_FROM must be an authorized sender. DIGEST_TO is only for daily notifications, not job applications. Recreate the API after any .env changes: `docker compose up -d --force-recreate api`. Never share actual passwords or tokens. OpenAI is not needed for the new match or draft functions; existing optional classification remains separate and sends listing text, not the CVs.

## Verification and limitations
Backend pytest uses an isolated SQLite DB and mock SMTP/collectors. No real application email was sent. Run tests with `cd backend; python -m pytest -q` after installing requirements. Docker/PostgreSQL runtime, live SMTP delivery and browser behavior still require local verification. This is a local single-user patch, not a production security certification. Keep API and frontend bound to localhost. Private CV files are included in the backend Docker image; don't publish it.
