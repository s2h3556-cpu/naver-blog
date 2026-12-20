import contextlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

import blog_settings as cfg
import newsroom as news
from test_editorial import original


class Options(unittest.TestCase):
    def setUp(self):
        stack=contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.tmp=Path(stack.enter_context(tempfile.TemporaryDirectory()))
        for key,name in [('CONFIG','settings.json'),('TASK','automation.toml')]:
            stack.enter_context(patch.object(cfg,key,self.tmp/name))
        stack.enter_context(patch.object(cfg,"TASK_ID","test-pc"))
        self.task(30)
        cfg.save(cfg.DEFAULTS,None)
        self.db=stack.enter_context(contextlib.closing(news.connect(self.tmp)))

    def task(self,minutes):
        cfg.TASK.write_text(f'''id="{cfg.TASK_ID}"
kind="cron"
status="ACTIVE"
name="샘플"
rrule="FREQ=MINUTELY;INTERVAL={minutes}"
prompt="기존 예약 지시"
model="test"
execution_environment="local"
reasoning_effort="high"
[target]
type="project"
project_id="sample"
''',encoding='utf-8')

    def write(self,**values):
        d,stamp=cfg.snapshot()
        return cfg.save(dict(d,**values),stamp)[0]

    def test_validation_and_conflict(self):
        d,stamp=cfg.snapshot()
        for bad in [dict(publish_gap=14),dict(min_images=0),dict(max_tags=31),
                    dict(enabled=1),dict(guide=0),dict(image_gap=5),dict(unknown=1),
                    dict(priority=cfg.PRIORITIES[3],origins=cfg.ORIGINS[2])]:
            with self.assertRaises(ValueError):
                self.write(**bad)
        self.assertEqual((d,stamp),cfg.snapshot())
        self.write(priority=cfg.PRIORITIES[1],guide=4,match=4)
        with self.assertRaisesRegex(ValueError,'다른 창'):
            cfg.save(d,stamp)
        self.assertEqual(cfg.snapshot(cfg.backup())[0],d)
        self.assertEqual(news.plan(self.db)['target'],{'match':4,'guide':4,'people':2})
        self.assertEqual(news.plan(self.db)['settings']['기사 선택'],cfg.PRIORITIES[1])

    def test_missing_or_damaged_never_enables_posting(self):
        self.write(enabled=False)
        cfg.CONFIG.write_text('{}',encoding='utf-8')
        with self.assertRaises(ValueError),self.db:
            news.reserve(self.db,original())
        cfg.CONFIG.unlink()
        with self.assertRaises(FileNotFoundError),self.db:
            news.worker(self.db,'start')

    def test_pause_and_final_check(self):
        d=original()
        path=self.tmp/'draft.json'
        path.write_text(json.dumps(d),encoding='utf-8')
        with self.db:
            news.reserve(self.db,d,path=path)
        self.write(enabled=False)
        with self.db:
            self.assertEqual(news.worker(self.db,'start')['mode'],'paused')
        with self.assertRaisesRegex(ValueError,'껐습니다'),self.db:
            news.change(self.db,d['id'],'submitting',check_files=True)
        self.write(enabled=True,min_images=2)
        with self.assertRaisesRegex(ValueError,'2장'),self.db:
            news.change(self.db,d['id'],'submitting',check_files=True)
        self.assertEqual(self.db.execute('select status from articles').fetchone()[0],'ready')
        self.write(min_images=1,exclude='STORY')
        with self.assertRaisesRegex(ValueError,'제외어'),self.db:
            news.change(self.db,d['id'],'submitting',check_files=True)

    def test_changes_during_wait(self):
        with self.db:
            news.reserve(self.db,original())
        start=news.datetime.now(news.KST)
        now=start
        def advance(seconds):
            nonlocal now
            now+=news.timedelta(seconds=seconds)
            self.write(publish_gap=30)
        with patch.object(news,'clock',side_effect=lambda:now.isoformat()),\
             patch.object(news.time,'sleep',side_effect=advance),self.db:
            news.change(self.db,'story','submitting',
                        public_times={'1':start-news.timedelta(minutes=15)+news.timedelta(seconds=3)})
        self.assertEqual(now-start,news.timedelta(seconds=903))

    def test_stop_during_wait(self):
        with self.db:
            news.reserve(self.db,original())
        with patch.object(news.time,'sleep',side_effect=lambda _:self.write(enabled=False)),\
             self.assertRaisesRegex(ValueError,'껐습니다'),self.db:
            news.change(self.db,'story','submitting',public_times={'1':news.datetime.now(news.KST)})
        self.assertEqual(self.db.execute('select status from articles').fetchone()[0],'ready')

    def test_editorial_restrictions(self):
        d=original()
        self.write(max_tags=1,queue=cfg.QUEUE[2],origins=cfg.ORIGINS[1],images=cfg.IMAGES[1])
        for changed in [dict(tags='A,B'),dict(webId='web',webPage=news.WEB_PAGE),
                        dict(origin='report',url='https://example.org/test',media='출처'),
                        dict(photos=[dict(d['photos'][0],kind='ai')])]:
            with self.subTest(changed=changed),self.assertRaises(ValueError):
                news.preflight(dict(d,**changed))
        self.assertEqual(news.preflight(d)['minimum'],1)
        self.write(first_image=1)
        with self.assertRaisesRegex(ValueError,'도입 1자'):
            news.preflight(d)
        self.write(first_image=250,image_chars=3)
        with self.assertRaisesRegex(ValueError,'2장'):
            news.preflight(d)

    def test_search_gap_independent(self):
        t=news.datetime.now(news.KST)
        def call(action,token=''):
            with self.db,patch.object(news,'clock',return_value=t.isoformat()):
                return news.worker(self.db,action,token)
        token=call('start')['token']
        self.assertEqual(call('search',token)['mode'],'search')
        call('finish',token)
        self.write(search_gap=60,publish_gap=20)
        t+=news.timedelta(minutes=20)
        token=call('start')['token']
        self.assertEqual(call('search',token)['mode'],'skip')
        self.write(search_gap=15)
        self.assertEqual(call('search',token)['mode'],'search')
        call('finish',token)

    def test_schedule_only_changes_requested_interval(self):
        self.assertEqual(cfg.schedule_payload()['status'],'unchanged')
        self.write(schedule_request={'from':30,'to':60})
        info=cfg.schedule_payload()
        self.assertEqual(info['status'],'pending')
        self.assertEqual(info['arguments']['prompt'],'기존 예약 지시')
        self.assertEqual(info['arguments']['rrule'],'FREQ=MINUTELY;INTERVAL=60')
        self.assertEqual(cfg.task_info()['minutes'],30)
        self.task(45)
        self.assertEqual(cfg.schedule_payload()['status'],'conflict')
        with self.assertRaises(ValueError):
            cfg.clear_schedule()
        self.task(60)
        cfg.clear_schedule()
        self.assertIsNone(cfg.load()['schedule_request'])

    def test_ui_save_restore_cancel(self):
        import tkinter as tk
        editor=runpy.run_path(str(cfg.ROOT/'블로그 설정 확인.pyw'))['Editor']
        root=tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        app=editor(root)
        root.update_idletasks()
        self.assertEqual(app.values(),cfg.DEFAULTS)
        app.fields['teams'].set('맨유, 아스널')
        app.fields['image_chars'].set('300')
        app.fields['minutes'].set('60')
        app.note.insert('1.0','일정은 한국 시각으로')
        root.update()
        self.assertTrue(app.dirty)
        self.assertTrue(app.save())
        root.update()
        self.assertFalse(app.dirty)
        self.assertEqual(cfg.load()['note'],'일정은 한국 시각으로')
        self.assertEqual(cfg.schedule_state(cfg.load())['requested'],60)
        self.assertEqual(news.plan(self.db)['settings']['관심 구단'],'맨유, 아스널')
        self.assertIn('"image_chars": 300',(self.tmp/'writer-options.js').read_text('utf-8'))
        self.assertIn('"image_chars": 300',news.build([],rules=cfg.visual(cfg.load())))
        app.fields['min_images'].set('0')
        with patch('tkinter.messagebox.showerror') as error:
            self.assertFalse(app.save())
            error.assert_called_once()
        self.assertEqual(cfg.load()['min_images'],1)
        app.reload(force=True)
        app.restore()
        self.assertTrue(app.save())
        self.assertEqual(cfg.load(),cfg.DEFAULTS)
