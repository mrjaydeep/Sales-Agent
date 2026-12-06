"""Evidence-based qualification and shared usage accounting."""
import ipaddress
import re
import socket
from contextvars import ContextVar
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import urlsplit, urljoin, urldefrag
import urllib3
import qualification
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
        self.links=[]

    def handle_starttag(self,tag,attrs):
        if not self.hidden and tag=='a':
            href=dict(attrs).get('href') or ''
            if href.lower().startswith('mailto:'):
                address=href[7:].split('?')[0]
                if re.fullmatch(r'[\w.+-]+@[\w.-]+',address):
                    self.parts.append(' '+address+' ')
            elif re.search('partner|collaborat|contact|work-with|alliances|business-enquir|sponsor|connect-with|reach-us',href,re.I):
                self.links.append(href)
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


def document(url,hops=0):
    # Pin the validated public address while authenticating TLS against the hostname.
    p=urlsplit(url)
    if p.scheme!='https' or p.username is not None or p.port not in (None,443) or not p.hostname:
        return '',[]
    ips=[ipaddress.ip_address(x[4][0]) for x in socket.getaddrinfo(p.hostname,443,type=socket.SOCK_STREAM)]
    if not ips or any(not ip.is_global or ip.is_multicast for ip in ips):
        return '',[]
    with urllib3.HTTPSConnectionPool(str(ips[0]),443,server_hostname=p.hostname,
            assert_hostname=p.hostname,cert_reqs='CERT_REQUIRED') as pool:
        r=pool.urlopen('GET',p.path or '/',headers={'Host':p.hostname,'Accept-Encoding':'identity',
            'User-Agent':'TradeIntelAI/1.0 (+https://www.tradeintelai.in)'},redirect=False,
            retries=False,timeout=5,preload_content=False)
        try:
            if r.status in (301,302,307,308) and hops<2:
                target=urljoin(url,r.headers.get('Location',''))
                dest=urlsplit(target)
                if dest.hostname and dest.hostname.removeprefix('www.')==p.hostname.removeprefix('www.'):
                    return document(target,hops+1)
            if r.status!=200 or 'text/html' not in r.headers.get('Content-Type','').lower():
                return '',[]
            parser=Visible()
            parser.feed(r.read(600000,decode_content=False).decode('utf8','replace'))
            links=[]
            for href in parser.links:
                link=urldefrag(urljoin(url,href))[0]
                dest=urlsplit(link)
                if (dest.scheme=='https' and dest.hostname and dest.hostname.removeprefix('www.')==p.hostname.removeprefix('www.')
                        and not dest.query and link!=url and link not in links):
                    links.append(link)
            links.sort(key=lambda x:'contact' in x.lower())
            return ''.join(parser.parts),links
        finally:
            r.close()


def page(url):
    return document(url)[0]


BLOCK = re.compile(r'no (?:unsolicited|sales|solicitations|partnerships|promotional)|do not (?:contact|email|solicit)|no (?:cold|marketing|commercial|vendor) (?:emails?|calls?|outreach|messages?|offers?|proposals)|do not send (?:sales|marketing|promotional|unsolicited)|not accepting|not (?:open to|interested in) (?:partnerships|collaborations)',re.I)


def labelled_address(value,host):
    # Strip decorative icons and a short email label, never intervening prose.
    value=re.sub(r'^[^\w@.+-]*(?:email(?: us)?[: ]+)?','',value.lower())
    parts=set(value.split())
    if len(parts)==1:
        address=parts.pop()
        if re.fullmatch(r'(?:partners?|partnerships?|collaborations?|business|biz)@[\w.-]+',address) and address.split('@')[1]==host:
            return address
    return None


def invitation(a,host,text,audience_text='',source=None):
    fit=qualification.assess(text+'\n'+audience_text,source or 'https://'+host+'/')
    if fit['verdict']!='Likely fit':
        return None
    if BLOCK.search(text+'\n'+audience_text):
        return None
    lines=[' '.join(line.split()) for line in text.splitlines() if line.strip()]
    for index,line in enumerate(lines):
        if len(line)>350:
            continue
        # Match a dedicated partnership label, optionally followed by the
        # address on the next line. Ignore duplicate mailto and visible text.
        label=re.match(r'^(?:for )?(?:business |educational |strategic )?(?:partnerships?|collaborations?)(?:\s*(?:&|and)\s*(?:partnerships?|collaborations?))?\s*[:\-]?\s*',line,re.I)
        if label:
            tail=line[label.end():] or (lines[index+1] if index+1<len(lines) else '')
            address=labelled_address(tail,host)
            if address and address.split('@')[0] not in ('business','biz'):
                return address,line+' '+address
        if not re.search(r'\b(?:partner|collaborate) with us\b|\b(?:partnerships?|collaborations?)\s+(?:enquiries|inquiries|proposals|requests|opportunities|queries|enquiry|inquiry)\b|'
                         r'\b(?:for|discuss|welcome|explore)\s+(?:business |potential |educational )?(?:partnerships?|collaborations?)\b',line,re.I):
            continue
        if re.search(r'\b(not|never|no|only|closed|unavailable|formerly|except)\b',line,re.I):
            continue
        # Accept a dedicated role mailbox immediately below a heading such as
        # "Partnership enquiries". Generic info addresses still need explicit context.
        next_line=lines[index+1] if index+1<len(lines) else ''
        adjacent=labelled_address(next_line,host)
        if '@' not in line and adjacent:
            return adjacent,line+' '+adjacent
        addresses=list(dict.fromkeys(re.findall(r'[\w.+-]+@[\w.-]+\.[a-z]{2,}',line.lower())))
        if len(addresses)==1 and (a.daily.ROLE.fullmatch(addresses[0]) or addresses[0].startswith('biz@')) and addresses[0].split('@')[1]==host:
            return addresses[0],line
    return None


BUSINESS_ROLES=('partnerships','partners','collaborations','collaboration','business',
                'biz','alliances','sales','contact','hello','enquiries','enquiry','info','office')
RESTRICTED=re.compile(r'\b(?:privacy|grievances?|complaints?|unsubscribe|careers?|hiring|recruitment|refunds?|technical support|admissions only|support only|students only|no pitches)\b',re.I)


def business_contact(a,host,text,audience_text,source):
    """Rank published business mailboxes. Publication does not imply consent."""
    combined=text+'\n'+audience_text
    if BLOCK.search(combined) or qualification.assess(combined,source)['verdict']!='Likely fit':
        return None
    invited=invitation(a,host,text,audience_text,source)
    options=[]
    for raw in text.splitlines():
        line=' '.join(raw.split())
        if not line or RESTRICTED.search(line):
            continue
        for addr in re.findall(r"(?<![\w.+-])[\w.+-]+@[\w.-]+\.[a-z]{2,}\b",line.lower()):
            role,domain=addr.split('@')
            if domain!=host or role not in BUSINESS_ROLES or not a.valid_email(addr):
                continue
            explicit=bool(invited and invited[0]==addr)
            rank=-1 if explicit else BUSINESS_ROLES.index(role)
            options.append((rank,addr,explicit))
    return min(options) if options else None


def qualify(a,i,source,url,text=None,audience_text='',audience_url=''):
    host=a.daily.domain(source)
    if not host or host!=a.daily.domain(url) or not qualification.source_allowed(url):
        return False
    try:
        if audience_text and (not audience_url or a.daily.domain(audience_url)!=host or not qualification.source_allowed(audience_url)):
            return False
        page_text=page(url) if text is None else text
        evidence=business_contact(a,host,page_text,audience_text,url)
    except (OSError,ValueError,urllib3.exceptions.HTTPError):
        return False
    if not evidence:
        return False
    _,addr,explicit=evidence
    notes='Published business mailbox checked '+a.now()+' on '+url+' | '+addr
    notes+=' | Partnership invitation' if explicit else ' | Business introduction, no prior invitation assumed'
    if audience_url and audience_url!=url:
        notes+=' | Learning offer: '+audience_url
    with a.db() as c:
        c.execute("INSERT INTO meta VALUES('qualification_lock','0') ON CONFLICT(key) DO UPDATE SET value=meta.value")
        if c.execute('SELECT 1 FROM suppress WHERE email=?',(addr,)).fetchone():
            return False
        if c.execute("SELECT 1 FROM leads WHERE lower(email) LIKE ?",('%@'+host,)).fetchone():
            return False
        lead=a.get_lead(c,i)
        if lead['source']!=source or not a.valid_email(addr):
            return False
        updated=bool(c.execute("""UPDATE leads SET email=?,notes=?,verified=1,eligible=1,score=?
            WHERE id=? AND kind='b2b' AND stage='new' AND email='' AND verified=0 AND eligible=0""",
            (addr,notes,a.score_lead(lead['name'],notes,'b2b',True,True),i)).rowcount)
        if updated:
            fit=qualification.assess(page_text+'\n'+audience_text,url)
            campaigns.write(c,'fit:'+str(i),dict(fit,source=audience_url or url,contact_page=url,invitation=url if explicit else None,checked_site=True))
        return updated
