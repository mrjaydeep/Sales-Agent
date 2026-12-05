## Deploy on Vercel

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

Each invocation has a 300-second limit. The agent stops starting slow operations after 150 seconds to leave time for in-flight work. Review failed or partial runs and retry manually. An interrupted run can be reclaimed after ten minutes. A manual retry can repeat content generation. Daily research prepares drafts and never sends automatically. Before enabling delivery, configure the dedicated SMTP and IMAP mailbox in Production and verify connectivity with a consenting test address. Keep the dashboard token private and use deployment access controls where available.

### Titan Mail

Enable third-party access in Titan. Enable two-factor authentication and generate a dedicated application password under Preferences > Security & Access. See [Titan's instructions](https://support.titan.email/hc/en-us/articles/59899461438233-Application-Password-in-Titan-for-Third-Party-Clients). For the standard Titan servers, set these Production variables. Use the regional servers listed in your account if different.

```
SMTP_HOST=smtp.titan.email
SMTP_PORT=587
SMTP_USER=support@tradeintelai.in
IMAP_HOST=imap.titan.email
IMAP_USER=support@tradeintelai.in
LIVE_SEND=false
```

Set SMTP_PASSWORD and IMAP_PASSWORD separately to the same application password. Redeploy and click **Test mailbox** after connecting. This checks SMTP STARTTLS and read-only IMAP over TLS on port 993 without sending. It cannot verify delivery. For an actual test, enable LIVE_SEND, redeploy and explicitly approve and send a single draft to your own address. Check replies and opt-outs manually. The inbox sync reads headers from the past 30 days, including unrelated support messages, and may stop outreach when a known contact writes to support.
