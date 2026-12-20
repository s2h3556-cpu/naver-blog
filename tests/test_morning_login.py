from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4

import daily_review as d
import morning_report as m
import morning_login as login


class CatchUp(unittest.TestCase):
    def setUp(self):
        self.stack=ExitStack()
        self.addCleanup(self.stack.close)
        self.tmp=Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        for obj,key,path in ((login,'HOME','tasks'),(d,'ROOT','private'),(d.cfg,'CONFIG','cfg.json'),
                             (d.goal,'LOG','data.csv')):
            self.stack.enter_context(patch.object(obj,key,self.tmp/path))
        self.noon=datetime(2027,2,12,12,18,tzinfo=d.KST)
        self.day=self.noon.date()-d.DAY
        self.task,self.thread=str(uuid4()),str(uuid4())
        self.config=login.HOME/self.task/'automation.toml'
        self.config.parent.mkdir(parents=True)
        self.enable()
        d.record(dict(blog=d.BLOG,date=str(self.day),admin=dict(uv=20,seconds=91,views=28)),self.noon)

    def enable(self,status='ACTIVE'):
        start=int(self.noon.replace(hour=0).timestamp()*1000)
        self.config.write_text(f'id="{self.task}"\nkind="heartbeat"\nstatus="{status}"\n'
                               f'target_thread_id="{self.thread}"\ncreated_at={start}',encoding='utf-8')

    def test_early_first_day_and_late_login(self):
        self.assertIsNone(login.due(self.task,self.thread,self.noon.replace(hour=7)))
        self.assertEqual(login.due(self.task,self.thread,self.noon.astimezone(timezone.utc)),self.day)
        self.assertEqual(login.due(self.task,self.thread,self.noon.replace(hour=23)),self.day)
        self.assertIsNone(login.due(self.task,str(uuid4()),self.noon))
        self.enable('PAUSED')
        self.assertIsNone(login.due(self.task,self.thread,self.noon))
        self.config.unlink()
        self.assertIsNone(login.due(self.task,self.thread,self.noon))

    def test_login_before_second_check_and_race(self):
        late=self.noon.replace(hour=10)
        self.assertEqual(m.prepare(late)['action'],'wait')
        r=m.prepare(late,login_day=self.day)
        self.assertEqual(r['action'],'morning')
        self.assertTrue(r['markCommand'].endswith('--login'))
        fields=r['markCommand'].split()[-2]
        self.assertTrue(m.mark(self.day,fields,late,login=True)['recorded'])
        self.assertIsNone(login.due(self.task,self.thread,self.noon))
        self.assertEqual(m.mark(self.day,fields,self.noon)['action'],'skip')
        self.assertEqual(m.prepare(self.noon)['action'],'check')
        d.record(dict(blog=d.BLOG,date=str(self.day),adpost=dict(clicks=0)),self.noon)
        self.assertEqual(m.prepare(self.noon)['action'],'supplement')
        self.assertEqual(m.prepare(self.noon,login_day=self.day)['action'],'skip')

    def test_after_midnight_and_stale_date(self):
        early=(self.noon+d.DAY).replace(hour=1)
        self.assertEqual(login.due(self.task,self.thread,early),self.day)
        r=m.prepare(early,login_day=self.day)
        self.assertEqual(r['today'],str(early.date()))
        self.assertEqual(r['metrics']['uv'],20)
        m.mark(self.day,r['markCommand'].split()[-2],early,login=True)
        self.assertIsNone(login.due(self.task,self.thread,early))
        with self.assertRaises(ValueError):
            m.prepare(self.noon+d.DAY,login_day=self.day)

    def test_only_one_target_and_no_automatic_paid_credentials(self):
        fake=self.stack.enter_context(patch.object(login.subprocess,'run',return_value=SimpleNamespace(returncode=0)))
        self.stack.enter_context(patch.object(d,'now_kst',return_value=self.noon))
        self.stack.enter_context(patch.object(login,'find_cli',return_value='test.exe'))
        self.stack.enter_context(patch.object(login,'connected',return_value=True))
        self.stack.enter_context(patch.object(login,'available',return_value=True))
        self.stack.enter_context(patch.dict(login.os.environ,{'CODEX_API_KEY':'unused','OPENAI_API_KEY':'unused'}))
        self.assertEqual(login.launch(self.task,self.thread),'pending')
        fake.assert_called_once()
        self.assertEqual(fake.call_args.args[0],['test.exe','exec','resume',self.thread,'-'])
        self.assertFalse({'CODEX_API_KEY','OPENAI_API_KEY'} & set(fake.call_args.kwargs['env']))
        self.assertIn(str(self.day),fake.call_args.kwargs['input'].decode('utf-8'))
        self.assertIsNone(m.receipt(self.day))
        self.enable('PAUSED')
        self.assertEqual(login.launch(self.task,self.thread),'skip')
        fake.assert_called_once()
