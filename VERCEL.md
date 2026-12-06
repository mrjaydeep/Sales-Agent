## Deploy on Vercel

For the optional scheduled delivery workflow, see [Automatic outreach](DELIVERY.md). An authorized campaign can send a bounded batch after scheduled research.

Use a Vercel plan that permits commercial use. The Hobby plan is personal and non-commercial. Database hosting, search and model usage can have separate charges.

### 1. Import and configure

Import `mrjaydeep/Sales-Agent`, branch `main`, root directory `./`, framework **FastAPI**. Leave build and output overrides empty. The app is the root `app.py`. Keep Vercel system environment variables enabled.

Create a dedicated empty PostgreSQL database (for example Neon through Vercel Marketplace Storage). Connect it to Production. Use a TLS connection string, preferably the pooled URL. If you need to create the Vercel project before connecting Storage, deploy with scheduling paused, connect the database, then redeploy. The app refuses local SQLite storage on Vercel.

Set these **Production** environment variables under Project Settings. Redeploy after changes. Never prefix secrets with NEXT_PUBLIC or put them in Git.

| Name | Value |
| --- | --- |
| DATABASE_URL | PostgreSQL URL from Storage. POSTGRES_URL also works. |
| DASHBOARD_TOKEN | Private random token for opening the CRM |
| CRON_SECRET | Different random token. Vercel attaches it to scheduled requests. |
| BRAVE_API_KEY | Fresh Brave Search key |
| GROQ_API_KEY | Fresh Groq key |
| GROQ_MODEL | Optional, defaults to openai/gpt-oss-20b |
| CRON_PAUSED | Set true during migration, then false |
| LIVE_SEND | false |

Generate each token separately with `python -c "import secrets; print(secrets.token_hex(32))"`. Keep them in a password manager. No SMTP credentials are needed for research. Keep production secrets out of preview deployments.

### 2. Preserve the local CRM

Keep scheduling paused and avoid dashboard writes while transferring data. Stop and disable the Windows task **TradeIntel Growth Daily** before the final copy. Keep a private backup of growth.db. From the local project folder run:

```powershell
python -m pip install -r requirements.txt
python migrate_crm.py growth.db
```

Paste the same PostgreSQL URL into the hidden prompt. The importer reads SQLite without changing it, creates the remote schema, refuses populated CRM tables and checks counts before committing. It copies leads, drafts, content, events, opt-outs, research and schedule history. Check the dashboard with DASHBOARD_TOKEN. Do not restart the local task after switching. If starting fresh, preserve any real suppression and delivery history before enabling outreach.

### 3. Start and verify

Set CRON_PAUSED=false and redeploy Production. Open the production URL, enter DASHBOARD_TOKEN and connect. Check **Settings > Cron Jobs** for GET /api/cron at 02:30 UTC (08:00 India time). No browser or local computer needs to stay open. Vercel ignores the local AUTO_RUN and RUN_AT settings. Change the schedule in vercel.json if needed and update the dashboard time label to match.

Use the Vercel cron Run action and inspect function logs and the dashboard after refreshing. A direct browser visit without the secret should return 401. A completed day copied from SQLite is skipped. The authenticated dashboard cycle button can explicitly run another cycle, including while cron is paused, and can incur API charges.

Each invocation has a 300-second limit. The agent stops starting slow operations after 150 seconds to leave time for in-flight work. Review failed or partial runs and retry manually. An interrupted run can be reclaimed after ten minutes. A manual retry can repeat content generation. Manual research does not deliver. Scheduled research can run one authorized batch. Before enabling delivery, configure the dedicated SMTP and IMAP mailbox in Production and verify connectivity with a consenting test address. Keep the dashboard token private and use deployment access controls where available.

### GoDaddy Professional Email powered by Titan

For this mailbox, use [GoDaddy's client settings](https://www.godaddy.com/en-in/help/use-imap-settings-to-add-my-professional-email-powered-by-titan-to-a-client-32204) in Vercel Production.

```
SMTP_HOST=smtpout.secureserver.net
SMTP_PORT=465
SMTP_USER=support@tradeintelai.in
IMAP_HOST=imap.secureserver.net
IMAP_USER=support@tradeintelai.in
LIVE_SEND=false
```

Set SMTP_PASSWORD and IMAP_PASSWORD as sensitive variables using the mailbox password. Keep credentials out of Git and chat. Redeploy and click **Test mailbox**. This checks encrypted SMTP login and read-only IMAP access on port 993 without sending. For a controlled delivery test, enable LIVE_SEND, redeploy and explicitly approve and send a single draft to your own address. Review replies and opt-outs manually. Inbox sync checks recent headers and can stop outreach on unrelated support messages from known contacts.

Port 465 uses implicit TLS. Other ports require STARTTLS, including 587 for standard Titan accounts using smtp.titan.email and imap.titan.email.
