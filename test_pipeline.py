import os
import re
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
import test_campaigns

a=test_campaigns.a


class PipelineTests(unittest.TestCase):
    setUp=test_campaigns.DeliveryTests.setUp
    enable=test_campaigns.DeliveryTests.enable
    lead=test_campaigns.DeliveryTests.lead

    def test_verified_signup(self):
        with patch.dict(os.environ,DASHBOARD_TOKEN='private',SIGNUPS_ENABLED='true'):
            client=TestClient(a.app)
            self.assertEqual(client.get('/learn').status_code,200)
            def post(**kw):
                return client.post('/api/signup',json=dict({'email':'reader@fixture.local','consent':True},**kw))
            self.assertEqual(post(consent=False).status_code,400)
            self.assertEqual(post().status_code,200)
            post()
            self.smtp.send_message.assert_called_once()
            self.assertEqual(a.state()['leads'],[])
            code=re.search(r'code is ([a-f0-9]{8})',self.smtp.send_message.call_args.args[0].get_content())[1]
            post(code='incorrect')
            self.assertEqual(a.state()['leads'],[])
            self.assertTrue(post(code=code).json()['confirmed'])
            self.assertEqual(post(code=code).status_code,400)
            self.assertEqual(a.state()['campaign']['progress']['b2c']['ready'],1)

    def test_shared_budget(self):
        with patch.dict(os.environ,BRAVE_API_KEY='fixture',BRAVE_DAILY_LIMIT='2',BRAVE_MONTHLY_LIMIT='1'),patch.object(a.requests,'get',side_effect=RuntimeError) as get:
            with self.assertRaises(RuntimeError):a.search('one')
            with self.assertRaises(ValueError):a.search('two')
            get.assert_called_once()

    def test_rotation_and_duplicate_domains(self):
        results=[dict(url='https://school.in/'+path,title='Stock market education academy') for path in ('about','contact')]
        with patch.object(a,'search',return_value=results) as search:
            self.assertEqual(a.pipeline.discover(a),1)
            self.assertEqual(a.pipeline.discover(a),0)
            self.assertNotEqual(search.call_args_list[0],search.call_args_list[1])
        self.assertEqual(a.state()['pipeline']['groups']['Market educators']['leads'],1)

    def test_research_before_delivery(self):
        self.enable()
        self.lead(1)
        order=[]
        self.sync.side_effect=lambda:order.append('inbox')
        with patch.object(a.pipeline,'replenish',side_effect=lambda a:order.append('research') or {}):
            a.campaigns.dispatch(a)
        self.assertEqual(order,['research','inbox'])
        self.smtp.send_message.assert_called_once()

    def test_demo_stops_followups(self):
        i=self.lead(1)
        a.record_event(i,a.EventIn(event='demo_booked',external_id='demo-1'))
        self.assertEqual(a.state()['campaign']['progress']['b2b']['ready'],0)
        self.assertEqual(a.state()['pipeline']['groups']['Other businesses']['demos'],1)

    def test_morning_fallback_once(self):
        self.enable()
        with patch.dict(os.environ,VERCEL_ENV='production',CRON_SECRET='cron',DASHBOARD_TOKEN='dash',BRAVE_API_KEY='test'),patch.object(a.daily,'tick',return_value={'status':'finished'}),patch.object(a.campaigns,'dispatch',return_value={'sent':0}) as send,patch.object(a,'setting',wraps=a.setting) as cfg:
            original=cfg._mock_wraps
            cfg.side_effect=lambda k,*args: 'present' if k=='POSTGRES_URL' else original(k,*args)
            import contextlib
            real=a.db
            @contextlib.contextmanager
            def local():
                with patch.object(a,'setting',original),real() as c:
                    yield c
            with patch.object(a,'db',local):
                a.cron('Bearer cron')
                a.cron('Bearer cron')
            send.assert_called_once()
    def test_diagnostic_never_dispatches(self):
        client=TestClient(a.app)
        with patch.dict(os.environ,CRON_SECRET='secret',DASHBOARD_TOKEN='dash'),patch.object(a.campaigns,'dispatch') as dispatch:
            r=client.post('/api/dispatch?check_only=true',headers={'Authorization':'Bearer secret'})
            self.assertEqual(r.json()['delivery_attempted'],False)
            dispatch.assert_not_called()

    def test_opt_out_blocks_signup_mail(self):
        with a.db() as c:
            a.stop_contact(c,'reader@fixture.local','withdrawn')
        with patch.dict(os.environ,DASHBOARD_TOKEN='private',SIGNUPS_ENABLED='true'):
            TestClient(a.app).post('/api/signup',json={'email':'reader@fixture.local','consent':True})
        self.smtp.send_message.assert_not_called()

    def test_research_filters_observed_false_positives(self):
        results=[
            dict(url='https://blog.google/gemini',title='Gemini adds finance skills'),
            dict(url='https://school.in/report.pdf',title='Investing courses'),
            dict(url='https://university.in/notices',title='Financial assistance for research proposals'),
            dict(url='https://academy.in/courses',title='Stock market academy',description='Our courses teach investing'),
        ]
        with patch.object(a,'search',return_value=results):
            self.assertEqual(a.pipeline.discover(a),1)
        state=a.state()
        lead=state['leads'][0]
        fit=state['pipeline']['fit'][lead['id']]
        self.assertEqual(fit['verdict'],'Likely fit')
        self.assertEqual(fit['permission'],'No verified invitation')
        self.assertFalse(lead['eligible'])

    def test_enrichment_links_two_official_pages(self):
        source='https://academy.in/courses'
        partner='https://academy.in/partnerships'
        lead=a.add_lead(a.LeadIn(name='Trading academy',source=source))[0]
        with patch.object(a.autonomy,'document',return_value=('Our stock market courses', [partner])),patch.object(a.autonomy,'page',return_value='Partnership enquiries\npartnerships@academy.in'):
            self.assertEqual(a.pipeline.inspect_sites(a),1)
        fit=a.state()['pipeline']['fit'][lead]
        self.assertEqual(fit['invitation'],partner)
        self.assertEqual(fit['source'],source)
        self.assertEqual(fit['permission'],'Contact verified')

    def test_campaign_rotation_and_delivery(self):
        groups=[a.pipeline.next_query(a)[0] for _ in range(15)]
        self.assertEqual(set(groups),set(a.campaigns.PITCH))
        self.assertGreater(groups.count('Market educators'),groups.count('Trading communities'))
        self.enable()
        i=self.lead(1)
        group='College finance and investment clubs'
        with a.db() as c:
            a.campaigns.write(c,'segment:'+str(i),group)
        self.assertEqual(a.state()['pipeline']['groups'][group]['ready'],1)
        self.assertEqual(a.campaigns.dispatch(a,research=False)['sent'],1)
        msg=self.smtp.send_message.call_args.args[0]
        self.assertIn('club meeting',str(msg['Subject']))
        self.assertIn('commission',msg.get_content())
        self.assertEqual(a.state()['pipeline']['groups'][group]['ready'],0)

    def test_linked_partnership_mailbox(self):
        parser=a.autonomy.Visible()
        parser.feed('<p>Investing courses</p><p>Partner with us <a href="mailto:partners@academy.in?subject=Hello">partners@academy.in</a></p>')
        text=''.join(parser.parts)
        self.assertEqual(a.autonomy.invitation(a,'academy.in',text)[0],'partners@academy.in')
        self.assertIsNone(a.autonomy.invitation(a,'other.in',text))
        self.assertIsNone(a.autonomy.invitation(a,'academy.in',text.replace('Partner with us','Contact us')))
