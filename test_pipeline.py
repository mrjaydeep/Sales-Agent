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
            self.assertEqual(post(via='market-educators').status_code,200)
            post(via='investment-educators')
            self.smtp.send_message.assert_called_once()
            self.assertEqual(a.state()['leads'],[])
            code=re.search(r'code is ([a-f0-9]{8})',self.smtp.send_message.call_args.args[0].get_content())[1]
            post(code='incorrect')
            self.assertEqual(a.state()['leads'],[])
            self.assertTrue(post(code=code).json()['confirmed'])
            self.assertEqual(post(code=code).status_code,400)
            self.assertEqual(a.state()['campaign']['progress']['b2c']['ready'],1)
            self.assertEqual(a.state()['pipeline']['groups']['Market educators']['signups'],1)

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
        self.assertEqual(fit['permission'],'No eligible business mailbox')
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

    def test_scan_without_paid_services_and_cross_page_restriction(self):
        url='https://school.in/classes'
        i=a.add_lead(a.LeadIn(name='School',source=url))[0]
        with patch.object(a.autonomy,'document',return_value=('Stock market courses. No unsolicited email',['https://school.in/partners'])),patch.object(a.autonomy,'page',return_value='Partner with us partners@school.in'),patch.object(a,'search') as search,patch.object(a,'ai') as ai:
            scan=a.pipeline.scan(a)
            self.assertEqual((scan['checked'],scan['qualified']),(1,0))
            self.assertEqual(a.pipeline.scan(a)['checked'],0)
            self.assertEqual(a.state()['pipeline']['fit'][i]['reason'],'Outreach restriction found')
            search.assert_not_called()
            ai.assert_not_called()
            self.smtp.send_message.assert_not_called()

    def test_afternoon_auth_pause_and_once(self):
        with patch.dict(os.environ,VERCEL_ENV='production',CRON_SECRET='cron',DASHBOARD_TOKEN='dash'),patch.object(a.campaigns,'dispatch',return_value={'status':'finished'}) as send:
            client=TestClient(a.app)
            url='/api/afternoon'
            h={'Authorization':'Bearer cron'}
            self.assertEqual(client.get(url).status_code,401)
            with patch.dict(os.environ,CRON_PAUSED='true'):
                self.assertEqual(client.get(url,headers=h).json()['status'],'paused')
            self.assertEqual(client.get(url,headers=h).status_code,200)
            self.assertEqual(client.get(url,headers=h).json()['status'],'already started')
            send.assert_called_once()

    def test_automatic_reply_does_not_count_as_interest(self):
        self.lead(1)
        self.enable()
        a.campaigns.dispatch(a,research=False)
        with a.db() as c:
            a.handle_header(c,{'From':'b2b1@fixture.local','Auto-Submitted':'auto-replied'})
        self.assertEqual(a.state()['leads'][0]['stage'],'mail_hold')
        self.assertEqual(a.state()['pipeline']['groups']['Other businesses']['replies'],0)
        with a.db() as c:
            a.handle_header(c,{'From':'b2b1@fixture.local','Subject':'Can we meet?'})
        self.assertEqual(a.state()['pipeline']['groups']['Other businesses']['replies'],1)

    def test_delayed_worker_and_bounce(self):
        self.enable()
        self.lead(1)
        with patch.dict(os.environ,VERCEL_ENV='production'),patch.object(a.campaigns,'office_hours',return_value=False):
            self.assertEqual(a.campaigns.dispatch(a,research=False)['sent'],0)
        a.campaigns.dispatch(a,research=False)
        mid=a.state()['drafts'][0]['message_id']
        with a.db() as c:
            a.handle_header(c,{'From':'mailer-daemon@fixture.local','References':mid})
        self.assertEqual(a.state()['leads'][0]['stage'],'mail_hold')

    def test_evidence_drives_message_and_generic_address_stays_held(self):
        host='academy.in'
        text='Stock market workshops\nPartnerships\npartnerships@academy.in'
        self.assertIsNone(a.autonomy.invitation(a,host,text.replace('partnerships@','info@')))
        i=a.add_lead(a.LeadIn(name='School',source='https://academy.in/'))[0]
        with a.db() as c:
            a.campaigns.write(c,'segment:'+str(i),'Market educators')
        with patch.object(a.autonomy,'document',return_value=(text,[])):
            self.assertEqual(a.pipeline.scan(a)['qualified'],1)
        with a.db() as c:
            _,body=a.campaigns.message(c,i,'initial')
        self.assertIn('poll the room',body)
        self.assertIn('/learn?via=market-educators',body)

    def test_old_queue_does_not_block_next_business(self):
        self.enable()
        i=self.lead(1)
        self.lead(2)
        with a.db() as c:
            c.execute("INSERT INTO drafts(lead_id,purpose,subject,body,status,created) VALUES(?,'initial','old','changed','queued',?)",(i,a.now()))
        result=a.campaigns.dispatch(a,research=False)
        self.assertEqual((result['held'],result['sent']),(1,1))
        self.assertEqual(str(self.smtp.send_message.call_args.args[0]['To']),'b2b2@fixture.local')

    def test_new_partnership_page_reopens_existing_company(self):
        source='https://school.in/'
        partner=source+'partnerships'
        i=a.add_lead(a.LeadIn(name='School',source=source))[0]
        with patch.object(a.autonomy,'document',return_value=('Stock market workshops',[])):
            self.assertEqual(a.pipeline.scan(a)['qualified'],0)
            with patch.object(a,'search',return_value=[dict(url=partner,title='Partner with us')]):
                self.assertEqual(a.pipeline.discover(a),0)
            self.assertEqual(a.state()['campaign']['progress']['b2b']['ready'],0)
            with patch.object(a.autonomy,'page',return_value='Partner with us partners@school.in'):
                self.assertEqual(a.pipeline.scan(a)['qualified'],1)
        self.assertEqual(len(a.state()['leads']),1)
        self.assertEqual(a.state()['pipeline']['fit'][i]['invitation'],partner)

    def test_public_invitation_formats(self):
        for text in ('Partnerships & Collaborations: partners@school.in',
                     'For Partnerships & Collaborations\npartners@school.in partners@school.in',
                     'For partnerships, collaborations, or professional inquiries:\n\U0001f4e7 business@school.in'):
            self.assertIsNotNone(a.autonomy.invitation(a,'school.in',text,'Stock market courses'))
        for text in ('Contact us\nbusiness@school.in','Partnerships: info@school.in',
                     'For partnerships\nAdmissions: business@school.in',
                     'Partnerships: partners@other.in','No partnerships: partners@school.in'):
            self.assertIsNone(a.autonomy.invitation(a,'school.in',text,'Stock market courses'))

    def test_contact_only_result_needs_first_party_evidence(self):
        item=dict(url='https://school.in/contact',title='Contact',description='For partnerships')
        self.assertEqual(a.pipeline.collect(a,'Market educators',[item]),1)
        self.assertEqual(a.state()['campaign']['progress']['b2b']['ready'],0)
        def document(url):
            return ('Partnerships: partners@school.in' if url.endswith('contact') else 'Stock market courses',[])
        with patch.object(a.autonomy,'document',side_effect=document):
            self.assertEqual(a.pipeline.scan(a)['qualified'],1)
        self.assertEqual(a.state()['campaign']['progress']['b2b']['ready'],1)

    def test_daily_report_separates_sales_and_email(self):
        self.enable()
        i=self.lead(1)
        a.campaigns.dispatch(a,research=False)
        today,yesterday=a.state()['pipeline']['days']
        self.assertEqual((today['sent'],today['wins'],yesterday['sent']),(1,0,0))
        a.record_event(i,a.EventIn(event='partner_closed',external_id='deal',amount_paise=50000))
        a.record_event(i,a.EventIn(event='refund',external_id='refund',amount_paise=10000))
        today=a.state()['pipeline']['days'][0]
        self.assertEqual((today['wins'],today['revenue']),(1,40000))

    def test_cold_business_to_sales_handoff(self):
        self.enable()
        source='https://academy.in/'
        group='Market educators'
        a.pipeline.collect(a,group,[dict(title='Stock market courses',url=source)])
        with patch.object(a.autonomy,'document',return_value=('Our stock market courses. Contact info@academy.in',[])):
            self.assertEqual(a.pipeline.scan(a)['qualified'],1)
        state=a.state()
        i=state['leads'][0]['id']
        self.assertIsNone(state['pipeline']['fit'][i]['invitation'])
        self.assertEqual(a.campaigns.dispatch(a,research=False)['sent'],1)
        self.assertIn('10-minute call',self.smtp.send_message.call_args.args[0].get_content())
        with a.db() as c:
            a.handle_header(c,{'From':'info@academy.in','Subject':'Please call'})
        state=a.state()
        self.assertEqual(state['pipeline']['replies'][0]['email'],'info@academy.in')
        self.assertEqual(state['campaign']['progress']['b2b']['ready'],0)

    def test_public_business_exclusions_and_priority(self):
        def pick(text):
            return a.autonomy.business_contact(a,'academy.in',text,'Stock market training courses','https://academy.in/')
        for text in ('info@other.in','personal@academy.in','support@academy.in',
                     'No unsolicited pitches. info@academy.in','Privacy complaints info@academy.in'):
            self.assertIsNone(pick(text))
        self.assertEqual(pick('info@academy.in sales@academy.in')[1],'sales@academy.in')
