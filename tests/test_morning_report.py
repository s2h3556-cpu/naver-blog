from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import daily_review as d
import morning_report as m


class Morning(unittest.TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        folder=Path(stack.enter_context(TemporaryDirectory()))
        stack.enter_context(patch.object(d,'ROOT',folder/'private'))
        stack.enter_context(patch.object(d.goal,'LOG',folder/'days.csv'))
        stack.enter_context(patch.object(d.cfg,'CONFIG',folder/'options.json'))
        self.am=datetime(2027,2,4,9,30,tzinfo=d.KST)
        self.day=self.am.date()-d.DAY
        self.base=dict(blog=d.BLOG,date=str(self.day))
        self.admin=dict(uv=44,views=56,seconds=65,posts=[dict(id=i,title='글'+str(i),views=7)
                        for i in range(6)],queries=['이적'],search_share=68.45,
                        query_share={'이적':25},total_likes=3,total_comments=1)
        self.ad=dict(clicks=0,revenue=0)

    def record(self,**kw):
        d.record(dict(self.base,**kw),self.am)

    def confirm(self,result,when):
        return m.mark(self.day,result['markCommand'].split()[-1],when)

    def test_confirmed_morning_once(self):
        self.record(admin=self.admin,adpost=self.ad)
        self.assertEqual(m.prepare(self.am.replace(hour=8))['action'],'wait')
        r=m.prepare(self.am.astimezone(timezone.utc))
        self.assertEqual(r['action'],'morning')
        self.assertEqual(r['metrics']['clicks'],0)
        self.assertEqual(r['metrics']['search_share'],68.45)
        self.assertEqual(len(r['top']),5)
        self.assertEqual(r['moreTied'],1)
        self.confirm(r,self.am)
        self.assertEqual(m.prepare(self.am.replace(hour=15))['action'],'skip')
        self.assertEqual(self.confirm(r,self.am)['action'],'skip')
        self.assertNotIn('이적',next((d.ROOT/'아침보고').glob('*.json')).read_text('utf-8'))
        self.assertEqual(m.prepare(self.am+d.DAY)['action'],'wait')

    def test_delay_and_supplement(self):
        self.record(admin=self.admin)
        self.assertEqual(m.prepare(self.am)['action'],'wait')
        late=self.am.replace(hour=11)
        r=m.prepare(late)
        self.assertEqual(set(r['missing']),{'clicks','revenue'})
        self.assertIsNone(r['metrics']['revenue'])
        self.confirm(r,late)
        self.assertEqual(m.prepare(late)['action'],'check')
        self.record(adpost=self.ad)
        afternoon=self.am.replace(hour=15)
        follow=m.prepare(afternoon)
        self.assertEqual(follow['action'],'supplement')
        self.assertEqual(set(follow['newFields']),{'clicks','revenue'})
        self.confirm(follow,afternoon)
        self.assertEqual(m.prepare(self.am.replace(hour=20))['action'],'skip')

    def test_invalid_percent_and_stale_receipt(self):
        for part in (dict(search_share=101),dict(query_share={'확인 전':50}),dict(search_share=True)):
            with self.assertRaises(ValueError):
                self.record(admin=part)
        late=self.am.replace(hour=11)
        stale=m.prepare(late)
        self.record(admin=self.admin)
        with self.assertRaises(ValueError):
            self.confirm(stale,late)
        with self.assertRaises(ValueError):
            self.confirm(m.prepare(late),late+d.DAY)
        self.assertIsNone(m.receipt(self.day))
