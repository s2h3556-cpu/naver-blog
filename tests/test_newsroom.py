import contextlib
import io
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import newsroom as news


def draft(name):
    return dict(id=name, eventKey=name, angleKey=name, claim=name, title=name,
                url='https://example.org/' + name, media='sample', date='2026-12-20',
                body='sample\n[사진1]', topic='football', tags='sample',
                photos=[dict(id=1,kind='own',src='data:image/gif;base64,R0lGODlhAgACAIAAAAAAAP///ywAAAAAAgACAAACA0QCBQA7')])


class PublishTiming(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.db = news.connect(self.folder)
        self.addCleanup(self.db.close)
        self.now = datetime.fromisoformat('2026-12-20T00:54:23+09:00')
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(news.cfg,'CONFIG',self.folder/'settings.json'))
        news.cfg.save(news.cfg.DEFAULTS,None)
        stack.enter_context(patch.object(news, 'clock', side_effect=lambda: self.now.isoformat()))
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.sleep = stack.enter_context(patch.object(news.time, 'sleep', side_effect=self.advance))
        with self.db:
            news.reserve(self.db, draft('first'))
        with self.db:
            news.change(self.db, 'first', 'submitting')
        self.sleep.assert_not_called()
        with self.db:
            news.change(self.db, 'first', 'published', 'https://blog.naver.com/s2h3556/1')
        self.due = self.now + timedelta(minutes=15)
        self.now = self.now.replace(minute=59, second=0)
        with self.db:
            news.reserve(self.db, draft('second'))
        self.sleep.assert_not_called()

    def test_daily_limit(self):
        feed = {str(i): self.now for i in range(1,11)}
        self.assertEqual(news.daily_count(self.db,'2026-12-20',feed),10)
        with self.db:
            self.assertEqual(news.worker(self.db,'start',public_times=feed)['mode'],'paused')
        for at in ('','2026-12-21T12:00'):
            with self.assertRaisesRegex(ValueError,'하루 발행 한도'), self.db:
                news.change(self.db,'second','submitting',token='test',at=at,public_times=feed)
        self.assertEqual(self.status(),'ready')
        self.assertEqual(news.daily_count(self.db,'2026-12-21',feed),0)

    def test_custom_limit_and_future_slot(self):
        with self.db:
            self.db.execute("INSERT INTO articles(id,status,updated) VALUES('book','scheduled',?)",(self.now.isoformat(),))
            self.db.execute("INSERT INTO naver_schedule VALUES('book','2026-12-21T10:00:00+09:00')")
        self.assertEqual(news.daily_count(self.db,'2026-12-20'),2)
        self.assertEqual(news.daily_count(self.db,'2026-12-21'),1)
        with self.assertRaisesRegex(ValueError,'하루 발행 한도'):
            news.check_limit(self.db,'2026-12-21',dict(daily_limit=1))

    def status(self):
        return self.db.execute("SELECT status FROM articles WHERE id='second'").fetchone()[0]

    def advance(self, seconds):
        self.assertFalse(self.db.in_transaction)
        self.assertEqual(self.status(), 'ready')
        self.now += timedelta(seconds=seconds)

    def submit(self):
        with self.db:
            news.change(self.db, 'second', 'submitting')

    def test_early_draft_waits_only_until_010923(self):
        self.submit()
        self.assertEqual(self.now, self.due)
        self.assertEqual(self.status(), 'submitting')
        with self.assertRaises(ValueError):
            self.submit()

    def test_exact_deadline(self):
        self.now = self.due
        self.submit()
        self.sleep.assert_not_called()

    def test_rss_actual_time_beats_late_local_confirmation(self):
        xml = """<rss><channel><item>
            <link>https://blog.naver.com/s2h3556/1?fromRss=true</link>
            <pubDate>Sun, 20 Dec 2026 00:54:03 +0900</pubDate>
            </item></channel></rss>"""
        times = news.publication_times(xml, self.now)
        with self.db:
            news.change(self.db, 'second', 'submitting', public_times=times)
        self.assertEqual(self.now, self.due - timedelta(seconds=20))

    def test_newer_manual_post_and_stale_feed(self):
        self.assertEqual(news.next_publish_time(self.db, {'0': self.now-timedelta(hours=1)}), self.due)
        self.assertEqual(news.next_publish_time(self.db, {'2': self.now}), self.now+timedelta(minutes=15))

    def test_unrelated_invalid_and_future_feed_entries_ignored(self):
        xml = """<rss><channel>
            <item><link>https://blog.naver.com/other/999</link><pubDate>Sun, 20 Dec 2026 00:56:00 +0900</pubDate></item>
            <item><link>https://blog.naver.com/s2h3556/1</link><pubDate>invalid</pubDate></item>
            <item><link>https://blog.naver.com/s2h3556/2</link><pubDate>Sun, 20 Dec 2026 09:00:00 +0900</pubDate></item>
            </channel></rss>"""
        self.assertEqual(news.publication_times(xml, self.now), {})

    def test_late_draft_does_not_wait(self):
        self.now = self.due + timedelta(minutes=2)
        self.submit()
        self.sleep.assert_not_called()

    def test_hold_from_another_run_stops_waiter(self):
        def hold(_):
            with contextlib.closing(news.connect(self.folder)) as other, other:
                news.change(other, 'second', 'held')
        self.sleep.side_effect = hold
        with self.assertRaises(ValueError):
            self.submit()
        self.assertEqual(self.status(), 'held')

    def test_only_one_waiter_can_claim(self):
        def other_run(_):
            self.now = self.due
            with contextlib.closing(news.connect(self.folder)) as other, other:
                news.change(other, 'second', 'submitting')
        self.sleep.side_effect = other_run
        with self.assertRaises(ValueError):
            self.submit()
        self.assertEqual(self.status(), 'submitting')

    def test_duplicate_and_extra_draft_blocked(self):
        for name in ['first', 'second', 'third']:
            with self.assertRaises(ValueError), self.db:
                news.reserve(self.db, draft(name))


if __name__ == '__main__':
    unittest.main()
