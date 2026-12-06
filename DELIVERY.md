## Automatic outreach

Automatic sending starts **off**, even if LIVE_SEND is already true. The existing Vercel research job stays separate from delivery. Use an eligible commercial hosting plan and confirm that your mailbox provider permits the intended outreach. Review bounce messages and opt-outs regularly. SMTP acceptance does not guarantee inbox delivery.

### One-time setup

1. Deploy the latest main branch. Keep LIVE_SEND=true and set CRON_PAUSED=false in Vercel Production. Redeploy after environment changes. Verify **Research > Test mailbox**.
2. In GitHub open **Settings > Secrets and variables > Actions**. Add repository secret **CRON_SECRET** with the same value as Vercel. Under Variables add **DELIVERY_SCHEDULE** with value **enabled**. Enable Actions if disabled. The workflow targets sales-agent-red-seven.vercel.app. Update that URL if moving domains. Never put the token in the workflow file.
3. In **Contacts**, check business sources and record the reason for outreach. Import verified contacts from a spreadsheet or connect your consented customer records using the authenticated leads and events APIs. Public discussion participants are never enrolled automatically. Import skips duplicates and reports their row numbers.
4. In **Overview**, expand the daily limits, review the exact messages and authorize delivery once. Start with a small pilot and monitor replies. Saving limits replaces the legacy daily cap for both manual and automatic sends. Zero disables that audience. Pause stops new automated sends after any in-flight send. To disable manual sends too, set LIVE_SEND=false and redeploy.
5. In GitHub **Actions > TradeIntel delivery**, use Run workflow to start a real batch or wait for the schedule. Refresh Overview to see results. A workflow run can send real mail immediately after authorization.

The workflow requests batches at minutes 07, 27 and 47 from 03 through 13 UTC (08:37 to 19:17 India time). GitHub schedules can be delayed or skipped and consume Actions minutes. Each batch checks inbox headers before delivery, processes up to 12 per audience, and stops on errors. The optional expanded search adds up to six Brave calls per batch. With the standard schedule that is up to 198 additional calls per day. Leave it unchecked to avoid this extra usage.

Targets default to 110 per audience per India calendar day. Actual volume depends on verified contacts, consent, provider limits and successful runs. The agent never fills shortages by repeatedly contacting the same person. It uses the reviewed templates for automated messages and reserves Groq-generated copy for manual review. Businesses receive an initial message and at most one follow-up after the configured interval. Consumers receive a welcome or applicable lifecycle message with documented marketing opt-in. A purchase, reply, suppression or prior draft can exclude a contact. Existing pending and approved drafts stay manual. Use **Messages > Use campaign text** to replace an incorrect draft before reviewing it. Check the mailbox Sent folder for uncertain deliveries. Do not retry blindly.

The dashboard shows messages accepted by SMTP, eligible contacts and shortfalls. It does not track opens or automatically process delivery failures. Review bounces and mark invalid addresses closed. Monitor the support inbox because the reply scan only checks recent headers and can also stop outreach on unrelated replies.

## Automatic qualification and cost controls

Daily research checks relevant public HTTPS pages. A business qualifies only when the page contains market education context, an explicit partnership invitation and a matching role mailbox on the same domain. The CRM saves the source, wording and time. Generic contacts, uncertain matches, suppressed addresses and already represented domains are skipped. These rules cannot establish legal permission or guarantee mailbox deliverability. Review your campaign policy before enabling automatic delivery. A manual prospect search also checks up to 12 returned pages. No extra paid search mode is enabled by this change.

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
