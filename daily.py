"""Daily research in the single dashboard process."""
import html
import json
import logging
import re
import threading
from contextlib import asynccontextmanager
from datetime import datetime
from urllib.parse import urlsplit

ROLE = re.compile(r'(?<![\w.+-])(?:info|contact|hello|sales|business|partners?|partnerships|enquiry|enquiries|office|admin|collaboration|admissions?)@[a-z0-9.-]+\.[a-z]{2,}\b', re.I)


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


def contacts(a):
    with a.db() as c:
        rows = c.execute("""SELECT l.id,l.source FROM leads l LEFT JOIN research r ON l.id=r.lead
            WHERE l.kind='b2b' AND l.stage='new' AND l.email='' AND
            (r.lead IS NULL OR (r.address='' AND julianday('now')-julianday(r.checked)>14))
            ORDER BY r.checked,l.id LIMIT 12""").fetchall()
    found = 0
    for lead, source in rows:
        host = domain(source)
        if not re.fullmatch(r'[a-z0-9.-]+\.[a-z]{2,}',host) or host=='example.com':
            continue
        address,url = candidate(host,a.search(f'site:{host} contact email "@{host}"',5))
        with a.db() as c:
            if address and c.execute('SELECT 1 FROM suppress WHERE email=?',(address,)).fetchone():
                address,url = '', ''
            c.execute('INSERT OR REPLACE INTO research VALUES(?,?,?,?)',(lead,address,url,a.now()))
        found += bool(address)
    return found


def save(a, data):
    with a.db() as c:
        c.execute("INSERT OR REPLACE INTO meta VALUES('daily',?)",(json.dumps(data),))


def tick(a):
    t = datetime.now(a.IST)
    day = t.date().isoformat()
    if t.strftime('%H:%M') < a.setting('RUN_AT','08:00'):
        return
    with a.db() as c:
        row = c.execute("SELECT value FROM meta WHERE key='daily'").fetchone()
    last = json.loads(row[0]) if row else {}
    if last.get('day') == day and last.get('status') in ('finished','partial','failed'):
        return
    data = dict(day=day,status='running',started=a.now())
    save(a,data)
    try:
        report = a.run_cycle(True)
        data.update(status='partial' if report['errors'] else 'finished',
                    contacts=report.get('contacts',0),errors=report['errors'])
    except Exception as exc:
        data.update(status='failed',errors=[type(exc).__name__])
    save(a,dict(data,ended=a.now()))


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
    if a.setting('AUTO_RUN').lower()=='true':
        datetime.strptime(a.setting('RUN_AT','08:00'),'%H:%M')
        threading.Thread(target=loop,args=(a,stop),daemon=True).start()
    try:
        yield
    finally:
        stop.set()
