"""Optional integration check. Supply an isolated local PostgreSQL test URL."""
import os
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch


@unittest.skipUnless(os.getenv('TEST_POSTGRES_URL'), 'No test PostgreSQL configured')
class PostgresTests(unittest.TestCase):
    def test_migration_and_cron(self):
        import psycopg
        from psycopg import sql
        from fastapi.testclient import TestClient
        import test_app
        from migrate_crm import migrate
        a = test_app.app
        url = os.environ['TEST_POSTGRES_URL']
        schema = 'test_' + uuid.uuid4().hex
        source = Path(test_app.TMP.name)/'migration.db'
        with patch.object(a,'DB',str(source)),patch.dict(os.environ,DATABASE_URL='',POSTGRES_URL='',VERCEL=''):
            a.init()
            i=a.add_lead(a.LeadIn(name='Sample',source='https://school.in'))[0]
            with a.db() as c:
                a.stop_contact(c,'stop@example.org','test')
        with psycopg.connect(url,autocommit=True) as admin:
            admin.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
            try:
                dsn=psycopg.conninfo.make_conninfo(url,options='-csearch_path='+schema)
                with patch.dict(os.environ,DATABASE_URL=dsn,VERCEL='1',VERCEL_ENV='production',
                                DASHBOARD_TOKEN='dash',CRON_SECRET='cron',CRON_PAUSED='false',
                                GROQ_API_KEY='fixture',BRAVE_API_KEY='fixture'):
                    a.init()
                    with a.db() as c:
                        self.assertEqual(migrate(source,c.raw)['suppress'],1)
                    with self.assertRaises(ValueError),a.db() as c:
                        migrate(source,c.raw)
                    self.assertGreater(a.add_lead(a.LeadIn(name='Other',source='https://other.in'))[0],i)
                    result=[dict(url='https://school.in/contact',title='School',description='Stock market courses, info@school.in')]
                    with patch.object(a.autonomy,'document',return_value=('Stock market courses, info@school.in',[])),patch.object(a.autonomy,'page',return_value=''),patch.object(a,'search',return_value=result),patch.object(a,'ai',return_value='Example'):
                        with TestClient(a.app) as client:
                            for _ in range(2):
                                response=client.get('/api/cron',headers={'Authorization':'Bearer cron'})
                                self.assertEqual(response.status_code,200,response.text)
                            state=client.get('/api/state',headers={'Authorization':'Bearer dash'}).json()
                            self.assertEqual(state['suggestions'][str(i)]['address'],'info@school.in')
                            self.assertEqual(len(state['content']),2)
                            self.assertFalse(state['live_send'])
                            self.assertEqual(state['last']['status'],'finished')
                            self.assertEqual(client.get('/api/state').status_code,401)
                            h={'Authorization':'Bearer dash'}
                            verified=client.post(f'/api/leads/{i}/verify',headers=h,json=dict(
                                email='info@school.in',verified=True,eligible=True,notes='test only'))
                            self.assertEqual(verified.status_code,200,verified.text)
                            draft=a.draft(i)
                            a.approve(draft)
                            self.assertRaises(ValueError,a.send,draft)
                            a.stage(i,a.StageIn(stage='unsubscribed'))
                            self.assertEqual(a.state()['drafts'][0]['status'],'cancelled')
            finally:
                admin.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))
