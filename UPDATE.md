# JobFinder AI v1.4 — hosted portfolio email update

Requires the v1.3 Personal Easy Apply patch already installed. This small patch replaces only the email/profile module, React entry file and API tests. It does not contain CVs, credentials, or database files.

1. Back up your project. Extract this ZIP into your existing JobFinderAI_Production directory, accepting replacement of matching files.
2. Keep `.env`, `compose.yaml`, and both CV PDFs. The default portfolio URL is https://aymen-alarcon.github.io/portfolio/; if you previously set PORTFOLIO_URL to another address, update or remove that override. No new environment variable is required.
3. Run `docker compose --profile airflow up -d --build api web` in PowerShell. Refresh http://localhost:3000 with Ctrl+F5.
4. Open My profile and check the portfolio link. Open a fresh Easy Apply draft in French or English. Verify the three links and selected CV. Download the EML and verify it contains only one PDF attachment. For a live SMTP test, use your own email and a job that has not already been sent; the existing duplicate-send guard remains active.
5. Optional: delete backend/app/private/Portfolio.html from your local project. It is no longer used. Keep the CV PDFs. Do not publish private documents or the backend image.

Both SMTP and EML export use the same message builder, which now attaches only the selected CV. Generated email text includes the portfolio, LinkedIn and GitHub links. Existing drafts already open in a browser should be regenerated. User edits to draft text are respected.

Verification: 10 backend tests passed locally with SQLite and mocked delivery, including French/English drafts, one PDF attachment, portfolio URL in exported and mock-sent messages, and duplicate protection. No live emails sent. Browser build, Docker runtime and public portfolio availability were not verified in this environment.
