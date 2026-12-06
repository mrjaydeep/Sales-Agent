"""Public double opt-in. No marketing record exists until the visitor proves mailbox access."""
import hashlib
import hmac
import secrets
import time
from email.message import EmailMessage
from fastapi import HTTPException, Request
from pydantic import BaseModel, Field, StrictBool
import campaigns
import pipeline


class Signup(BaseModel):
    email: str=Field(max_length=254)
    consent: StrictBool
    code: str=Field('',max_length=12)
    via: str=Field('',max_length=80)
    company_url: str=Field('',max_length=200)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def process(a,x:Signup,request:Request):
    if a.setting('VERCEL') and a.setting('VERCEL_ENV')!='production':
        raise HTTPException(403,'Production only')
    secret=a.setting('DASHBOARD_TOKEN')
    if not secret or a.setting('LIVE_SEND').lower()!='true' or a.setting('SIGNUPS_ENABLED','true').lower()!='true':
        raise HTTPException(503,'Email registration is temporarily unavailable.')
    addr=x.email.lower().strip()
    if not x.consent or not addr.isascii() or not a.valid_email(addr) or x.company_url:
        raise HTTPException(400,'Check your email and consent.')
    now=int(time.time())
    key='otp:'+digest(addr.split('+')[0]+'@'+addr.split('@')[1] if '+' in addr else addr)
    client=request.client.host if request.client else 'unknown'
    if a.setting('VERCEL'):
        client=request.headers.get('x-real-ip',client)
    def proof(code):
        return hmac.new(secret.encode(),(addr+'|'+code).encode(),hashlib.sha256).hexdigest()
    generic={'message':'If eligible, check your inbox for a code. It expires in 15 minutes.'}
    with a.db() as c:
        pipeline.lock(c,'signup_lock')
        old=campaigns.read(c,key,{})
        blocked=c.execute('SELECT 1 FROM suppress WHERE email=?',(addr,)).fetchone()
        existing=c.execute('SELECT 1 FROM leads WHERE email=?',(addr,)).fetchone()
        if x.code:
            if blocked or existing or now>=old.get('expires',0) or old.get('tries',0)>=5:
                raise HTTPException(400,'Invalid or expired code.')
            if hmac.compare_digest(old['proof'],proof(x.code)):
                stamp=a.now()
                c.execute("""INSERT INTO leads(kind,name,email,source,notes,verified,eligible,score,created)
                    VALUES('b2c','TradeIntel subscriber',?,'/learn',?,1,1,85,?)""",
                    (addr,'TradeIntel opt-in /learn v1 market lessons and product offers. Email confirmed '+stamp,stamp))
                channel=old.get('via','')
                if channel in campaigns.CHANNELS:
                    metric='signups:'+channel
                    campaigns.write(c,metric,campaigns.read(c,metric,0)+1)
                c.execute('DELETE FROM meta WHERE key=?',(key,))
                return {'message':'Email confirmed. You are subscribed.','confirmed':True}
            old['tries']+=1
            campaigns.write(c,key,old)
            return {'message':'Incorrect code. Check your inbox.'}
        if blocked or existing or old.get('expires',0)>now:
            return generic
        for bucket,limit in [('all',150),('ip:'+digest(client),5),('address:'+key,2)]:
            counter='signup:'+str(now//86400)+':'+bucket
            used=campaigns.read(c,counter,0)
            if used>=limit:
                raise HTTPException(429,'Please try again tomorrow.')
            campaigns.write(c,counter,used+1)
        code=secrets.token_hex(4)
        campaigns.write(c,key,dict(via=x.via if x.via in campaigns.CHANNELS else "",proof=proof(code),expires=now+900,tries=0))
    msg=EmailMessage()
    msg['From']=a.setting('SMTP_USER')
    msg['To']=addr
    msg['Subject']='Confirm your TradeIntel AI email request'
    msg.set_content('Your confirmation code is '+code+'. It expires in 15 minutes. Enter it on the TradeIntel AI signup page to receive market education and product offers. If you did not request this, ignore this email.')
    try:
        with a.smtp_connection() as smtp:
            smtp.login(a.setting('SMTP_USER'),a.setting('SMTP_PASSWORD'))
            smtp.send_message(msg)
    except Exception:
        raise HTTPException(503,'Confirmation mail unavailable. Please try again later.')
    return generic
