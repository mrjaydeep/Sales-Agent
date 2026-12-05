import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import test_app
import campaigns as jobs

a=test_app.app


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        def start(p):
            self.addCleanup(p.stop)
            return p.start()
        start(patch.object(a,'DB',str(Path(tmp.name)/'delivery.db')))
        start(patch.dict(os.environ,LIVE_SEND='true',CRON_PAUSED='false',SMTP_USER='sender@example.org',
                         IMAP_USER='sender@example.org',SMTP_PASSWORD='mock',IMAP_PASSWORD='mock',
                         DATABASE_URL='',POSTGRES_URL='',VERCEL=''))
        self.smtp=start(patch.object(a,'smtp_connection')).return_value.__enter__.return_value
        self.sync=start(patch.object(a,'sync_inbox'))
        a.init()

    def enable(self,b=110,c=110):
        with a.db() as db:
            jobs.write(db,'campaign',dict(enabled=True,b2b=b,b2c=c))

    def lead(self,n,kind='b2b',eligible=True):
        return a.add_lead(a.LeadIn(kind=kind,name='Fixture',email=f'{kind}{n}@fixture.local',
            source=f'https://fixture.local/{kind}/{n}',notes='Synthetic consent',verified=True,eligible=eligible))[0]

    def test_target_and_replay(self):
        self.enable()
        for n in range(111):
            for kind in ('b2b','b2c'):
                self.lead(n,kind)
        for _ in range(11):
            self.assertEqual(jobs.dispatch(a)['status'],'finished')
        recipients=[x.args[0]['To'] for x in self.smtp.send_message.call_args_list]
        self.assertEqual(len(recipients),220)
        self.assertEqual(len(set(map(str,recipients))),220)
        for kind in ('b2b','b2c'):
            self.assertEqual(a.state()['campaign']['progress'][kind]['sent'],110)

    def test_safety(self):
        i=self.lead(1)
        self.assertEqual(jobs.dispatch(a)['status'],'paused')
        self.enable()
        self.lead(2,eligible=False)
        a.draft(self.lead(3))
        self.sync.side_effect=RuntimeError('offline')
        self.assertEqual(jobs.dispatch(a)['status'],'stopped')
        self.sync.side_effect=lambda:a.stage(i,a.StageIn(stage='unsubscribed'))
        jobs.dispatch(a)
        self.smtp.send_message.assert_not_called()

    def test_reply_and_uncertain(self):
        i=self.lead(1)
        self.lead(2)
        self.enable()
        a.stage(i,a.StageIn(stage='replied'))
        self.smtp.send_message.side_effect=OSError('lost connection')
        jobs.dispatch(a)
        jobs.dispatch(a)
        self.smtp.send_message.assert_called_once()
        self.assertEqual(a.state()['drafts'][0]['status'],'uncertain')

    def test_scheduler_auth(self):
        from fastapi.testclient import TestClient
        self.enable()
        self.lead(1)
        client=TestClient(a.app)
        with patch.dict(os.environ,CRON_SECRET='secret',DASHBOARD_TOKEN='dashboard'):
            self.assertEqual(client.post('/api/dispatch').status_code,401)
            self.assertEqual(client.post('/api/dispatch',headers={'Authorization':'Bearer dashboard'}).status_code,401)
            with patch.dict(os.environ,CRON_PAUSED='true'):
                self.assertEqual(client.post('/api/dispatch',headers={'Authorization':'Bearer secret'}).json()['status'],'paused')
        self.smtp.send_message.assert_not_called()
    def test_partner_offer_and_consumer_learning(self):
        for purpose in ('initial','followup'):
            subject,body=jobs.template(purpose)
            self.assertIn('commission for each student',body)
            self.assertIn('qualifies',body)
        for purpose in ('welcome','onboarding','checkout','upgrade'):
            _,body=jobs.template(purpose)
            self.assertIn('assistant',body)
            self.assertNotIn('commission',body)
        for n,example in enumerate(('Students can compare market breadth with an index move.',
                                     'Earn a guaranteed 50% commission!',None)):
            i=self.lead(n)
            with patch.object(a,'ai',return_value=example):
                a.draft(i)
            body=a.state()['drafts'][0]['body']
            self.assertIn(jobs.PARTNER_OFFER,body)
            self.assertNotIn('50%',body)
            self.assertTrue(body.endswith(jobs.SIGNATURE))
            if n==0:
                self.assertIn(example,body)
