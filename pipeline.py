"""Shared discovery budget, rotating markets and measurable outcomes."""
from datetime import datetime,timedelta,timezone
import re
import campaigns
import qualification

MARKETS=[
 ('Academies','stock market training academy'),
 ('College clubs','university finance investment club students'),
 ('Educators','financial literacy educator investing workshops'),
 ('Newsletters','investing newsletter financial education'),
 ('Communities','investor community stock market webinars'),
 ('Podcasts','finance podcast investing education'),
 ('Professional courses','CFA financial markets training institute'),
 ('Workplace learning','employee financial wellness workshops'),
 ('Creators','stock market education YouTube creator'),
 ('Events','investor education conference workshops'),
 ('Learning platforms','online investing courses financial education'),
 ('Women investors','women investing education community')]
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
        # Keep exploring. After each complete rotation give one extra search
        # to a segment with recorded demos or customers, if there is one.
        index=n%(len(MARKETS)+1)
        if index==len(MARKETS):
            groups=insights(a,c)['groups']
            scores=[]
            for name,_ in MARKETS:
                g=groups.get(name,{})
                scores.append((3*g.get('customers',0)+g.get('demos',0))/(10+g.get('leads',0)))
            index=scores.index(max(scores)) if max(scores)>0 else (n//len(MARKETS))%len(MARKETS)
    group,phrase=MARKETS[index]
    round_no=n//(len(MARKETS)+1)
    city=CITIES[(n%len(MARKETS)+round_no)%len(CITIES)]
    term=TERMS[(n+round_no+round_no//len(CITIES))%len(TERMS)]
    # Rotate between finding relevant organisations and finding explicit invitations.
    market='stock market' if group in ('College clubs','Workplace learning') else ''
    focus=term if round_no%2 else 'courses workshops education'
    return group,' '.join(x for x in (phrase,market,focus,city,'India') if x)


def discover(a,hourly=False):
    query=next_query(a,hourly)
    if not query:
        return 0
    group,q=query
    with a.db() as c:
        known={a.daily.domain(r['source']) for r in c.execute("SELECT source FROM leads WHERE kind='b2b'")}
    added=0
    for item in a.search(q,12):
        url=item.get('url','')
        if not qualification.source_allowed(url) or len(url)>1000:
            continue
        host=a.daily.domain(url)
        if host in known or any(host==x or host.endswith('.'+x) for x in SKIP):
            continue
        name=re.sub('<[^>]*>','',item.get('title','')).strip()[:180]
        if not name:
            continue
        notes=re.sub('<[^>]*>','',item.get('description',''))[:1800]
        fit=qualification.assess(name+' '+notes,url)
        if fit['verdict']!='Likely fit':
            continue
        try:
            i,new=a.add_lead(a.LeadIn(name=name,source=url,notes=notes))
        except (ValueError,a.sqlite3.IntegrityError):
            continue
        known.add(host)
        if new:
            with a.db() as c:
                campaigns.write(c,'segment:'+str(i),group)
                campaigns.write(c,'fit:'+str(i),dict(fit,source=url,checked_site=False))
            added+=1
    return added


def inspect_sites(a,limit=4):
    """Inspect existing sources without buying a search per domain."""
    cutoff=(datetime.now(timezone.utc)-timedelta(days=21)).isoformat()
    with a.db() as c:
        rows=c.execute("""SELECT l.id,l.source FROM leads l LEFT JOIN research r ON l.id=r.lead
            WHERE l.kind='b2b' AND l.email='' AND l.stage='new' AND (r.checked IS NULL OR r.checked<?)
            ORDER BY r.checked NULLS FIRST,l.score DESC,l.id DESC LIMIT ?""",(cutoff,limit)).fetchall()
    qualified=0
    for row in rows:
        a.daily.check_budget()
        source=row['source']
        host=a.daily.domain(source)
        if not host or not qualification.source_allowed(source):
            continue
        url=source if source.startswith('https://') else 'https://'+host+'/'
        try:
            text,links=a.autonomy.document(url)
            fit=qualification.assess(text,url)
            fit.update(source=url,checked_site=bool(text))
            matched=a.autonomy.qualify(a,row['id'],source,url,text=text)
            for link in links[:2]:
                if matched:
                    break
                a.daily.check_budget()
                matched=a.autonomy.qualify(a,row['id'],source,link,
                                             audience_text=text, audience_url=url)
        except TimeoutError:
            raise
        except (OSError,ValueError,a.autonomy.urllib3.exceptions.HTTPError):
            matched=False
            fit=dict(score=0,verdict='Site unavailable',evidence=[],source=url,checked_site=False)
        if not fit['checked_site'] and fit['verdict']=='Weak fit':
            fit['verdict']='Site unavailable'
        with a.db() as c:
            if not matched and not c.execute('SELECT eligible FROM leads WHERE id=?',(row['id'],)).fetchone()['eligible']:
                campaigns.write(c,'fit:'+str(row['id']),fit)
            c.execute("INSERT INTO research VALUES(?,'','',?) ON CONFLICT(lead) DO UPDATE SET checked=excluded.checked",
                      (row['id'],a.now()))
        qualified+=int(matched)
    return qualified


def replenish(a):
    report={}
    if not a.setting('BRAVE_API_KEY'):
        return report
    try:
        report['new_leads']=discover(a,hourly=True)
    except Exception as e:
        report['search_error']=type(e).__name__
    try:
        report['qualified']=inspect_sites(a,3)
    except Exception as e:
        report['site_error']=type(e).__name__
    return report


def insights(a,c):
    segments={int(r['key'].split(':')[1]):a.json.loads(r['value']) for r in
              c.execute('SELECT * FROM meta WHERE key LIKE ?',('segment:%',))}
    sent={r['lead_id'] for r in c.execute("SELECT DISTINCT lead_id FROM drafts WHERE status='sent'")}
    demos={r['lead_id'] for r in c.execute("SELECT lead_id FROM events WHERE event='demo_booked'")}
    replies={r['lead_id'] for r in c.execute("SELECT lead_id FROM events WHERE event='reply_received'")}
    profiles={int(r['key'].split(':')[1]):a.json.loads(r['value']) for r in
              c.execute('SELECT * FROM meta WHERE key LIKE ?',('fit:%',))}
    groups={}
    fit_by_lead={}
    attention=[]
    for r in c.execute('SELECT id,name,kind,stage,source,notes,eligible,verified FROM leads'):
        i=r['id']
        name=segments.get(i,'Consumers' if r['kind']=='b2c' else 'Other businesses')
        g=groups.setdefault(name,dict(leads=0,sent=0,replies=0,demos=0,customers=0))
        g['leads']+=1
        g['sent']+=int(i in sent)
        g['replies']+=int(i in replies or r['stage']=='replied')
        g['demos']+=int(i in demos)
        g['customers']+=int(r['stage']=='customer')
        if r['kind']=='b2b':
            profile=profiles.get(i) or qualification.assess(r['name']+' '+r['notes'],r['source'])
            permission='Contact verified' if r['eligible'] and r['verified'] else 'No verified invitation'
            fit_by_lead[i]=dict(profile,permission=permission)
        if r['stage']=='replied':
            attention.append(r['name'])
    return dict(groups=groups,fit=fit_by_lead,replies=attention,search=budget(a,c),
                scheduled=campaigns.read(c,'scheduled_result',{}),
                heartbeat=campaigns.read(c,'worker_seen',None))
