"""Isolated Windows-login queue and PC request tests. No real account or browser."""
import contextlib
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/naver-mutual-neighbors/scripts"))
import daily
import neighbors
from neighbor_core import Ledger, StopRun, OWNER, today


class LoginTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.book = Ledger(self.path)
        self.addCleanup(self.book.close)
        daily.prepare(self.book.db)

    def start(self):
        self.assertEqual(daily.request(self.book, "login")["action"], "PENDING")
        self.token = daily.request(self.book, "take")["token"]

    def plan(self, members=151, pending=None, full=False, names=("새그룹4",)):
        return daily.plan_group(self.book, self.token, names, members, pending, full)

    def claim(self, blog, group="새그룹4"):
        post = f"https://blog.naver.com/{blog}/123"
        message = f"{blog}님, 후반 압박에 관한 글 읽었습니다. 서로이웃 신청합니다."
        if not self.book.known(blog):
            neighbors.pc_prepare(self.book, post, "주말 경기", message)
        with contextlib.redirect_stdout(io.StringIO()):
            neighbors.pc_claim(self.book, account=OWNER, popup=f"https://blog.naver.com/BuddyAdd.naver?blogId={blog}",
                               post=post, message=message, permitted=True, approved=True,
                               token=self.token, group=group)
        return message

    def test_no_login_and_duplicate_login_and_aborted_run(self):
        self.assertEqual(daily.request(self.book, "take")["action"], "SKIP")
        self.start()
        for action in ["login", "take"]:
            self.assertEqual(daily.request(self.book, action)["action"], "SKIP")
        with self.assertRaises(StopRun):
            daily.finish(self.book, "other", "중지")
        daily.finish(self.book, self.token, "중지")
        self.assertEqual(daily.request(self.book, "login")["action"], "SKIP")
        with self.assertRaises(StopRun):
            self.plan()

    def test_concurrent_project_jobs_start_once(self):
        daily.request(self.book, "login")
        def worker(_):
            with contextlib.closing(Ledger(self.path)) as other:
                return daily.request(other, "take")["action"]
        with ThreadPoolExecutor(5) as pool:
            self.assertCountEqual(pool.map(worker, range(5)), ["START"] + ["SKIP"] * 4)

    def test_already_sent_does_not_launch_apps(self):
        self.book.db.execute("INSERT INTO records(day,blog,status) VALUES(?, 'abc','신청완료')", (today(),))
        with patch.object(daily, "STORE", self.path), patch.object(daily, "launch_desktop") as launch:
            with contextlib.redirect_stdout(io.StringIO()):
                daily.main(["login"])
            launch.assert_not_called()
        self.assertEqual(daily.request(self.book, "take")["action"], "SKIP")
        self.assertEqual(daily.current(self.book)["state"], "skipped")

    def test_unresolved_after_login_blocks_take(self):
        daily.request(self.book, "login")
        self.book.db.execute("INSERT INTO records(day,blog,status) VALUES('2020-01-01','other','전송중')")
        self.assertEqual(daily.request(self.book, "take")["action"], "SKIP")

    def test_kst_day_change_requires_fresh_login_and_preserves_group(self):
        self.start()
        self.plan(500)
        daily.confirm_group(self.book, self.token, "새그룹5", ["새그룹4", "새그룹5"])
        daily.finish(self.book, self.token, "완료")
        tomorrow = str(date.fromisoformat(today()) + timedelta(days=1))
        with patch("neighbor_core.today", return_value=tomorrow), patch("daily.today", return_value=tomorrow):
            with contextlib.closing(Ledger(self.path)) as other:
                self.assertEqual(daily.request(other, "take")["action"], "SKIP")
                self.assertEqual(daily.request(other, "login")["group"], "새그룹5")
                self.assertNotEqual(daily.request(other, "take")["token"], self.token)

    def test_group_plan_uses_actual_limit_and_skips_name_collision(self):
        self.start()
        self.assertIsNone(self.plan(400)["remaining"])
        self.assertEqual(self.plan(399, 100)["remaining"], 1)
        with self.assertRaises(StopRun):
            self.plan(400, names=["다른 그룹"])
        plan = self.plan(399, 101, names=["새그룹4", "새 그룹5"])
        self.assertEqual(plan, dict(action="CREATE", group="새그룹6"))
        self.assertEqual(self.plan(500)["action"], "VERIFY")
        with self.assertRaises(StopRun):
            daily.confirm_group(self.book, self.token, "새그룹6", ["새그룹4"])
        with self.assertRaises(StopRun):
            self.claim("player")
        daily.confirm_group(self.book, self.token, "새그룹6", ["새그룹4", "새그룹6"])
        with self.assertRaises(StopRun):
            self.claim("player")
        self.claim("player", "새그룹6")

    def test_group_rejection_and_recipient_limit(self):
        self.start()
        self.plan()
        self.claim("striker")
        with self.assertRaises(StopRun):
            neighbors.pc_skip(self.book, "invalid", "striker", "제한", True)
        self.assertTrue(self.book.stopped())
        neighbors.pc_skip(self.book, self.token, "striker", "제한", True)
        self.assertEqual(self.book.summary(), {"제한": 1})
        self.claim("defender")
        neighbors.pc_skip(self.book, self.token, "defender", "그룹가득", True)
        with self.assertRaises(StopRun):
            self.claim("winger")
        self.assertEqual(self.plan(full=True)["group"], "새그룹5")

    def test_one_ticket_full_day_switch_group_and_stop(self):
        self.start()
        self.plan(390, 109)
        for i in range(115):
            blog = f"mid{i}"
            if i == 1:
                with self.assertRaises(StopRun):
                    self.claim(blog)
                self.plan(391, 109)
                daily.confirm_group(self.book, self.token, "새그룹5", ["새그룹4", "새그룹5"])
            message = self.claim(blog, "새그룹5" if i else "새그룹4")
            with contextlib.redirect_stdout(io.StringIO()):
                neighbors.pc_result(self.book, blog, message)
        with self.assertRaises(StopRun):
            self.claim("more", "새그룹5")
        self.assertEqual(daily.finish(self.book, self.token, "완료")["sent"], 115)
        self.assertEqual(daily.request(self.book, "take")["state"], "done")
