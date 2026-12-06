import os,tempfile,unittest
from unittest.mock import patch
from pathlib import Path
TMP=tempfile.TemporaryDirectory();os.environ['GROWTH_DB']=str(Path(TMP.name)/'test.db');os.environ['GEMINI_API_KEY']='';os.environ['LIVE_SEND']='false'
os.environ['OLLAMA_API_KEY']=''
os.environ['MODEL_API_KEY']=''
os.environ['GROQ_API_KEY']=''
for key in ('IMAP_USER','IMAP_PASSWORD','SMTP_USER','SMTP_PASSWORD','BRAVE_API_KEY','AUTO_RUN'):
    os.environ[key]=''
for key in ('DATABASE_URL','POSTGRES_URL','VERCEL','VERCEL_ENV','CRON_SECRET','DASHBOARD_TOKEN'):
    os.environ[key]=''
import app

class GrowthTests(unittest.TestCase):
    @patch.dict(os.environ, GROQ_API_KEY='test', GROQ_MODEL='example', MODEL_API_KEY='unused')
    @patch.object(app.requests, 'post')
    def test_groq(self, post):
        post.return_value.json.return_value={'choices':[{'message':{'content':' Draft '}}]}
        self.assertEqual(app.ai('hello'),'Draft')
        self.assertEqual(post.call_args.args[0],'https://api.groq.com/openai/v1/chat/completions')
        self.assertEqual(post.call_args.kwargs['headers']['Authorization'],'Bearer test')
        self.assertEqual(post.call_args.kwargs['json']['model'],'example')
        self.assertFalse(post.call_args.kwargs['allow_redirects'])
    @patch.dict(os.environ, MODEL_API_KEY='test', OLLAMA_API_KEY='unused')
    @patch.object(app.requests, 'post')
    def test_meta(self, post):
        post.return_value.json.return_value={'choices':[{'message':{'content':' Draft '}}]}
        self.assertEqual(app.ai('hello'),'Draft')
        self.assertEqual(post.call_args.args[0],'https://api.meta.ai/v1/chat/completions')
        self.assertFalse(post.call_args.kwargs['allow_redirects'])
        post.return_value.json.return_value={'choices':[]}
        with self.assertRaises(ValueError): app.ai('hello')
    @patch.dict(os.environ, OLLAMA_API_KEY='test', OLLAMA_MODEL='example')
    @patch.object(app.requests, 'post')
    def test_ollama(self, post):
        post.return_value.json.return_value={'message':{'content':' Draft '}}
        self.assertEqual(app.ai('hello'),'Draft')
        self.assertEqual(post.call_args.kwargs['json']['model'],'example')
        self.assertEqual(post.call_args.kwargs['headers']['Authorization'],'Bearer test')
        post.return_value.json.return_value={}
        with self.assertRaises(ValueError): app.ai('hello')
    def lead(self,kind='b2b',addr='test@example.com'):
        return app.add_lead(app.LeadIn(kind=kind,name='India trading academy',email=addr,source='https://example.com/academy' if kind=='b2b' else 'consent-123',notes='Manually reviewed test permission',verified=True,eligible=True))[0]
    def test_01_discovery_dedup(self):
        with patch.object(app,'search',return_value=[{'title':'India finance academy','url':'https://example.org/academy','description':'stock market training'}]):
            self.assertTrue(app.discover('test')[0]['new']);self.assertFalse(app.discover('test')[0]['new'])
        with app.db() as c:
            l=c.execute("SELECT * FROM leads WHERE source='https://example.org/academy'").fetchone();self.assertFalse(app.allowed(c,l))
    def test_02_approval_and_suppression(self):
        i=self.lead(); d=app.draft(i); self.assertEqual(d,app.draft(i));app.approve(d)
        with self.assertRaises(ValueError):app.send(d)
        app.stage(i,app.StageIn(stage='unsubscribed'))
        with app.db() as c:self.assertEqual(c.execute('SELECT status FROM drafts WHERE id=?',(d,)).fetchone()[0],'cancelled')
        with self.assertRaises(ValueError):self.lead()
    def test_03_customer_events(self):
        i=self.lead('b2c','customer@example.com');x=app.EventIn(event='gold_purchased',amount_paise=4900,external_id='pay1');self.assertTrue(app.record_event(i,x));self.assertFalse(app.record_event(i,x));app.record_event(i,app.EventIn(event='gold_expiring',external_id='expire1'));report=app.run_cycle(False);self.assertTrue(report['new_drafts']);self.assertEqual(app.state()['revenue_paise'],4900)
        app.record_event(i,app.EventIn(event='subscription_purchased',amount_paise=49900,external_id='pay2'));self.assertEqual(app.state()['revenue_paise'],54800)
        with app.db() as c:self.assertEqual(c.execute('SELECT stage FROM leads WHERE id=?',(i,)).fetchone()[0],'customer')
    def test_04_followup_not_due(self):
        i=self.lead(addr='follow@example.com')
        with self.assertRaises(ValueError):app.draft(i,'followup')
    def test_05_intent(self):
        with patch.object(app,'search',return_value=[{'title':'What is FII?','url':'https://example.org/discussion','description':'question'}]):
            self.assertEqual(len(app.find_intent('test')),1);self.assertEqual(len(app.find_intent('test')),0)
    def test_06_approval_gate(self):
        i=self.lead(addr='live@example.com');d=app.draft(i)
        with patch.dict(os.environ,{'SMTP_PORT':'587','LIVE_SEND':'true','SMTP_USER':'sender@example.com','SMTP_PASSWORD':'test','IMAP_USER':'sender@example.com'}),patch.object(app,'sync_inbox',return_value=0),patch.object(app.smtplib,'SMTP') as smtp:
            with self.assertRaises(ValueError):app.send(d)
            smtp.assert_not_called();app.approve(d);self.assertTrue(app.send(d));self.assertTrue(smtp.called)
            with self.assertRaises(ValueError):app.send(d)
    def test_vercel_security(self):
        from fastapi.testclient import TestClient
        client=TestClient(app.app)
        with patch.dict(os.environ,VERCEL='1',VERCEL_ENV='production',CRON_SECRET='cron',
                        DASHBOARD_TOKEN='dash',BRAVE_API_KEY='test',GROQ_API_KEY='test',CRON_PAUSED='false'):
            self.assertEqual(client.get('/api/state').status_code,503)
            self.assertEqual(client.get('/api/cron').status_code,401)
            self.assertEqual(client.get('/api/cron',headers={'Authorization':'Bearer dash'}).status_code,401)
            headers={'Authorization':'Bearer cron'}
            with patch.dict(os.environ,DATABASE_URL='fixture'), patch.object(app.daily,'tick',return_value={'status':'already running'}) as tick:
                self.assertEqual(client.get('/api/cron',headers=headers).status_code,200)
                with patch.dict(os.environ,CRON_PAUSED='true'):
                    self.assertEqual(client.get('/api/cron',headers=headers).json()['status'],'paused')
                tick.assert_called_once()
            with patch.dict(os.environ,DASHBOARD_TOKEN=''):
                self.assertEqual(client.get('/api/state').status_code,503)
            with self.assertRaises(RuntimeError):
                with app.db(): pass

    def test_mail_check_never_sends(self):
        from fastapi.testclient import TestClient
        client=TestClient(app.app)
        with patch.dict(os.environ,DASHBOARD_TOKEN='test',SMTP_USER='demo@example.org',
                        SMTP_PORT='465',IMAP_USER='demo@example.org',SMTP_PASSWORD='fake',IMAP_PASSWORD='fake'), patch.object(app.smtplib,'SMTP_SSL') as smtp, patch.object(app.imaplib,'IMAP4_SSL') as imap:
            self.assertEqual(client.post('/api/mail/check').status_code,401)
            inbox=imap.return_value.__enter__.return_value
            inbox.select.return_value=('OK',[])
            response=client.post('/api/mail/check',headers={'Authorization':'Bearer test'})
            self.assertEqual(response.status_code,200)
            check=lambda: client.post('/api/mail/check',headers={'Authorization':'Bearer test'}).json()['detail']
            inbox.login.side_effect=app.imaplib.IMAP4.error('private server response')
            self.assertIn('passwords match',check())
            with patch.dict(os.environ,IMAP_PASSWORD='different'):
                detail=check()
                self.assertIn('passwords differ',detail)
                self.assertNotIn('private server response',detail)
            inbox.login.side_effect=None
            imap.side_effect=TimeoutError()
            self.assertIn('timed out',check())
            inbox.select.assert_called_once_with('INBOX',readonly=True)
            self.assertEqual(smtp.call_args.args[1],465)
            smtp.return_value.__enter__.return_value.starttls.assert_not_called()
            smtp.return_value.__enter__.return_value.send_message.assert_not_called()

    def test_07_http(self):
        from fastapi.testclient import TestClient
        client=TestClient(app.app)
        self.assertEqual(client.get('/').status_code,200)
        with patch.dict(os.environ,{'DASHBOARD_TOKEN':'test-secret'}):
            self.assertEqual(client.get('/api/state').status_code,401);self.assertEqual(client.get('/api/state',headers={'Authorization':'Bearer test-secret'}).status_code,200)
    def test_dashboard_session(self):
        from fastapi.testclient import TestClient
        headers={'X-TradeIntel-Dashboard':'1'}
        with patch.dict(os.environ,DASHBOARD_TOKEN='test-secret'):
            client=TestClient(app.app,base_url='https://testserver')
            self.assertEqual(client.post('/api/session').status_code,401)
            response=client.post('/api/session',headers={'Authorization':'Bearer test-secret'})
            cookie=response.headers['set-cookie']
            self.assertIn('HttpOnly',cookie)
            self.assertIn('Secure',cookie)
            self.assertIn('SameSite=strict',cookie)
            self.assertNotIn('test-secret',cookie)
            self.assertEqual(client.get('/api/state').status_code,401)
            self.assertEqual(client.get('/api/state',headers=headers).status_code,200)
            with patch.dict(os.environ,DASHBOARD_TOKEN='changed'):
                self.assertEqual(client.get('/api/state',headers=headers).status_code,401)
            with patch.object(app.time,'time',return_value=app.time.time()+app.SESSION_SECONDS+1):
                self.assertEqual(client.get('/api/state',headers=headers).status_code,401)
            self.assertEqual(client.post('/api/session/logout',headers=headers).status_code,200)
            self.assertEqual(client.get('/api/state',headers=headers).status_code,401)
if __name__=='__main__':unittest.main()
