import os
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
import test_campaigns

a=test_campaigns.a


class AutonomyTests(unittest.TestCase):
    setUp=test_campaigns.DeliveryTests.setUp
    enable=test_campaigns.DeliveryTests.enable

    def test_qualification_to_delivery(self):
        self.enable()
        url='https://academy.in/partners'
        i=a.add_lead(a.LeadIn(name='Academy',source=url))[0]
        evidence='Trading academy courses\nFor partnership enquiries email partnerships@academy.in'
        with patch.object(a,'search',return_value=[dict(url=url)]),patch.object(a.autonomy,'document',return_value=(evidence,[])):
            a.daily.contacts(a)
        self.assertEqual(a.state()['campaign']['progress']['b2b']['ready'],1)
        self.assertIn(url,a.state()['leads'][0]['notes'])
        a.campaigns.dispatch(a)
        self.smtp.send_message.assert_called_once()

    def test_skip_weak_evidence(self):
        for text in ('Trading academy. Email info@academy.in',
                     'Facility services. For partnership enquiries email info@academy.in',
                     'Trading academy. For partnership enquiries email info@other.in',
                     'Trading academy. No partnership enquiries. Email info@academy.in'):
            self.assertIsNone(a.autonomy.invitation(a,'academy.in',text))
        self.assertEqual(a.autonomy.page('https://127.0.0.1/private'),'')

    def test_groq_caps(self):
        with patch.dict(os.environ,GROQ_API_KEY='mock',GROQ_DAILY_LIMIT='2',GROQ_MONTHLY_LIMIT='1',GROQ_BACKGROUND='false'),patch.object(a.requests,'post') as post:
            post.return_value.status_code=429
            token=a.autonomy.background.set(True)
            try:
                self.assertIsNone(a.ai('background'))
                post.assert_not_called()
            finally:
                a.autonomy.background.reset(token)
            self.assertIsNone(a.ai('x'*5000))
            self.assertIsNone(a.ai('again'))
            post.assert_called_once()
            payload=post.call_args.kwargs['json']
            self.assertEqual(payload['max_completion_tokens'],600)
            self.assertEqual(len(payload['messages'][0]['content']),3200)

    def test_consent_and_withdrawal(self):
        client=TestClient(a.app)
        body=dict(email='subscriber@fixture.local',reference='consent-1',opted_in=True,email_verified=True)
        with patch.dict(os.environ,CONSENT_SECRET='fixture'):
            self.assertEqual(client.post('/api/consent',json=body).status_code,401)
            def send(**changes):
                return client.post('/api/consent',json=dict(body,**changes),headers={'Authorization':'Bearer fixture'})
            self.assertEqual(send(email_verified=False).status_code,400)
            self.assertEqual(send().json()['status'],'enrolled')
            self.assertEqual(a.state()['campaign']['progress']['b2c']['ready'],1)
            self.assertEqual(send(opted_in=False).json()['status'],'suppressed')
            self.assertEqual(send().json()['status'],'suppressed')
            self.assertEqual(a.state()['campaign']['progress']['b2c']['ready'],0)
