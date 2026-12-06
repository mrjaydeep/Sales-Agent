## Production campaign workflow

The current Vercel deployment uses two daily jobs in Indian time. Morning research targets 08:00. The 14:00 backup checks existing websites and processes eligible mail even when the GitHub worker is delayed. Actual start times can vary. GitHub also requests batches throughout the day. Production automatic email is limited to 08:00 through 18:59 IST. Existing daily caps, inbox checks, suppression and campaign pause apply across workers.

**Check existing websites** runs research only. It uses no paid searches or model calls. Contact records show the pages checked, audience signals and reasons for holds. B2B outreach uses suitable role mailboxes published on relevant businesses’ own domains. A partnership invitation is optional. Publication alone establishes neither consent nor deliverability. Replies stop the sequence and appear in Sales handoff. The sales team handles calls through Titan. Consumer marketing still requires opt-in. Recognized automatic responses and delivery notices with matching message references pause outreach. Search Contacts for `mail_hold`. Inbox processing reads headers only, so review actual conversations in Titan.

New audience emails include the public lesson. Confirmed subscriptions are attributed to the audience link used when requesting the code. This is aggregate referral attribution, not a commission ledger. Keep the production lesson URL in campaigns.py current if moving domains. Track demos and purchases through CRM events. Historical contacts retain their original audience labels.

The design draws on [Sellbird](https://github.com/ethanplusai/sellbird) for evidence-based prospect research and funnel reporting. The runtime remains independent of Sellbird. No additional model subscription is required.

# TradeIntel Growth AI — v1

**[Deploy on Vercel, migrate the CRM and enable daily research](VERCEL.md)**

An approval-first B2B and B2C sales workspace for https://www.tradeintelai.in. It is a working MVP, not a hosted service or a guarantee of sales. All outbound sending and social publishing remain under the operator's control. No API credentials or real leads are bundled.

## [Enable scheduled outreach and import contacts](DELIVERY.md)

The instructions below describe manual mode unless stated otherwise. Automatic delivery is a separate opt-in workflow with its own audience limits.

## New sales workflow

Share the public /learn lesson for confirmed consumer signups. See [current schedules, budgets and delivery controls](DELIVERY.md) for the hosted workflow. The older desktop runner described below is optional.

## What works

- B2B research: Brave Search finds public business pages, stores title, URL and description, deduplicates by URL and email, and scores potential fit using transparent keyword rules. A person must confirm relevance, public business contact and outreach eligibility before drafting. It does not scrape LinkedIn or harvest private contact details.
- Outreach: Groq, Meta, Ollama Cloud or Gemini optionally prepares email bodies using business name and public source URL; otherwise templates work offline. The model does not visit the source page itself or verify the business. Manual review and editing are required. One initial email and one follow-up per B2B prospect, at least five days apart by default. Manual drafts require approval and explicit send. A verified contact and recorded lawful basis are mandatory.
- B2C intent: search for public discussions and prepare helpful public replies for review. No automated unsolicited DMs or social posting.
- B2C lifecycle: add consented customers, record registered, checkout abandoned, Gold purchased/expiring and subscription events. Draft relevant onboarding, checkout help or upgrade messages. Each purpose can be drafted once per contact. Purchases cancel conflicting drafts, and subscription purchases stop acquisition outreach. No live connection to TradeIntel's DB/payment gateway is included.
- Inbox: IMAP reads the last 30 days of message headers from a dedicated mailbox, stops pending outreach on inbound replies from known contacts and records obvious subject-line opt-outs. It does not analyze message bodies; review inbox, bounces and other opt-outs manually. It is intentionally conservative and may stop outreach for older or unrelated messages.
- CRM: status, qualification, editable drafts, explicit approval, source tracking, manually recorded revenue and payment-event deduplication. State persists in SQLite locally or PostgreSQL on Vercel. Revenue is net of recorded refunds, not profit or independently reconciled payment data.
- Content: optional Groq, Meta, Ollama Cloud or Gemini drafts an educational newsletter, LinkedIn/X content and reel script; without a provider it produces a writing brief. No current market data or social auto-publishing is integrated.
- Daily runner: prepares research and drafts on a configured IST schedule while running. It does not send. After restart it may run again on the same day; lead and outreach deduplication are persistent, content drafts may repeat.

## 1. Start locally (Windows PowerShell)

Extract the ZIP, open the folder in VS Code, and run:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe app.py
```

Open http://127.0.0.1:8008. No API keys are needed to add leads manually, record events, create template drafts or test the approval flow. The dashboard binds to loopback by default. `LIVE_SEND=false` prevents real delivery. Set a strong random `DASHBOARD_TOKEN` before using anything beyond loopback; enter it in the dashboard to connect. Do not expose this MVP publicly; use an authenticated private network or SSH tunnel and HTTPS for remote access. Set a token even locally if other people can access your computer.

## 2. Configure live discovery and drafting

Edit `.env` locally (never commit or share it):

- `BRAVE_API_KEY`: https://brave.com/search/api/ (web research; may incur charges).
- `GROQ_API_KEY` enables Groq and takes priority over other providers. Set `GROQ_MODEL` to override the default `openai/gpt-oss-20b`.
- `MODEL_API_KEY` enables Meta Model API and takes precedence over Ollama and Gemini. The default `META_MODEL` is `muse-spark-1.3`. Restart after changing settings. Provider errors stop generation. Clear all provider keys for offline templates.
- `OLLAMA_API_KEY` enables Ollama Cloud and takes precedence over Gemini. Set `OLLAMA_MODEL` to change the default `gpt-oss:20b`.
- `GEMINI_API_KEY`: https://aistudio.google.com/ (optional AI drafting; usage may incur charges). Choose an available model supporting `generateContent` via `GEMINI_MODEL`. Default is a configurable example, not a guarantee of model availability.
- `DASHBOARD_TOKEN`: create a random secret with `python -c "import secrets; print(secrets.token_urlsafe(32))"`.

Restart the app after editing `.env`. Click **Discover business prospects**. Open each source, confirm it is an appropriate organization, enter its verified business email and document the reason you are eligible to contact it. For B2C use only explicit documented marketing consent, not scraped emails. Do not send private consent records or personal customer details to an LLM. The app sends public business names/URLs or discussion snippets to the configured provider; review provider terms and your privacy requirements before enabling.

## 3. Email (optional; disabled by default)

Use a dedicated authorized outreach mailbox, not a personal inbox. Configure `SMTP_USER`, `SMTP_PASSWORD`, `IMAP_USER`, `IMAP_PASSWORD`, host and port. Gmail app passwords are available only on eligible accounts; enable 2-step verification if appropriate and use a supported app password, not your normal password. If your organization requires OAuth, this version needs an OAuth adapter before it can send. Review provider restrictions on promotional mail, applicable laws and deliverability requirements (SPF/DKIM/DMARC). Use a provider that permits your specific outreach. Verify domain/identity, opt-out handling and test with your own consenting address. Only then switch `LIVE_SEND=true` and restart.

Prepare a draft, edit it, approve the saved version and click Send. A separate confirmation precedes each email. The app syncs inbox headers before each live send. Before campaign limits are saved the manual cap is 20/day and the default is 10/day, not a recommendation to send that many. No automatic retry of uncertain deliveries; check Sent manually. This system is not a bulk-mail platform. Remove/stop recipients immediately if they object. If a provider does not permit this use, do not enable sending.

## 4. Daily autonomous draft/research loop

Set AUTO_RUN=true to schedule research inside the dashboard. Keep one instance running. The dashboard shows the last result after refresh. It runs once per India calendar day at or after RUN_AT, including late starts. An interrupted cycle can repeat. Failed or partial cycles can be rerun manually. Search rotates cities and checks up to 12 sites per cycle for public role addresses in Brave snippets. Review each source and eligibility before drafting. API usage may incur charges.

Alternatively, leave AUTO_RUN=false and run the separate worker in a second terminal:

```powershell
.\.venv\Scripts\python.exe runner.py --once
.\.venv\Scripts\python.exe runner.py
```

The worker runs at `RUN_AT` (default 08:00 IST), when the process is running. `--no-research` skips paid search calls. Schedule it only once per deployment, or use a single cron/Task Scheduler invocation with `--once`. It prepares drafts and research, never sends or posts. Keep the app and worker on the same DB file. Do not run multiple app workers or concurrent cycles in this MVP.

## 5. Integrating TradeIntel AI's existing backend

Do not replace your production app or grant this system write access to your production database. After checking schema and user consent, add an authenticated, server-side event adapter. The dashboard API currently uses the same bearer token for all operations; keep it private. For production, create a scoped service credential and separate read/ingest permissions. Example using synthetic data (never expose the token in browser JavaScript):

```python
import requests, os
base = 'http://127.0.0.1:8008/api'
h = {'Authorization': 'Bearer ' + os.environ['GROWTH_TOKEN']}
r = requests.post(base+'/leads', headers=h, json={
    'kind':'b2c', 'name':'Example Customer', 'email':'customer@example.com',
    'source':'consent-record-001', 'notes':'Marketing opt-in verified by backend',
    'verified':True, 'eligible':True}, timeout=15)
r.raise_for_status()
lead_id, created = r.json()
r = requests.post(f'{base}/leads/{lead_id}/event', headers=h, json={
    'event':'gold_purchased', 'amount_paise':4900,
    'external_id':'example-payment-001'}, timeout=15)
r.raise_for_status()
```

Use unique IDs for real, verified payment events. Map your actual payment events and subscription expiry times before production use. Registration alone does not equal marketing consent. Record withdrawals immediately with `/api/leads/{id}/stage` and `{"stage":"unsubscribed"}`. Payment amounts use paise. `refund` subtracts from recorded revenue. Deduplication is by unique external event ID; use stable identifiers. The app does not validate payment signatures or calculate tax, margins or LTV. Do not expose endpoints directly to payment providers without a verified adapter.

## 6. Docker (optional, private access only)

```bash
docker build -t tradeintel-growth .
docker volume create growth-data
docker run -d --name growth --restart unless-stopped --env-file .env -e GROWTH_DB=/data/growth.db -p 127.0.0.1:8008:8008 -v growth-data:/data tradeintel-growth
```

Set `DASHBOARD_TOKEN` first. Use an SSH tunnel to access the private port remotely. To trigger a cycle inside the same container: `docker exec growth python runner.py --once`. For recurring execution use a single host scheduler. Back up the SQLite file safely using SQLite's backup API; protect secrets and customer information, define access, retention and deletion procedures. This is not a hardened multi-tenant production service.

## 7. Tests and limitations

Run `python -m unittest -v test_app` (install `httpx` for the API smoke test if needed: `python -m pip install httpx`). Tests use synthetic contacts, a temporary database, mocked search and mocked SMTP, and no live network calls. The application was locally tested in the creation environment; your credentials, providers, browser environment, Docker deployment, payment integration and real deliverability have not been verified. The browser dashboard has not been end-to-end visually tested. No real email was sent.

This software is not a compliance determination. Verify actual TradeIntel functionality and advertising/financial-services rules before outreach. Do not make profit promises, buy/sell recommendations, misleading regulatory claims or send spam. The AI instructions are not a guaranteed compliance filter. Check all AI-generated content and only approve truthful, relevant outreach. For production: implement scoped auth, audit logs, consent revocation integration, provider OAuth/webhooks, bounce handling, database migrations, stronger deduplication and idempotency, a robust scheduler, metrics/monitoring, privacy controls and security review.

## Reference docs

- Brave Search: https://api-dashboard.search.brave.com/api-reference/web/search/get
- Gemini: https://ai.google.dev/gemini-api/docs
- Google Workspace SMTP: https://knowledge.workspace.google.com/admin/gmail/send-email-from-a-printer-scanner-or-app

## Files

`app.py` — API, agents, CRM and sending safeguards. `dashboard.html` — local UI. `runner.py` — daily draft-only scheduler. `.env.example` — configuration. `requirements.txt` — dependencies. `Dockerfile` — optional local/private container. `test_app.py` — offline tests.


## Dedicated mailbox

Run python setup_mail.py from the project directory in a private terminal. It tests encrypted SMTP and IMAP using one mailbox or application password, then saves the settings locally with delivery off. OAuth-only mailboxes need a different adapter. Restart the dashboard after changes. Test with your own consenting address before external outreach. Manual drafts still need approval and an explicit send.

## Run on a Linux VM with Docker Compose

Choose a VM with persistent storage and Docker Compose installed. Check host pricing, availability and outbound SMTP access. Keep the dashboard private.

1. Clone this repository on the VM and enter its directory. Run `cp .env.example .env && chmod 600 .env`.
2. Edit the private file. Set a long random DASHBOARD_TOKEN, fresh GROQ_API_KEY and BRAVE_API_KEY values, AUTO_RUN=true and LIVE_SEND=false. Keep RUN_AT=08:00 for India time.
3. For an existing CRM, first set AUTO_RUN=false and stop the Windows task. Transfer a consistent SQLite backup over SSH. Run `docker compose build`, then `docker compose run --rm --no-deps -T agent sh -c 'test ! -e /data/growth.db && cat > /data/growth.db' < backup.db`. Keep backups outside the repository and Docker build context. Never overwrite a populated volume.
4. Run `docker compose up -d --build`. Check `docker compose ps` and `docker compose logs --tail 50`. The named volume retains data across container replacements. Back it up separately. Avoid `docker compose down -v`, which deletes volumes.
5. From your computer run `ssh -L 8010:127.0.0.1:8008 USER@VM_HOST`. Open http://127.0.0.1:8010 and enter the token. Verify leads and suppression history. Keep the Windows task disabled once migrated. Set AUTO_RUN=true and run `docker compose up -d` again after changing settings.

## Render setup

The render.yaml Blueprint requests a paid single instance and persistent disk. Review costs before deploying. Supply fresh GROQ_API_KEY and BRAVE_API_KEY secrets. Retrieve the generated DASHBOARD_TOKEN from Render and enter it in the dashboard. Restrict access to trusted users. Configure mailbox secrets separately. Never upload .env or the database to Git.

The hosted database starts empty. To preserve contacts, opt-outs and send history, stop the local task, transfer a consistent SQLite backup privately to /data/growth.db before enabling hosted research or delivery, and verify the records. Disable the local scheduled task when switching hosts. Keep LIVE_SEND=false until verified. The Windows task is named TradeIntel Growth Daily. It requires a signed-in user and an awake PC.
