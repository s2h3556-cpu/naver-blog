"""Once-per-login-day queue for the connected Chrome PC workflow."""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import subprocess
import sys
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path

from neighbor_core import KST, Ledger, OWNER, STORE, StopRun, today

LIMIT = 500
INITIAL = "새그룹4"
APP_ID = r"shell:AppsFolder\OpenAI.Codex_2p2nqsd0c76g0!App"


def timestamp():
    return datetime.now(KST).isoformat(timespec="seconds")


def prepare(db):
    db.execute("""CREATE TABLE IF NOT EXISTS pc_daily(
        day TEXT PRIMARY KEY, state TEXT NOT NULL, token TEXT UNIQUE,
        login_at TEXT NOT NULL, started_at TEXT, ended_at TEXT, reason TEXT NOT NULL DEFAULT '',
        group_name TEXT NOT NULL, proposed TEXT, slots INTEGER, sent_at_count INTEGER
    )""")


@contextmanager
def transaction(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def current(book):
    return book.db.execute("SELECT * FROM pc_daily WHERE day=?", (book.day,)).fetchone()


def guard(book):
    if book.day != today():
        return "한국 날짜 변경"
    if book.summary().get("신청완료"):
        return "오늘 이미 신청함"
    if book.active_one():
        return "1건 테스트 진행 중"
    return book.stopped()


def request(book, action):
    """Login enqueues once. A single project run can take the ticket, even after a crash."""
    db = book.db
    with transaction(db):
        row = current(book)
        if row and row["state"] != "pending":
            return dict(action="SKIP", state=row["state"], reason=row["reason"])
        if not row and action == "take":
            return dict(action="SKIP", reason="오늘 로그인 대기")
        reason = guard(book)
        if not row:
            prev = db.execute("SELECT group_name FROM pc_daily WHERE day<? ORDER BY day DESC LIMIT 1",
                              (book.day,)).fetchone()
            db.execute("INSERT INTO pc_daily(day,state,login_at,group_name) VALUES(?,?,?,?)",
                       (book.day, "pending", timestamp(), prev[0] if prev else INITIAL))
            row = current(book)
        if reason:
            db.execute("UPDATE pc_daily SET state='skipped',reason=?,ended_at=? WHERE day=?",
                       (reason, timestamp(), book.day))
            return dict(action="SKIP", reason=reason)
        if action == "login":
            return dict(action="PENDING", group=row["group_name"])
        if action != "take":
            raise ValueError("알 수 없는 동작")
        token = secrets.token_hex(16)
        db.execute("UPDATE pc_daily SET state='running',started_at=?,token=?,reason='' WHERE day=?",
                   (timestamp(), token, book.day))
        return dict(action="START", token=token, group=row["group_name"], goal=book.goal)


def running(book, token):
    row = current(book)
    if not token or not row or row["state"] != "running" or row["token"] != token:
        raise StopRun("오늘 실행 중인 서로이웃 작업의 토큰을 확인하세요.")
    book.check()
    return row


def plan_group(book, token, names, members, pending=None, full=False):
    """Use only the managed group. A missing pending count is not evidence of a free slot."""
    with transaction(book.db):
        row = running(book, token)
        group = row["group_name"]
        if names.count(group) != 1 or members < 0 or (pending is not None and pending < 0):
            raise StopRun("현재 그룹 이름과 실제 인원을 확인하세요.")
        if row["proposed"]:
            return dict(action="VERIFY", group=row["proposed"])
        sent = book.summary().get("신청완료", 0)
        free = None if pending is None else LIMIT - members - pending
        if full or members >= LIMIT or (free is not None and free <= 0):
            number = int(group.removeprefix("새그룹")) + 1
            occupied = {re.sub(r"\s+", "", name) for name in names}
            while f"새그룹{number}" in occupied:
                number += 1
            new = f"새그룹{number}"
            book.db.execute("UPDATE pc_daily SET proposed=?,slots=0 WHERE day=?", (new, book.day))
            return dict(action="CREATE", group=new)
        book.db.execute("UPDATE pc_daily SET slots=?,sent_at_count=? WHERE day=?", (free, sent, book.day))
        return dict(action="USE", group=group, remaining=free)


def confirm_group(book, token, name, names):
    with transaction(book.db):
        row = running(book, token)
        if not name or name != row["proposed"] or names.count(name) != 1:
            raise StopRun("네이버에서 생성한 그룹과 신청 창의 선택을 확인하세요.")
        book.db.execute("""UPDATE pc_daily SET group_name=?,proposed=NULL,slots=?,sent_at_count=?
                           WHERE day=?""", (name, LIMIT, book.summary().get("신청완료", 0), book.day))
        return dict(action="USE", group=name)


def check_group(book, token, name):
    """Called under the same write lock as the pre-click ledger update."""
    row = running(book, token)
    sent = book.summary().get("신청완료", 0)
    if row["proposed"] or name != row["group_name"] or row["sent_at_count"] is None:
        raise StopRun("신청 전 그룹을 확인하세요.")
    if row["slots"] is not None and sent - row["sent_at_count"] >= row["slots"]:
        raise StopRun("그룹의 현재 인원과 신청 중 인원을 다시 확인하세요.")
    if sent >= 115:
        raise StopRun("오늘의 자동 신청 목표 도달")


def finish(book, token, reason):
    with transaction(book.db):
        row = book.db.execute("SELECT * FROM pc_daily WHERE token=? AND state='running'", (token,)).fetchone()
        if not row:
            raise StopRun("진행 중인 실행이 없습니다.")
        total = book.db.execute("SELECT COUNT(*) FROM records WHERE day=? AND status='신청완료'",
                                (row["day"],)).fetchone()[0]
        state = "done" if total >= book.goal else "stopped"
        book.db.execute("UPDATE pc_daily SET state=?,ended_at=?,reason=?,token=NULL WHERE day=?",
                        (state, timestamp(), reason, row["day"]))
        return dict(action="FINISH", day=row["day"], sent=total, reason=reason)


def launch_desktop():
    windows = Path(os.environ["WINDIR"])
    listing = subprocess.check_output([windows / "System32/tasklist.exe", "/FO", "CSV", "/NH"],
                                      creationflags=subprocess.CREATE_NO_WINDOW).lower()
    if b'"chrome.exe"' not in listing:
        chrome = Path(os.environ["ProgramFiles"]) / "Google/Chrome/Application/chrome.exe"
        subprocess.Popen([chrome, "https://blog.naver.com/MyBlog.naver"])
    if b'"chatgpt.exe"' not in listing:
        subprocess.Popen([windows / "explorer.exe", APP_ID])


def main(argv=None):
    parser = argparse.ArgumentParser(description="Windows 로그인 하루 한 번 · 네이버 서로이웃")
    modes = parser.add_subparsers(dest="action", required=True)
    for name in ("login", "take", "status"):
        modes.add_parser(name)
    for name in ("group", "confirm-group", "finish"):
        p = modes.add_parser(name)
        p.add_argument("--token", required=True)
        if name == "finish":
            p.add_argument("--reason", required=True)
        else:
            p.add_argument("--names", nargs="+", required=True)
            if name == "group":
                p.add_argument("--members", type=int, required=True)
                p.add_argument("--pending", type=int)
                p.add_argument("--full", action="store_true")
            else:
                p.add_argument("--selected", required=True)
    args = parser.parse_args(argv)
    with closing(Ledger(STORE)) as book:
        prepare(book.db)
        if args.action in ("login", "take"):
            result = request(book, args.action)
            if result["action"] == "PENDING":
                launch_desktop()
        elif args.action == "group":
            result = plan_group(book, args.token, args.names, args.members, args.pending, args.full)
        elif args.action == "confirm-group":
            result = confirm_group(book, args.token, args.selected, args.names)
        elif args.action == "finish":
            result = finish(book, args.token, args.reason)
        else:
            result = dict(current(book) or {"state": "idle"})
            result.pop("token", None)
            result["counts"] = book.summary()
        if sys.stdout:
            print(json.dumps(dict(account=OWNER, date=book.day, **result), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        if sys.stderr:
            sys.exit(str(exc))
        STORE.mkdir(parents=True, exist_ok=True)
        with (STORE / "startup.log").open("a", encoding="utf-8") as log:
            print(timestamp(), type(exc).__name__, str(exc), file=log)
        sys.exit(1)
