import contextlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import newsroom as news
from visuals import layout


def original(ident='story'):
    return dict(id=ident, eventKey=ident, angleKey='analysis', title=ident, claim=ident,
                date='2026-12-20', tags='순위', topic='football', origin='original',
                series='guide', query='승격 조건', question='다음 경기 승점은?',
                body='해설\n[사진1]\n결론', photos=[dict(id=1,kind='own',
                src='data:image/gif;base64,R0lGODlhAgACAIAAAAAAAP///ywAAAAAAgACAAACA0QCBQA7')])


class Editorial(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.folder = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.object(news.cfg,'CONFIG',self.folder/'settings.json'))
        news.cfg.save(news.cfg.DEFAULTS,None)
        self.db = stack.enter_context(contextlib.closing(news.connect(self.folder)))

    def test_direct_and_report(self):
        d = original()
        self.assertEqual(news.preflight(d)['images'], 1)
        with self.assertRaises(ValueError):
            news.preflight(dict(d, origin='report'))
        with self.assertRaises(ValueError):
            news.preflight(dict(d, media='리그'))
        self.assertEqual(news.preflight(dict(d, url='https://example.org/',media='리그'))['minimum'], 1)

    def test_cover_prefers_a_photo_in_body_order_without_blocking_a_fallback(self):
        d=original()
        photo=d['photos'][0]
        chart=dict(photo,id=8,kind='graphic',credit='자체 제작 · 공식 기록')
        with patch('visuals.image_hash',side_effect=lambda src: src):
            d.update(body='도입\n[사진8]\n설명\n[사진3]\n비교\n[사진1]',
                     photos=[dict(photo,src='own'),chart,dict(photo,id=3,src='field',
                             kind='source',credit='구단',page='https://example.org/p',license='CC0')])
            self.assertEqual(news.preflight(d)['cover']['candidate'],3)
            d.update(body='도입\n[사진8]\n설명\n[사진1]',photos=[chart,dict(photo,src='own')])
            self.assertEqual(news.preflight(d)['cover']['candidate'],1)
            d.update(photos=[chart,dict(photo,kind='ai',src='ai')])
            self.assertIsNone(news.preflight(d)['cover']['candidate'])

    def test_layout_counts_visible_text_and_gaps(self):
        self.assertEqual(layout('**가**\n[사진1]\n[기록](https://example.org/abc)\n[경기영상]'),([1],3,1))
        self.assertEqual(layout('가'*200+'\n[사진1]\n'+'나'*250)[2],1)
        self.assertEqual(layout('가'*200+'\n[사진1]\n'+'나'*450+'\n[사진2]\n'+'다'*250)[2],2)
        for text in ['가','가\n[경기영상]','가'*251+'\n[사진1]', '가\n[사진1]\n'+'나'*450,
                     '가\n[사진1]\n[사진2]', '가[사진1]', '가\n[사진1]\n나\n[사진1]',
                     '가\n[사진1]\n'+'나'*551+'\n[사진2]', '가\n[사진1]\n'+'나'*450+'\n[사진2]\n'+'다'*450]:
            with self.subTest(text=text[:5]), self.assertRaises(ValueError):
                layout(text)

    def test_credit_and_file_required(self):
        d = original()
        p = d['photos'][0]
        p.update(kind='source',credit='제공처',page='https://example.org/p',license='CC0')
        news.preflight(d)
        for k,v in [('credit','미확인'),('license',''),('page',''),('src',''),('src','data:image/gif;base64,AAAA')]:
            with self.subTest(k=k), self.assertRaises(ValueError):
                news.preflight(dict(d,photos=[dict(p,**{k:v})]))
        for photos in [[],[dict(p,id=2)], [dict(p,kind='graphic',credit='')],
                       [dict(p,kind='graphic',credit='미확인')], [dict(p,page='https://bad address')]]:
            with self.assertRaises(ValueError):
                news.preflight(dict(d,photos=photos))
        with self.assertRaisesRegex(ValueError,'같은 이미지'):
            news.preflight(dict(d,body=d['body']+'\n[사진2]',photos=[p,dict(p,id=2)]))

    def test_web_and_local_preflight(self):
        for web in [True,False]:
            d=original()
            if web:
                d.update(webPage=news.WEB_PAGE,webId='web')
            with self.assertRaises(ValueError), self.db:
                news.reserve(self.db,dict(d,photos=[]),web=web)
        self.assertEqual(self.db.execute('select count(*) from articles').fetchone()[0],0)

    def test_submit_revalidates_saved_draft(self):
        d=original()
        path=self.folder/'기사.json'
        path.write_text(json.dumps(d),encoding='utf-8')
        with self.db:
            news.reserve(self.db,d,path=path)
        path.write_text(json.dumps(dict(d,photos=[])),encoding='utf-8')
        with self.assertRaises(ValueError), self.db:
            news.change(self.db,d['id'],'submitting',check_files=True)
        self.assertEqual(self.db.execute('select status from articles').fetchone()[0],'ready')
        path.write_text(json.dumps(d),encoding='utf-8')
        with self.db:
            news.change(self.db,d['id'],'submitting',check_files=True)

    def test_plan_uses_published_features_and_allows_shared_reference(self):
        settings, revision = news.cfg.snapshot()
        self.assertTrue(news.cfg.CONFIG.is_relative_to(self.folder))
        news.cfg.save(dict(settings,daily_limit=12),revision)
        with patch.object(news,'publish_interval',return_value=news.timedelta(0)):
            for i in range(11):
                d=dict(original('post'+str(i)),url='https://example.org/table',media='리그')
                with self.db:
                    news.reserve(self.db,d)
                with self.db:
                    news.change(self.db,d['id'],'submitting')
                with self.db:
                    news.change(self.db,d['id'],'published','https://blog.naver.com/s2h3556/'+str(i))
        self.assertEqual(news.plan(self.db)['lastNine']['guide'],9)
        self.assertEqual(news.plan(self.db)['consider'],['match','people'])
        self.assertEqual(len(news.plan(self.db)['followups']),10)
        with self.assertRaisesRegex(ValueError,'중복'), self.db:
            news.reserve(self.db,dict(original('another'),claim='post0'))

    def test_file_changed_during_wait(self):
        d=original()
        path=self.folder/'기사.json'
        path.write_text(json.dumps(d),encoding='utf-8')
        with self.db:
            news.reserve(self.db,d,path=path)
        now=news.datetime.now(news.KST)
        def advance(seconds):
            nonlocal now
            now += news.timedelta(seconds=seconds)
            path.write_text(json.dumps(dict(d,photos=[])),encoding='utf-8')
        with patch.object(news,'clock',side_effect=lambda:now.isoformat()), \
             patch.object(news.time,'sleep',side_effect=advance), \
             self.assertRaisesRegex(ValueError,'사진 수'), self.db:
            news.change(self.db,d['id'],'submitting',check_files=True,
                        public_times={'100': now-news.timedelta(minutes=15)+news.timedelta(seconds=2)})
        self.assertEqual(self.db.execute('select status from articles').fetchone()[0],'ready')
