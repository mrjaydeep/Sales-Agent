"""Bounded delivery for documented contacts. Only exact campaign templates can auto-send."""
import json
import time
from datetime import datetime, timedelta, timezone

PARTNER_OFFER = (
    "We also offer an optional partner program. You can earn a commission for each "
    "student you refer who qualifies under the program terms. I'm happy to share "
    "the rates and explain which referrals qualify."
)

COPY = {
    'initial': (
        'A student referral partnership with TradeIntel AI',
        "Hello,\n\nI'm Jaydeep from TradeIntel AI. We help students make sense of Indian "
        "market data through a dashboard and an AI learning assistant. For example, "
        "students can ask why an index rose even when most stocks fell, then explore "
        "market breadth on the dashboard.\n\n" + PARTNER_OFFER +
        "\n\nWould you like the commission details and a short demo you can share with your students?"
    ),
    'followup': (
        'Would you like the student referral terms?',
        "Hello,\n\nI'm following up once about TradeIntel AI. Your students can use our "
        "AI assistant to revisit a lesson, ask follow-up questions and work through "
        "market examples at their own pace.\n\n" + PARTNER_OFFER +
        "\n\nShould I send the partner terms and a sample lesson? If this isn't relevant, I'll leave it here."
    ),
    'welcome': (
        'Learn to read the Indian market, one question at a time',
        "Hello,\n\nThanks for opting in to TradeIntel AI updates. You can start with the "
        "basics and build up to intermediate topics by asking our AI learning assistant "
        "questions in your own words.\n\nTry asking, \"What is market breadth?\" Then ask, "
        "\"How can the Nifty rise when most stocks fall?\" Use the dashboard to explore "
        "the numbers alongside the explanation.\n\nWhen a trade moves against you, it can "
        "be hard to think clearly. Pause, review the wider market and revisit your risk "
        "plan. AI explanations can be wrong and trading still carries a risk of loss.\n\n"
        "What would you like to understand better? Reply with a topic and we'll help you get started."
    ),
    'onboarding': (
        'Your first question for the TradeIntel AI assistant',
        "Welcome to TradeIntel AI!\n\nOpen the dashboard and pick an indicator you find "
        "confusing. Ask our AI assistant to explain it in simple language, give an "
        "example and point out what the indicator cannot tell you.\n\nAs you move from "
        "beginner to intermediate topics, try comparing an index move with the number "
        "of stocks rising and falling. On stressful trading days, use that context to "
        "pause and review your assumptions. Check AI answers against the data.\n\n"
        "Which indicator would you like to explore first?"
    ),
    'checkout': (
        'Need help getting started with TradeIntel AI?',
        "Hello,\n\nDid anything get in the way while you were checking out? If you're "
        "still exploring the platform, our AI learning assistant can explain market "
        "terms step by step and help you work through examples alongside the dashboard.\n\n"
        "Reply with a question about the platform or tell us where checkout got stuck. "
        "Please leave out passwords and payment details."
    ),
    'upgrade': (
        'Your TradeIntel AI Gold access is nearing expiry',
        "Hello,\n\nYour Gold access is nearing expiry. You can review the current plans "
        "in your TradeIntel AI account.\n\nFor your next learning session, try asking "
        "the AI assistant to explain an indicator at two levels, first for a beginner "
        "and then with an intermediate example. Compare the explanation with the "
        "dashboard and check where the indicator can be misleading.\n\n"
        "Would you like help understanding your access options?"
    )
}
SIGNATURE = '\n\nJaydeep Vaishya\nTradeIntel AI\nsupport@tradeintelai.in'


def template(purpose):
    subject, body = COPY[purpose]
    return subject, body + SIGNATURE


def read(c,key,default):
    row=c.execute('SELECT value FROM meta WHERE key=?',(key,)).fetchone()
    return json.loads(row['value']) if row else default


def write(c,key,value):
    c.execute('INSERT INTO meta VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',
              (key,json.dumps(value)))


def settings(c):
    return read(c,'campaign',dict(enabled=False,b2b=110,b2c=110))


def midnight(a):
    return datetime.now(a.IST).replace(hour=0,minute=0,second=0,microsecond=0).astimezone(timezone.utc).isoformat(timespec='seconds')


def counts(a,c):
    out={k:dict(sent=0,reserved=0) for k in ('b2b','b2c')}
    for r in c.execute("""SELECT l.kind,d.status,count(*) AS n FROM drafts d JOIN leads l ON l.id=d.lead_id
            WHERE d.sent_at>=? AND d.status IN ('sending','uncertain','sent') GROUP BY l.kind,d.status""",(midnight(a),)):
        out[r['kind']]['reserved']+=r['n']
        if r['status']=='sent':
            out[r['kind']]['sent']=r['n']
    return out


def check_limit(a,c,kind):
    config=settings(c)
    used=counts(a,c)
    # Preserve the old manual limit until the operator explicitly sets campaign limits.
    total=config['b2b']+config['b2c'] if read(c,'campaign',None) else min(20,int(a.setting('DAILY_SEND_LIMIT','10')))
    if used[kind]['reserved']>=config[kind] or sum(v['reserved'] for v in used.values())>=total:
        raise ValueError('Daily limit reached')


def audience(a,c):
    leads=c.execute("""SELECT * FROM leads WHERE verified=1 AND eligible=1 AND notes!=''
        AND stage IN ('new','contacted') AND email!='' AND NOT EXISTS
        (SELECT 1 FROM suppress WHERE suppress.email=leads.email)
        ORDER BY score DESC,id""").fetchall()
    history={}
    for d in c.execute('SELECT lead_id,purpose,status,sent_at FROM drafts'):
        history.setdefault(d['lead_id'],{})[d['purpose']]=d
    events={}
    for e in c.execute('SELECT lead_id,event FROM events'):
        events.setdefault(e['lead_id'],set()).add(e['event'])
    now=datetime.now(timezone.utc)
    for lead in leads:
        i=lead['id']
        addr=lead['email'].lower()
        domain=addr.split('@')[-1]
        if not a.valid_email(addr) or domain in ('example.com','example.org','example.net','tradeintelai.in') or domain.endswith(('.test','.invalid','.example')):
            continue
        prior=history.get(i,{})
        if any(d['status'] in ('pending','approved','sending','uncertain') for d in prior.values()):
            continue
        if any(d['sent_at'] and d['sent_at']>=midnight(a) for d in prior.values()):
            continue
        if lead['kind']=='b2b':
            first=prior.get('initial')
            if lead['stage']=='new':
                purpose='initial'
            elif first and first['status']=='sent' and now-datetime.fromisoformat(first['sent_at'])>=timedelta(days=max(3,int(a.setting('FOLLOWUP_DAYS','5')))):
                purpose='followup'
            else:
                continue
        else:
            ev=events.get(i,set())
            if 'subscription_purchased' in ev:
                continue
            if 'gold_expiring' in ev:
                purpose='upgrade'
            elif 'gold_purchased' in ev:
                continue
            elif 'checkout_abandoned' in ev:
                purpose='checkout'
            elif not prior or set(prior)=={'welcome'} or set(prior)=={'onboarding'}:
                purpose='onboarding' if 'registered' in ev else 'welcome'
                if prior and purpose not in prior:
                    continue
            else:
                continue
        if purpose not in prior or prior[purpose]['status']=='queued':
            yield i,lead['kind'],purpose


def summary(a,c):
    config=settings(c)
    progress=counts(a,c)
    for item in progress.values():
        item['ready']=0
    for _,kind,_ in audience(a,c):
        progress[kind]['ready']+=1
    return dict(config=config,progress=progress,last=read(c,'delivery_last',{}),
                templates={p:dict(subject=template(p)[0],body=template(p)[1]+a.FOOTER) for p in COPY})


def dispatch(a):
    if a.setting('LIVE_SEND').lower()!='true' or a.setting('CRON_PAUSED').lower()=='true':
        return {'status':'paused'}
    now=datetime.now(timezone.utc)
    with a.db() as c:
        c.execute("INSERT INTO meta VALUES('delivery_lock','null') ON CONFLICT(key) DO UPDATE SET value=meta.value")
        if not settings(c)['enabled']:
            return {'status':'paused'}
        until=read(c,'delivery_lock',None)
        if until and datetime.fromisoformat(until)>now:
            return {'status':'busy'}
        write(c,'delivery_lock',(now+timedelta(minutes=6)).isoformat())
    report=dict(status='finished',sent=0,started=a.now())
    token=a.daily.deadline.set(time.monotonic()+180)
    try:
        with a.db() as c:
            ready=list(audience(a,c))
            expand=settings(c).get('expand',False)
        if ready:
            a.sync_inbox()
            with a.db() as c:
                ready=list(audience(a,c))
                used=counts(a,c)
                cfg=settings(c)
            groups=[[r for r in ready if r[1]==k][:max(0,cfg[k]-used[k]['reserved'])] for k in ('b2b','b2c')]
            for index in range(12):
                for group in groups:
                    if index>=len(group):
                        continue
                    a.daily.check_budget()
                    i,kind,purpose=group[index]
                    subject,body=template(purpose)
                    with a.db() as c:
                        if not settings(c)['enabled']:
                            report['status']='paused'
                            return report
                        c.execute("INSERT INTO drafts(lead_id,purpose,subject,body,status,created) VALUES(?,?,?,?,'queued',?) ON CONFLICT DO NOTHING",
                                  (i,purpose,subject,body,a.now()))
                        d=c.execute('SELECT id,status FROM drafts WHERE lead_id=? AND purpose=?',(i,purpose)).fetchone()
                    if d['status']=='queued':
                        a.send(d['id'],automatic=True)
                        report['sent']+=1
        if expand:
            a.daily.check_budget()
            cities=('Mumbai','Delhi','Bengaluru','Chennai','Hyderabad','Pune','Ahmedabad','Kolkata','Jaipur','Indore','Surat','Kochi','Lucknow','Chandigarh')
            slot=int(time.time()//1200)
            q=a.QUERIES[(slot//len(cities))%len(a.QUERIES)]+' '+cities[slot%len(cities)]
            report['new_leads']=sum(r['new'] for r in a.discover(q,10))
            report['suggestions']=a.daily.contacts(a,5)
    except Exception as exc:
        report['status']='stopped'
        report['reason']=str(exc) if isinstance(exc,ValueError) and type(exc) is ValueError else type(exc).__name__
    finally:
        a.daily.deadline.reset(token)
        with a.db() as c:
            write(c,'delivery_last',report)
            write(c,'delivery_lock',None)
    return report
