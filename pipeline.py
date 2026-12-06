"""Shared discovery budget, rotating markets and measurable outcomes."""
from datetime import datetime,timedelta,timezone
import re
import campaigns
import qualification

# Start with the four audiences that produced leads in the supplied campaign report.
# Keep exploration slots and let recorded conversions earn additional searches.
CORE=['Market educators','Investment educators','Financial educators','College finance and investment clubs']
EXPLORE=['Trading communities','Mutual fund distributors','Prop trading desks','Fintech and small brokers']
ROTATION=[0,1,2,3,4,0,1,5,2,3,6,0,1,7,None]
CITIES='Mumbai Delhi Bengaluru Chennai Hyderabad Pune Ahmedabad Kolkata Jaipur Indore Surat Kochi Lucknow Chandigarh India'.split()
TERMS=['"partnership enquiries"','"for collaborations"','"partnership inquiries"','"partnership proposals"']
SKIP=('facebook.com','instagram.com','linkedin.com','youtube.com','reddit.com','x.com','justdial.com','tradeintelai.in')


def lock(c,key):
    c.execute("INSERT INTO meta VALUES(?,'null') ON CONFLICT(key) DO UPDATE SET value=meta.value",(key,))


def budget(a,c):
    day=datetime.now(a.IST).date().isoformat()
    return {name:dict(key='search:'+period,used=campaigns.read(c,'search:'+period,0),
                      limit=max(0,int(a.setting(env,default))))
            for name,period,env,default in [('day',day,'BRAVE_DAILY_LIMIT','19'),
                                             ('month',day[:7],'BRAVE_MONTHLY_LIMIT','500')]}


def reserve(a):
    with a.db() as c:
        lock(c,'search_lock')
        limits=budget(a,c)
        if any(v['used']>=v['limit'] for v in limits.values()):
            return False
        for v in limits.values():
            campaigns.write(c,v['key'],v['used']+1)
    return True


def next_query(a,hourly=False):
    now=datetime.now(a.IST)
    with a.db() as c:
        lock(c,'query_lock')
        if hourly:
            key=now.strftime('%Y-%m-%dT%H')
            if campaigns.read(c,'research_hour','')==key:
                return None
            campaigns.write(c,'research_hour',key)
        n=campaigns.read(c,'market_cursor',0)
        campaigns.write(c,'market_cursor',n+1)
        cycle,slot=divmod(n,len(ROTATION))
        index=ROTATION[slot]
        names=CORE+EXPLORE
        if index is None:
            groups=insights(a,c)['groups']
            def value(name):
                g=groups[name]
                return (5*g['customers']+2*g['demos']+0.1*g['replies'])/(10+g['leads'])
            winner=max(names,key=value)
            index=names.index(winner) if value(winner) else cycle%4
    group=names[index]
    phrase=campaigns.PITCH[group][0]
    city=CITIES[(slot+cycle)%len(CITIES)]
    # Alternate national and local business searches without requiring any offer.
    focus=['contact us','business enquiries','official website','contact email'][(slot+cycle)%4]
    return group,' '.join(dict.fromkeys([phrase,focus]+([city] if n%2 else [])+['India']))


def discover(a,hourly=False):
    query=next_query(a,hourly)
    if not query:
        return 0
    group,q=query
    return collect(a,group,a.search(q,12))


def collect(a,group,items):
    if group not in campaigns.PITCH:
        raise ValueError('Unknown audience')
    with a.db() as c:
        known={a.daily.domain(r['source']):r['id'] for r in c.execute("SELECT id,source FROM leads WHERE kind='b2b'")}
    added=0
    for item in items:
        url=item.get('url','')
        if not qualification.source_allowed(url) or len(url)>1000:
            continue
        host=a.daily.domain(url)
        if host in known:
            # Deduplicate businesses without discarding a newly found invitation page.
            if url.startswith('https://') and re.search('contact|enquir|reach-us|partner|collaborat|alliance',url+' '+item.get('title',''),re.I):
                with a.db() as c:
                    key='fit:'+str(known[host])
                    profile=campaigns.read(c,key,{})
                    hints=profile.get('hints',[])
                    if url not in hints+profile.get('pages',[]) and len(hints)<3:
                        campaigns.write(c,key,dict(profile,hints=hints+[url],revisit=True))
            continue
        if any(host==x or host.endswith('.'+x) for x in SKIP):
            continue
        name=re.sub('<[^>]*>','',item.get('title','')).strip()[:180]
        if not name:
            continue
        notes=re.sub('<[^>]*>','',item.get('description',''))[:1800]
        fit=qualification.assess(name+' '+notes,url)
        if fit['verdict']!='Likely fit':
            # Contact pages often omit course information. Check the official
            # homepage before rejecting a page that invites partnerships.
            if not re.search(r'\b(?:contact|enquiries|partner with us|partnerships?|collaborations?)\b',name+' '+notes+' '+url,re.I):
                continue
            fit['verdict']='Check official website'
        try:
            i,new=a.add_lead(a.LeadIn(name=name,source=url,notes=notes))
        except (ValueError,a.sqlite3.IntegrityError):
            continue
        known[host]=i
        if new:
            with a.db() as c:
                campaigns.write(c,'segment:'+str(i),group)
                campaigns.write(c,'fit:'+str(i),dict(fit,source=url,checked_site=False))
            added+=1
    return added


SIGNALS=[
    ('Student club',r'\b(?:student.run|finance club|investment club)\b'),
    ('Workshop',r'\b(?:workshops?|webinars?)\b'),
    ('Course',r'\b(?:curriculum|courses?|classes)\b'),
    ('Investor education',r'\binvestor (?:awareness|education)\b'),
]


def examine(a,row):
    """Collect first-party evidence. A public mailbox alone is a suggestion."""
    from urllib.parse import urlsplit
    source=row['source']
    host=a.daily.domain(source)
    if not qualification.source_allowed(source):
        return False
    root='https://'+urlsplit(source).netloc+'/'
    url=source if source.startswith('https://') else root
    pages={}
    with a.db() as c:
        previous=campaigns.read(c,'fit:'+str(row['id']),{})
    links=list(previous.get('hints',[]))
    errors=(OSError,ValueError,a.autonomy.urllib3.exceptions.HTTPError)
    for target in dict.fromkeys([url,root]):
        a.daily.check_budget()
        try:
            text,more=a.autonomy.document(target)
            if text.strip():
                pages[target]=text
            links.extend(more)
        except errors:
            continue
    targets=sorted(dict.fromkeys(links),key=lambda x:0 if re.search('contact|enquir|reach-us',x,re.I) else 1)
    for target in targets[:3]:
        if target in pages or a.daily.domain(target)!=host or not qualification.source_allowed(target):
            continue
        a.daily.check_budget()
        try:
            text=a.autonomy.page(target)
            if text.strip():
                pages[target]=text
        except errors:
            continue
    combined='\n'.join(pages.values())
    fit=qualification.assess(combined,url)
    signals=[label for label,pattern in SIGNALS if re.search(pattern,combined,re.I)]
    observation=dict(parser_version=3,checked=a.now(),pages=list(pages),signals=signals)
    address=found=''
    matched=False
    blocked=a.autonomy.BLOCK.search(combined)
    candidates=[]
    for target,text in pages.items():
        if blocked:
            break
        if not address:
            address,found=a.daily.candidate(host,[dict(url=target,description=text)])
        candidate=a.autonomy.business_contact(a,host,text,combined,target)
        if candidate:
            candidates.append((candidate,target))
    if candidates:
        candidate,target=min(candidates)
        evidence=max(pages,key=lambda u:qualification.assess(pages[u],u)['score'])
        matched=a.autonomy.qualify(a,row['id'],source,target,text=pages[target],
                                  audience_text=combined,audience_url=evidence)
    if matched: reason='Published business mailbox'
    elif candidates: reason='Existing business, suppressed address or contact already handled'
    elif blocked: reason='Outreach restriction found'
    elif not pages: reason='Website unavailable'
    elif fit['verdict']!='Likely fit': reason='Audience fit unconfirmed'
    elif address: reason='Mailbox unsuitable for sales outreach'
    else: reason='No suitable public business mailbox found'
    observation['reason']=reason
    with a.db() as c:
        i=row['id']
        key='fit:'+str(i)
        existing=campaigns.read(c,key,{})
        if matched or a.get_lead(c,i)['eligible']:
            fit=existing
        else:
            fit.update(source=url,checked_site=bool(pages))
            if not pages:
                fit['verdict']='Site unavailable'
        hints=existing.get('hints',[])
        campaigns.write(c,key,{**fit,**observation,'hints':hints,'revisit':hints!=previous.get('hints',[])})
        if address and c.execute('SELECT 1 FROM suppress WHERE email=?',(address,)).fetchone():
            address=found=''
        c.execute("""INSERT INTO research VALUES(?,?,?,?) ON CONFLICT(lead) DO UPDATE SET
            address=excluded.address,url=excluded.url,checked=excluded.checked""",
            (i,address,found,a.now()))
    return matched


def inspect_sites(a,limit=4,progress=None):
    now=datetime.now(timezone.utc)
    cutoff=(now-timedelta(days=14)).isoformat()
    retry=(now-timedelta(days=1)).isoformat()
    with a.db() as c:
        rows=c.execute("""SELECT l.id,l.source,r.checked,m.value FROM leads l
            LEFT JOIN research r ON l.id=r.lead
            LEFT JOIN meta m ON m.key='fit:' || CAST(l.id AS TEXT)
            WHERE l.kind='b2b' AND l.email='' AND l.stage='new'
            ORDER BY l.score DESC,l.id DESC""").fetchall()
    todo=[]
    for row in rows:
        if not qualification.source_allowed(row['source']):
            continue
        fit=a.json.loads(row['value'] or '{}')
        due=retry if fit.get('reason')=='Website unavailable' else cutoff
        retry_label=fit.get('parser_version',1)<3 and fit.get('verdict')=='Likely fit'
        if not retry_label and not fit.get('revisit') and fit.get('checked','')>=due:
            continue
        priority=(bool(fit.get('revisit')),fit.get('verdict') in ('Likely fit','Check official website'),bool(re.search('partner|collaborat',row['source'],re.I)),not fit.get('checked'))
        todo.append((priority,row))
    count=0
    for _,row in sorted(todo,key=lambda x:x[0],reverse=True)[:limit]:
        count+=int(examine(a,row))
        if progress is not None:
            progress.update(checked=progress['checked']+1,qualified=count)
    return count


def scan(a,seconds=95,limit=12):
    """Resume across invocations without consuming Brave or Groq requests."""
    import time
    token=a.daily.deadline.set(time.monotonic()+seconds)
    result=dict(started=a.now(),status='finished',qualified=0,checked=0)
    try:
        inspect_sites(a,limit,result)
    except TimeoutError:
        result.update(status='time limit')
    finally:
        a.daily.deadline.reset(token)
    with a.db() as c:
        if result['checked']:
            campaigns.write(c,'last_scan',result)
    return result


def replenish(a):
    report={}
    with a.db() as c:
        available=all(v['used']<v['limit'] for v in budget(a,c).values())
    try:
        if available and a.setting('BRAVE_API_KEY'):
            report['new_leads']=discover(a,hourly=True)
    except Exception as e:
        report['search_error']=type(e).__name__
    try:
        report['qualified']=inspect_sites(a,3)
    except Exception as e:
        report['site_error']=type(e).__name__
    return report


def digest(a,c):
    # All persisted timestamps use UTC. Compare half-open India calendar days.
    midnight=datetime.fromisoformat(campaigns.midnight(a))
    days=[]
    for offset in (0,1):
        start=midnight-timedelta(days=offset)
        bounds=(start.isoformat(),(start+timedelta(days=1)).isoformat())
        counts={r['kind']:r['n'] for r in c.execute(
            'SELECT kind,count(*) n FROM leads WHERE created>=? AND created<? GROUP BY kind',bounds)}
        mail=c.execute("""SELECT count(*) n,count(DISTINCT lead_id) people,
            coalesce(sum(CASE WHEN purpose='followup' THEN 1 ELSE 0 END),0) followups
            FROM drafts WHERE status='sent' AND sent_at>=? AND sent_at<?""",bounds).fetchone()
        events={r['event']:dict(r) for r in c.execute("""SELECT event,count(DISTINCT lead_id) n,
            coalesce(sum(amount),0) amount FROM events WHERE created>=? AND created<? GROUP BY event""",bounds)}
        revenue=sum(v['amount']*(-1 if k=='refund' else 1) for k,v in events.items())
        wins=c.execute("""SELECT count(DISTINCT lead_id) n FROM events WHERE created>=? AND created<?
            AND event IN ('subscription_purchased','partner_closed')""",bounds).fetchone()['n']
        days.append(dict(day=start.astimezone(a.IST).date().isoformat(),businesses=counts.get('b2b',0),
                         consumers=counts.get('b2c',0),sent=mail['n'],people=mail['people'],followups=mail['followups'],
                         replies=events.get('reply_received',{}).get('n',0),demos=events.get('demo_booked',{}).get('n',0),
                         wins=wins,revenue=revenue))
    return days


def insights(a,c):
    segments={int(r['key'].split(':')[1]):a.json.loads(r['value']) for r in
              c.execute('SELECT * FROM meta WHERE key LIKE ?',('segment:%',))}
    sent={r['lead_id'] for r in c.execute("SELECT DISTINCT lead_id FROM drafts WHERE status='sent'")}
    demos={r['lead_id'] for r in c.execute("SELECT lead_id FROM events WHERE event='demo_booked'")}
    replies={r['lead_id'] for r in c.execute("SELECT lead_id FROM events WHERE event='reply_received'")}
    profiles={int(r['key'].split(':')[1]):a.json.loads(r['value']) for r in
              c.execute('SELECT * FROM meta WHERE key LIKE ?',('fit:%',))}
    ready={i for i,_,_ in campaigns.audience(a,c)}
    groups={}
    def empty():
        return dict(leads=0,verified=0,ready=0,sent=0,replies=0,demos=0,customers=0)
    for name in CORE+EXPLORE+['Consumers']:
        groups[name]=empty()
    for channel,name in campaigns.CHANNELS.items():
        groups[name]['signups']=campaigns.read(c,'signups:'+channel,0)
    fit_by_lead={}
    attention=[]
    for r in c.execute('SELECT id,name,email,kind,stage,source,notes,eligible,verified FROM leads'):
        i=r['id']
        name=segments.get(i,'Consumers' if r['kind']=='b2c' else 'Other businesses')
        g=groups.setdefault(name,empty())
        g['verified']+=int(bool(r['verified'] and r['eligible']))
        g['ready']+=int(i in ready)
        g['leads']+=1
        g['sent']+=int(i in sent)
        g['replies']+=int(i in sent and (i in replies or r['stage']=='replied'))
        g['demos']+=int(i in demos)
        g['customers']+=int(r['stage']=='customer')
        if r['kind']=='b2b':
            profile=profiles.get(i) or qualification.assess(r['name']+' '+r['notes'],r['source'])
            permission='Contact verified' if r['eligible'] and r['verified'] else 'No eligible business mailbox'
            fit_by_lead[i]=dict(profile,permission=permission,segment=name,ready=i in ready)
        if r['stage']=='replied':
            attention.append(dict(name=r['name'],email=r['email'],segment=name,id=i))
    return dict(days=digest(a,c),groups=groups,fit=fit_by_lead,replies=attention,search=budget(a,c),
                afternoon=campaigns.read(c,'afternoon_result',{}),scan=campaigns.read(c,'last_scan',{}),scheduled=campaigns.read(c,'scheduled_result',{}),
                heartbeat=campaigns.read(c,'worker_seen',None))
