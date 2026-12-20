import contextlib
import csv
from datetime import timedelta
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import visitor_goal as goal
import blog_settings as cfg


class Goal(unittest.TestCase):
    def setUp(self):
        stack=contextlib.ExitStack()
        self.addCleanup(stack.close)
        tmp=Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.object(goal,'LOG',tmp/'days.csv'))
        stack.enter_context(patch.object(goal,'WEEKLY',tmp/'weeks.csv'))
        stack.enter_context(patch.object(cfg,'CONFIG',tmp/'options.json'))
        goal.LOG.write_text(','.join(goal.HEAD)+'\n',encoding='utf-8-sig')
        with goal.WEEKLY.open('w',encoding='utf-8-sig',newline='') as fp:
            w=csv.writer(fp)
            w.writerow('시작일,종료일,평균사용시간_초,본문광고노출수,본문광고클릭수,블로그전체수입예정액_원,통계근거,광고근거,관찰'.split(','))
            for i in range(4):
                day=goal.START+timedelta(weeks=i)
                w.writerow([day,day+timedelta(days=6),97+i,100+i,1+i,500-i,'A','B',''])

    def test_legacy_options(self):
        older=dict(cfg.DEFAULTS,min_images=3,publish_gap=30)
        del older['duration_goal'],older['daily_uv_goal']
        self.assertEqual(cfg.validate(older),dict(cfg.DEFAULTS,min_images=3,publish_gap=30))

    def test_daily_distinct_and_stable(self):
        today=goal.END+timedelta(days=1)
        for i in range(7):
            d=goal.START+timedelta(days=i)
            goal.record(d,500 if i==6 else 10,today)
            if i==4:
                self.assertIsNone(goal.report(500,today)['weeks'][0]['average'])
        r=goal.overview(cfg.DEFAULTS,today)
        self.assertEqual(r['status'],'달성')
        self.assertEqual(r['days_met'],1)
        self.assertEqual(r['weeks'][0]['average'],80)
        self.assertEqual(r['clicks'],'증가')
        self.assertEqual(r['revenue'],'감소')
        self.assertEqual(r['weeks'][3]['seconds'],100)
        self.assertEqual(goal.report(501,today)['status'],'기록 미완료')
        self.assertIsNone(goal.weekly_data(goal.END)[3]['revenue'])
        self.assertEqual(goal.report(500,goal.START)['status'],'집계 중')

    def test_incomplete_and_rechecks(self):
        with self.assertRaises(ValueError):
            goal.record(goal.START,500,goal.START)
        when=goal.START+timedelta(days=1)
        goal.record(goal.START,0,when)
        goal.record(goal.START,0,when)
        self.assertEqual(goal.report(500,when)['weeks'][0]['peak'],0)
        with self.assertRaises(ValueError):
            goal.record(goal.START,1,when)
        self.assertEqual(goal.report(500,when)['days_met'],0)

    def test_public_counter_not_used(self):
        with goal.LOG.open('a',encoding='utf-8') as fp:
            fp.write('s2h3556,2026-12-21,공개카운터,501,,TODAY,\n')
        self.assertEqual(goal.report(500,goal.END)['days_met'],0)
        self.assertTrue(goal.report(500,goal.END)['missing'])
