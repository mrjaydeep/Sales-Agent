"""Daily research in the single dashboard process."""
import time
from contextvars import ContextVar
import qualification
import campaigns
import autonomy
import html
import json
import logging
import re
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

ROLE = re.compile(r'(?<![\w.+-])(?:info|contact|hello|sales|business|partners?|partnerships|enquiry|enquiries|office|admin|collaboration|admissions?)@[a-z0-9.-]+\.[a-z]{2,}\b', re.I)


deadline = ContextVar('deadline',default=None)


def check_budget():
    if deadline.get() is not None and time.monotonic() >= deadline.get():
        raise TimeoutError('Cycle time budget reached')


def domain(url):
    return (urlsplit(url).hostname or '').lower().removeprefix('www.')


def candidate(host, results):
    for item in results:
        url = item.get('url', '')
        if not url.startswith(('https://', 'http://')) or domain(url) != host:
            continue
        text = html.unescape(re.sub('<[^>]*>', '', item.get('description', '')))
        for address in ROLE.findall(text.lower()):
            if address.split('@')[1] == host:
                return address, url
    return '', ''


def contacts(a,limit=12):
    with a.db() as c:
        rows = c.execute("""SELECT l.id,l.source FROM leads l LEFT JOIN research r ON l.id=r.lead
            WHERE l.kind='b2b' AND l.stage='new' AND l.email='' AND
            (r.lead IS NULL OR (r.address='' AND r.checked<?))
            ORDER BY r.checked NULLS FIRST,l.id LIMIT ?""",((datetime.now(timezone.utc)-timedelta(days=14)).isoformat(),limit)).fetchall()
    found = 0
    for row in rows:
        lead, source = row['id'], row['source']
        host = domain(source)
        if not re.fullmatch(r'[a-z0-9.-]+\.[a-z]{2,}',host) or host=='example.com' or not qualification.source_allowed(source):
            continue
        results=a.search(f'site:{host} partnership collaboration enquiries contact email',5)
        address,url=candidate(host,results)
        pages=[x.get('url','') for x in results if domain(x.get('url',''))==host]
        targets = [u for u in dict.fromkeys([url]+pages+[source]) if u]
        for target in targets[:2]:
            check_budget()
            if target and autonomy.qualify(a,lead,source,target):
                with a.db() as c:
                    address=a.get_lead(c,lead)['email']
                url=target
                break
        with a.db() as c:
            if address and c.execute('SELECT 1 FROM suppress WHERE email=?',(address,)).fetchone():
                address,url = '', ''
            c.execute('INSERT INTO research VALUES(?,?,?,?) ON CONFLICT(lead) DO UPDATE SET address=excluded.address,url=excluded.url,checked=excluded.checked',(lead,address,url,a.now()))
        found += bool(address)
    return found


def recheck(a):
    with a.db() as c:
        rows=c.execute("""SELECT l.id,l.source,r.url FROM leads l JOIN research r ON l.id=r.lead
            WHERE l.kind='b2b' AND l.stage='new' AND l.email='' AND r.address!=''
            ORDER BY r.checked LIMIT 5""").fetchall()
    count=0
    for row in rows:
        check_budget()
        count+=autonomy.qualify(a,row['id'],row['source'],row['url'])
        with a.db() as c:
            c.execute('UPDATE research SET checked=? WHERE lead=?',(a.now(),row['id']))
    return count


def save(a, data):
    with a.db() as c:
        campaigns.write(c,'daily',data)
        if data.get('trigger')=='scheduled':
            campaigns.write(c,'scheduled_result',data)


def tick(a, scheduled=False, manual=False):
    t = datetime.now(a.IST)
    day = t.date().isoformat()
    if not (scheduled or manual) and t.strftime('%H:%M') < a.setting('RUN_AT','08:00'):
        return {}
    data = dict(day=day,status='running',started=a.now(),trigger='manual' if manual else 'scheduled')
    # The insert/update locks this row until commit on both databases.
    with a.db() as c:
        c.execute("INSERT INTO meta VALUES('daily','{}') ON CONFLICT(key) DO UPDATE SET value=meta.value")
        last = json.loads(c.execute("SELECT value FROM meta WHERE key='daily'").fetchone()['value'])
        if last.get('status')=='running' and t-datetime.fromisoformat(last['started']) < timedelta(minutes=10):
            return dict(status='already running')
        previous=campaigns.read(c,'scheduled_result',{})
        if not manual and previous.get('day')==day:
            return previous
        c.execute("UPDATE meta SET value=? WHERE key='daily'",(json.dumps(data),))
    limit = deadline.set(time.monotonic()+150 if a.setting('VERCEL') else None)
    try:
        report = a.run_cycle(True)
        data.update(status='partial' if report['errors'] else 'finished',
                    contacts=report.get('contacts',0),errors=report['errors'])
    except Exception as exc:
        data.update(status='failed',errors=[type(exc).__name__])
    finally:
        deadline.reset(limit)
    data.update(ended=a.now())
    save(a,data)
    return data


def loop(a,stop):
    while not stop.is_set():
        try:
            tick(a)
        except Exception:
            logging.exception('Schedule check failed')
        stop.wait(30)


@asynccontextmanager
async def lifespan(server):
    import app as a
    if a.setting('RENDER') and not a.setting('DASHBOARD_TOKEN'):
        raise RuntimeError('Set DASHBOARD_TOKEN before hosting')
    stop = threading.Event()
    if not a.setting('VERCEL') and a.setting('AUTO_RUN').lower()=='true':
        datetime.strptime(a.setting('RUN_AT','08:00'),'%H:%M')
        threading.Thread(target=loop,args=(a,stop),daemon=True).start()
    try:
        yield
    finally:
        stop.set()
