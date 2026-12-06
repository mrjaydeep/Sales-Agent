"""Evidence-based qualification and shared usage accounting."""
import ipaddress
import re
import socket
from contextvars import ContextVar
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import urlsplit
import urllib3
import campaigns

background = ContextVar('background', default=False)


def usage(a,c):
    day=datetime.now(a.IST).date().isoformat()
    return {period:dict(key='groq:'+key,used=campaigns.read(c,'groq:'+key,0),
                        limit=max(0,int(a.setting(env,default))))
            for period,key,env,default in [('month',day[:7],'GROQ_MONTHLY_LIMIT','40'),
                                           ('day',day,'GROQ_DAILY_LIMIT','2')]}


def reserve(a):
    if background.get() and a.setting('GROQ_BACKGROUND','false').lower()!='true':
        return False
    with a.db() as c:
        c.execute("INSERT INTO meta VALUES('groq_lock','0') ON CONFLICT(key) DO UPDATE SET value=meta.value")
        limits=usage(a,c)
        if any(v['used']>=v['limit'] for v in limits.values()):
            return False
        for v in limits.values():
            campaigns.write(c,v['key'],v['used']+1)
    return True


class Visible(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hidden=0
        self.parts=[]

    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','template','noscript'):
            self.hidden+=1
        if tag in ('p','li','br','div','section','footer','tr','h1','h2','h3'):
            self.parts.append('\n')

    def handle_endtag(self,tag):
        if tag in ('script','style','template','noscript'):
            self.hidden=max(0,self.hidden-1)
        if tag in ('p','li','div','section','footer','tr'):
            self.parts.append('\n')

    def handle_data(self,data):
        if not self.hidden:
            self.parts.append(data)


def page(url):
    # Pin the validated public address while authenticating TLS against the hostname.
    p=urlsplit(url)
    if p.scheme!='https' or p.username is not None or p.port not in (None,443) or not p.hostname:
        return ''
    ips=[ipaddress.ip_address(x[4][0]) for x in socket.getaddrinfo(p.hostname,443,type=socket.SOCK_STREAM)]
    if not ips or any(not ip.is_global or ip.is_multicast for ip in ips):
        return ''
    with urllib3.HTTPSConnectionPool(str(ips[0]),443,server_hostname=p.hostname,
            assert_hostname=p.hostname,cert_reqs='CERT_REQUIRED') as pool:
        r=pool.urlopen('GET',p.path or '/',headers={'Host':p.hostname,'Accept-Encoding':'identity',
            'User-Agent':'TradeIntelAI/1.0 (+https://www.tradeintelai.in)'},redirect=False,
            retries=False,timeout=5,preload_content=False)
        try:
            if r.status!=200 or 'text/html' not in r.headers.get('Content-Type','').lower():
                return ''
            parser=Visible()
            parser.feed(r.read(600000,decode_content=False).decode('utf8','replace'))
            return ''.join(parser.parts)
        finally:
            r.close()


def invitation(a,host,text):
    if not re.search(r'\b(stock market|financial markets|trading|investing|equity markets)\b',text,re.I):
        return None
    if not re.search(r'\b(academy|courses?|students?|training|education|learners?)\b',text,re.I):
        return None
    if re.search(r'no (?:unsolicited|sales|solicitations|partnerships|promotional)|do not (?:contact|email|solicit)|not accepting',text,re.I):
        return None
    for line in text.splitlines():
        line=' '.join(line.split())
        if len(line)>350 or not re.search(r'\b(partnerships?|collaborations?)\b',line,re.I):
            continue
        if not re.search(r'\b(?:partnerships?|collaborations?)\s+(?:enquiries|inquiries|proposals|requests|opportunities)\b|'
                         r'\b(?:for|discuss|welcome|explore)\s+(?:business |potential |educational )?(?:partnerships?|collaborations?)\b',line,re.I):
            continue
        if re.search(r'\b(not|never|no|only|closed|unavailable)\b',line,re.I):
            continue
        addresses=re.findall(r'[\w.+-]+@[\w.-]+\.[a-z]{2,}',line.lower())
        if len(addresses)==1 and a.daily.ROLE.fullmatch(addresses[0]) and addresses[0].split('@')[1]==host:
            return addresses[0],line
    return None


def qualify(a,i,source,url):
    host=a.daily.domain(source)
    if not host or host!=a.daily.domain(url) or host=='tradeintelai.in':
        return False
    try:
        evidence=invitation(a,host,page(url))
    except (OSError,ValueError,urllib3.exceptions.HTTPError):
        return False
    if not evidence:
        return False
    addr,line=evidence
    notes='Public partnership invitation checked '+a.now()+' on '+url+' | '+line
    with a.db() as c:
        c.execute("INSERT INTO meta VALUES('qualification_lock','0') ON CONFLICT(key) DO UPDATE SET value=meta.value")
        if c.execute('SELECT 1 FROM suppress WHERE email=?',(addr,)).fetchone():
            return False
        if c.execute("SELECT 1 FROM leads WHERE lower(email) LIKE ?",('%@'+host,)).fetchone():
            return False
        lead=a.get_lead(c,i)
        if lead['source']!=source or not a.valid_email(addr):
            return False
        return bool(c.execute("""UPDATE leads SET email=?,notes=?,verified=1,eligible=1,score=?
            WHERE id=? AND kind='b2b' AND stage='new' AND email='' AND verified=0 AND eligible=0""",
            (addr,notes,a.score_lead(lead['name'],notes,'b2b',True,True),i)).rowcount)
