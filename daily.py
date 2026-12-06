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
    return a.pipeline.inspect_sites(a,limit)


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
                    contacts=report.get('contacts',0),discovered=sum(v for k,v in report.items() if k.startswith('market ')),errors=report['errors'])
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
