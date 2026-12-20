import contextlib
import io
import json
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import newsroom as news


def article(name, web=True):
    d = dict(id=name, eventKey=name, angleKey=name, claim=name, title=name,
             url='https://example.org/' + name, media='test', date='2026-12-20',
             body='테스트\n[사진1]', topic='football', tags='태그',
             photos=[dict(id=1,kind='own',src='data:image/gif;base64,R0lGODlhAgACAIAAAAAAAP///ywAAAAAAgACAAACA0QCBQA7')])
    if web:
        d.update(webPage=news.WEB_PAGE, webId=name)
    return d


class WebQueue(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(news,"WEB_PAGE","page_test"))
        self.folder = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.object(news.cfg,'CONFIG',self.folder/'settings.json'))
        news.cfg.save(news.cfg.DEFAULTS,None)
        self.db = stack.enter_context(contextlib.closing(news.connect(self.folder)))
        self.now = datetime.fromisoformat('2026-12-20T00:54:23+09:00')
        stack.enter_context(patch.object(news, 'clock', side_effect=lambda: self.now.isoformat()))
        stack.enter_context(patch.object(news.time, 'sleep', side_effect=self.advance))

    def advance(self, seconds):
        self.now += timedelta(seconds=seconds)

    def publish(self, name, number, web=True):
        with self.db:
            news.reserve(self.db, article(name, web), web=web)
        with self.db:
            news.change(self.db, name, 'submitting')
        with self.db:
            news.change(self.db, name, 'published', 'https://blog.naver.com/s2h3556/' + number)

    def test_web_and_local_posts_share_fifteen_minute_interval(self):
        first = self.now
        self.publish('web-one','100')
        self.assertEqual(self.now, first)
        self.advance(73)
        self.publish('web-two','101')
        self.assertEqual(self.now, first + timedelta(minutes=15))
        self.publish('normal','102',web=False)
        self.assertEqual(self.now, first + timedelta(minutes=30))

    def test_reject_wrong_page_and_wrong_mode(self):
        for data, mode in [(dict(article('one'),webPage='another'), True),
                           (article('two'), False), (article('three',False), True)]:
            with self.assertRaises(ValueError), self.db:
                news.reserve(self.db, data, web=mode)

    def test_reject_duplicate_web_id_after_restart(self):
        self.publish('news-old','1')
        with contextlib.closing(news.connect(self.folder)) as db:
            with self.assertRaises(sqlite3.IntegrityError), db:
                news.reserve(db, dict(article('new-name'),webId='News-Old'), web=True)
            self.assertEqual(db.execute('SELECT count(*) FROM articles').fetchone()[0],1)

    def call(self, action, token=''):
        with self.db:
            return news.worker(self.db, action, token)

    def test_overlap_and_search_interval(self):
        first = self.call('start')['token']
        self.assertEqual(self.call('search', first)['mode'],'search')
        self.advance(300)
        self.assertEqual(self.call('start')['mode'],'busy')
        self.call('finish',first)
        second = self.call('start')['token']
        self.assertEqual(self.call('search',second)['mode'],'skip')
        self.call('finish',second)
        self.advance(599)
        third = self.call('start')['token']
        self.assertEqual(self.call('search',third)['mode'],'skip')
        self.advance(1)
        self.assertEqual(self.call('search',third)['mode'],'search')

    def test_interrupted_run_expires(self):
        owner = self.call('start')['token']
        self.advance(901)
        new = self.call('start')['token']
        self.assertNotEqual(owner,new)
        with self.assertRaises(ValueError):
            self.call('finish',owner)
        self.call('finish',new)

    def test_legacy_editor_finishes_before_new_scheduler(self):
        with self.db:
            news.reserve(self.db, article('old',False))
        self.assertEqual(self.call('start')['mode'],'busy')
        self.advance(1501)
        self.assertEqual(self.call('start')['mode'],'check')

    def test_stale_owner_cannot_publish(self):
        token = self.call('start')['token']
        with self.db:
            news.reserve(self.db, article('draft'),web=True)
        self.advance(901)
        new = self.call('start')['token']
        with self.assertRaises(ValueError), self.db:
            news.change(self.db,'draft','submitting',token=token)
        self.assertEqual(self.call('renew',new)['mode'],'renewed')
        with self.db:
            news.change(self.db,'draft','submitting',token=new)

    def test_fifteen_minute_wait_keeps_lease(self):
        token = self.call('start')['token']
        first = self.now
        self.publish('web-lead','1')
        with self.db:
            news.reserve(self.db,article('local',False))
        with self.db:
            news.change(self.db,'local','submitting',token=token)
        self.assertEqual(self.now, first + timedelta(minutes=15))
        self.assertEqual(self.call('start')['mode'],'busy')
        self.call('finish',token)

    def test_restart_after_cli_finishes(self):
        def cli(*args):
            output = io.StringIO()
            with patch.object(sys,'argv',['newsroom.py', *args]), contextlib.redirect_stdout(output):
                news.main()
            return json.loads(output.getvalue())
        with tempfile.TemporaryDirectory() as tmp, patch.object(news,'OUT',Path(tmp)):
            token = cli('start')['token']
            self.assertEqual(cli('finish',token)['mode'],'finished')
            path = Path(tmp)/'news.sqlite3'
            # Windows refuses to rename a database with a live SQLite handle.
            path.rename(path.with_suffix('.bak'))
