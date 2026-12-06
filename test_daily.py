import unittest
from unittest.mock import patch
import daily

class DailyTests(unittest.TestCase):
    def test_public_role_only(self):
        rows=[dict(url='https://other.org',description='info@school.in'),
              dict(url='https://school.in',description='person@school.in sales@other.org')]
        self.assertEqual(daily.candidate('school.in',rows),('',''))
        rows.append(dict(url='https://www.school.in/contact',description='<b>Info</b>@school.in'))
        self.assertEqual(daily.candidate('school.in',rows),('info@school.in',rows[-1]['url']))

    def test_once(self):
        import tempfile, os
        import test_app
        a = test_app.app
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = patch.object(a,'DB',os.path.join(tmp.name,'schedule.db'))
        db.start()
        self.addCleanup(db.stop)
        a.init()
        with patch.dict(a.os.environ,RUN_AT='00:00'), patch.object(a,'run_cycle',return_value={'errors':[]}) as run:
            daily.tick(a,manual=True)
            daily.tick(a,scheduled=True)
            daily.tick(a,manual=True)
            daily.tick(a,scheduled=True)
            self.assertEqual(run.call_count,3)
            self.assertEqual(a.state()['last']['status'],'finished')
