"""Configure the dedicated mailbox locally after testing both logins. Sends no mail."""
import getpass
import imaplib
import ssl
from dotenv import set_key
from app import ROOT, valid_email, setting, smtp_connection


def main():
    default = setting('SMTP_USER')
    address = input(f'TradeIntel mailbox address [{default}]: ').strip() or default
    if not valid_email(address):
        raise SystemExit('Invalid email address')
    smtp = input('SMTP host [smtpout.secureserver.net]: ').strip() or 'smtpout.secureserver.net'
    port = int(input('SMTP port [465]: ') or '465')
    imap = input('IMAP TLS host [imap.secureserver.net]: ').strip() or 'imap.secureserver.net'
    password = getpass.getpass('Mailbox or application password (hidden): ')
    if not password:
        raise SystemExit('Missing app password')
    tls = ssl.create_default_context()
    with smtp_connection(smtp, port) as client:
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
