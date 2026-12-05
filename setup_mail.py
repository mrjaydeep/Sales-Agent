"""Configure the dedicated mailbox locally after testing both logins. Sends no mail."""
import getpass
import imaplib
import smtplib
import ssl
from dotenv import set_key
from app import ROOT, valid_email, setting


def main():
    default = setting('SMTP_USER')
    address = input(f'TradeIntel mailbox address [{default}]: ').strip() or default
    if not valid_email(address):
        raise SystemExit('Invalid email address')
    smtp = input('SMTP STARTTLS host [smtp.titan.email]: ').strip() or 'smtp.titan.email'
    port = int(input('SMTP port [587]: ') or '587')
    imap = input('IMAP TLS host [imap.titan.email]: ').strip() or 'imap.titan.email'
    password = getpass.getpass('Mailbox app password (hidden): ')
    if not password:
        raise SystemExit('Missing app password')
    tls = ssl.create_default_context()
    with smtplib.SMTP(smtp, port, timeout=30) as client:
        client.starttls(context=tls)
        client.login(address,password)
    with imaplib.IMAP4_SSL(imap,ssl_context=tls,timeout=30) as client:
        client.login(address,password)
        if client.select('INBOX',readonly=True)[0]!='OK':
            raise SystemExit('Inbox unavailable')
    for key,value in dict(LIVE_SEND='false',SMTP_HOST=smtp,SMTP_PORT=str(port),
                          IMAP_HOST=imap,SMTP_USER=address,IMAP_USER=address,
                          SMTP_PASSWORD=password,IMAP_PASSWORD=password).items():
        set_key(str(ROOT/'.env'),key,value)
    print('Both logins passed. Restart TradeIntel to load settings. Delivery remains disabled.')


if __name__=='__main__':
    main()
