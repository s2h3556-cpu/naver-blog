import contextlib
import json
from datetime import datetime,timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import daily_review as d
import newsroom as news


class Reviews(unittest.TestCase):
    def setUp(self):
        stack=contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.tmp=Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.object(d,'ROOT',self.tmp/'private'))
        stack.enter_context(patch.object(d.goal,'LOG',self.tmp/'daily.csv'))
        stack.enter_context(patch.object(d.cfg,'CONFIG',self.tmp/'options.json'))
        d.cfg.save(d.cfg.DEFAULTS,None)
        self.now=datetime(2027,2,3,8,30,tzinfo=d.KST)
        self.y=self.now.date()-d.DAY
        stack.enter_context(patch.object(d,'now_kst',return_value=self.now))
        self.entry=dict(blog=d.BLOG,date=str(self.y))
        self.admin=dict(uv=35,seconds=88,posts=[dict(id=25,title='공식 선발',views=6),
                        dict(id=26,title='연예',views=1),dict(id=27,title='해설',views=6)],queries=['선발'])
        self.ads=dict(clicks=9,revenue=1234567,body_clicks=6,body_impressions=130)

    def test_partial_and_catchup(self):
        self.assertEqual(d.schedule(self.now.astimezone(timezone.utc))['yesterday'],str(self.y))
        self.assertEqual(d.schedule(take=True)['due'][0]['date'],str(self.y))
        self.assertNotIn(str(self.y),[r['date'] for r in d.schedule(take=True)['due']])
        d.record(dict(self.entry,admin=self.admin))
        due=d.schedule(self.now.replace(hour=15),take=True)['due']
        self.assertEqual(due[0],dict(date=str(self.y),fields=['clicks','revenue']))
        self.assertEqual(due[-1]['date'],str(self.y-d.DAY*3))
        d.record(dict(self.entry,adpost=dict(clicks=0,revenue=0)))
        self.assertEqual(d.schedule()['pending'][0]['date'],str(self.y-d.DAY))
        self.assertEqual(d.display(self.y)['metrics'][2][1],'0회')
        self.assertEqual(d.brief()['pending'],[])
        self.assertEqual(d.brief(self.y+d.DAY)['signals'],[])

    def test_constraints_and_sync(self):
        for payload in [dict(blog='other',date=str(self.y),admin=self.admin),
                        dict(self.entry,admin=dict(uv=True)),dict(self.entry,adpost=dict(clicks=-1)),
                        dict(self.entry,admin=dict(posts=self.admin['posts']*2)),
                        dict(self.entry,date=str(self.now.date()),admin=self.admin),
                        dict(self.entry,adpost=dict(clicks=1,body_clicks=2)),
                        dict(self.entry,admin=dict(clicks=3)),dict(self.entry,admin=dict(uv=None))]:
            with self.assertRaises(ValueError):
                d.record(payload)
        d.record(dict(self.entry,admin=dict(seconds=88)))
        d.record(dict(self.entry,admin=self.admin))
        d.record(dict(self.entry,admin=self.admin))
        with self.assertRaises(ValueError):
            d.record(dict(self.entry,admin=dict(uv=36)))
        rows=d.goal.read_log()[3]
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[self.y]['순방문자수'],'35')
        self.assertEqual(rows[self.y]['평균사용시간'],'88')

    def test_plan_changes_order_only(self):
        d.record(dict(self.entry,date=str(self.y-d.DAY),admin=dict(uv=12,seconds=123),
                      adpost=dict(clicks=8,revenue=1234568)))
        with contextlib.closing(news.connect(self.tmp)) as db:
            before=news.plan(db)
            d.record(dict(self.entry,admin=self.admin,adpost=self.ads))
            after=news.plan(db)
        for k in ('settings','target','consider','lastNine'):
            self.assertEqual(before[k],after[k])
        review=after['daily']
        self.assertEqual([x['rank'] for x in review['signals']],[1,1])
        self.assertEqual(review['trends']['수입 예정액'],'감소')
        self.assertEqual(review['trends']['순방문자'],'증가')
        self.assertNotIn('1234567',json.dumps(after))
        self.assertEqual(d.analyze()[1]['delta']['seconds'],-35)
        candidates=[dict(post='https://blog.naver.com/s2h3556/'+str(k)) for k in (26,27,99)]
        self.assertEqual(d.apply_to(candidates,review),[candidates[1],candidates[0],candidates[2]])
        self.assertFalse(d.brief(self.y+d.DAY)['queries'])

    def test_missing_and_malformed(self):
        d.record(dict(self.entry,admin=dict(uv=0,seconds=0,queries=[],posts=[])))
        self.assertEqual(d.brief()['pending'],['광고 클릭','수입 예정액'])
        (d.ROOT/(str(self.y)+'.json')).write_text('invalid',encoding='utf-8')
        self.assertIn('warning',d.brief())
        self.assertIn('warning',d.schedule()['pending'][0])

    def test_one_view_ties_do_not_exclude_unrelated_stories(self):
        d.record(dict(self.entry,admin=dict(posts=[dict(p,views=1) for p in self.admin['posts']])))
        review=d.brief()
        self.assertEqual(review['signals'],[])
        candidates=[dict(post='https://blog.naver.com/s2h3556/'+str(k)) for k in (26,27,99)]
        self.assertEqual(d.apply_to(candidates,review),candidates)
