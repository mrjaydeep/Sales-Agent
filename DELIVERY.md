# TradeIntel sales operations

## What runs automatically

Morning research rotates across eight audiences, looking for relevant businesses and their official contact pages.

When the campaign is authorized, the morning job can process one bounded delivery batch if time remains. GitHub Actions requests additional batches at minutes 11, 31 and 51 from 03 through 13 UTC. These schedules can be delayed. The dashboard reports the last actual worker request separately from morning research. A batch searches at most once per India clock hour, inspects existing websites, checks replies before sending and rechecks eligibility and limits for each message. An idle worker checks inbox headers about hourly. Demo bookings stop acquisition follow-ups.

All Brave calls share a database counter. Defaults are 19 requests per day and 500 per calendar month in India, including manual searches and failed requests. Usage before installation or outside this database is excluded. Change BRAVE_DAILY_LIMIT and BRAVE_MONTHLY_LIMIT in Production if needed. Zero disables new searches. The former expanded search mode is retired.

## Start and monitor

1. Keep DASHBOARD_TOKEN and CRON_SECRET separate and private. Configure your mailbox, verify it and set LIVE_SEND=true and CRON_PAUSED=false when ready. Use a commercial hosting plan and a provider that permits your outreach.
2. In GitHub Actions secrets set CRON_SECRET to the Vercel value. Set the repository variable DELIVERY_SCHEDULE to enabled. Check the target hostname in the workflow if moving domains.
3. In Overview review templates and audience limits before authorizing automatic sending. Pause stops new automated sends after any in-flight send. Set LIVE_SEND=false and redeploy to disable all mail including signup codes.
4. In GitHub Actions run TradeIntel delivery with **check_only** selected to test authentication without sending. Clearing it runs a real batch. Inspect run history and the dashboard heartbeat. A successful diagnostic does not count as a delivery run.
5. Share the public **/learn** page on your website, in your newsletter or on social channels. Visitors can try a lesson and explicitly subscribe. A code sent to the visitor must be confirmed before enrollment. Codes expire in 15 minutes. Address, IP and global limits apply. Set SIGNUPS_ENABLED=false to disable new signups. This page does not publish or advertise itself.
6. Record demo bookings, purchases and refunds in Contacts or through authenticated lifecycle events. Check the support inbox for interested replies, bounces and objections. The agent does not negotiate commissions, handle objections, issue refunds or close contracts. Review uncertain deliveries in Sent before taking action.

Daily limits are ceilings, not promises. Previously approved manual records stay eligible. Pending messages remain manual. No cold consumer addresses are collected. No purchase integration is inferred from a signup.

## Automatic qualification and cost controls

A partnership invitation is optional for B2B. The agent checks audience fit, first-party business mailboxes, outreach restrictions, duplicates and suppression before a call introduction. Consumer opt-in remains required.

Qualification and automatic email delivery use zero model calls. Scheduled research uses offline briefs by default. Manual AI requests have shared limits of 2 per India calendar day and 40 per month per database. Set GROQ_DAILY_LIMIT or GROQ_MONTHLY_LIMIT to zero to block all Groq calls. Each attempt reserves capacity before the request, including failures. Prompts are limited to 3,200 UTF-8 bytes and completions to 600 tokens. These are usage limits, not a currency guarantee. Other applications using the same key have separate usage. GROQ_BACKGROUND=true allows research to share the same allowance. The dashboard shows remaining usage information.

### Connect consumer signups once

Set a new private CONSENT_SECRET in Vercel Production and in the trusted TradeIntel backend. Redeploy. Send POST requests from that backend to https://sales-agent-red-seven.vercel.app/api/consent with Authorization set to Bearer followed by that secret. Never expose it in browser code. Only notify the agent after verifying email ownership and recording explicit marketing permission. Send withdrawals promptly, even if the contact has not yet been imported.

Example enrollment body

```json
{"email":"customer@example.com","name":"Example","reference":"consent-record-123","opted_in":true,"email_verified":true}
```

Example withdrawal body

```json
{"email":"customer@example.com","reference":"withdrawal-124","opted_in":false}
```

Suppression takes priority over subsequent enrollment. Registration, purchases and public forum posts alone do not count as marketing permission. The endpoint needs the actual signup backend to call it. Existing authenticated lifecycle events still determine which customer template applies. Automatic delivery remains controlled by the separate campaign switch.
## How prospects qualify

Research scores audience fit separately from permission to send. A market or investing topic adds 40 points. A learning audience or programme adds 30. A direct education or investment club match adds 20. Evidence of an active offering adds 10. A likely fit needs both market and audience evidence, or a direct match such as a trading academy or investment club. The score describes observed relevance. It is not a probability of conversion.

Discovery checks official pages for relevant offerings and published business contacts. Replies stop follow-ups and appear in Sales handoff.

This uses Brave and public website checks within the existing budget. It requires no additional provider key or routine Groq use.
