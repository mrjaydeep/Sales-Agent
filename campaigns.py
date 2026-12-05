"""Bounded delivery for documented contacts. Only exact campaign templates can auto-send."""
import json
import time
from datetime import datetime, timedelta, timezone

COPY = {
    'initial': ('A short market dashboard demo for your learners',
        'Hello,\n\nI work with TradeIntel AI, a market education platform for India. Could a walkthrough of market breadth and institutional activity be useful for your learners?\n\nI can show your team a classroom example in 15 minutes. Would you like a demo?'),
    'followup': ('Following up on the TradeIntel AI demo',
        'Hello,\n\nWould a short example of how to explain Indian market data using TradeIntel AI be useful to your team? I can send one by email. This is my last follow-up.'),
    'welcome': ('Explore Indian market data with TradeIntel AI',
        'Hello,\n\nThanks for opting in to TradeIntel AI updates. When looking at an index move, try checking how many stocks advanced or declined. That can help you see whether the move was broad or concentrated.\n\nWhich market indicator would you like us to explain next? Reply with your question.'),
    'onboarding': ('Getting started with TradeIntel AI',
        'Welcome to TradeIntel AI. Start with the market dashboard and compare the index move with market breadth. Reply if you would like help finding a particular indicator.'),
    'checkout': ('Need help with checkout?',
        'Did you run into a problem while checking out on TradeIntel AI? Reply with the step that was unclear and we can help. Please keep payment details private.'),
    'upgrade': ('Review your TradeIntel AI access',
        'Your TradeIntel AI Gold access is nearing expiry. You can review the available plans in your account. Reply if you have questions about access.')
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
