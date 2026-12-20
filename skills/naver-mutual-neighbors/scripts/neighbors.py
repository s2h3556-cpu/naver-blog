"""Run one KST day's work. The default command reads only the local ledger."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from contextlib import closing
from pathlib import Path

from neighbor_core import KEYWORDS, OWNER, STORE, KST, SKIPS, Ledger, Post, Skip, StopRun, blog_ref, declined
from daily import check_group, running, transaction
from naver_web import Naver, browser, login, verified_form


def pc_prepare(book, post_url, title, message):
    """Store a reviewed draft from the logged-in PC tab. No navigation or submission."""
    blog, number = blog_ref(post_url)
    post = Post(blog, number, title, "")
    if not number or post_url != post.url or not title.strip() or declined(post):
        raise StopRun("최신 PC 글 주소와 제목을 확인하세요.")
    if not 10 <= len(message) <= 200 or "서로이웃" not in message:
        raise StopRun("맞춤 신청 문구를 확인하세요.")
    book.db.execute("BEGIN IMMEDIATE")
    try:
        book.check()
        if book.active_one() or book.known(blog) or book.used() >= book.goal:
            raise StopRun("1건 테스트 진행 중, 기존 대상 또는 일일 목표 도달")
        book.db.execute("INSERT INTO records VALUES(?,?,?,?,?,?)",
                        (book.day, blog, "초안", post.url, title, message))
        book.db.commit()
    except BaseException:
        book.db.rollback()
        raise


def pc_claim(book, *, account, popup, post, message, permitted, approved, token=None, group=None):
    """Lock one checked PC popup before the connected Chrome session presses 다음."""
    if not (permitted and approved and account == OWNER):
        raise StopRun("자동화 허락, 전송 지시 및 내 블로그를 확인하세요.")
    blog, number = blog_ref(post)
    if not number or blog == OWNER or not verified_form(popup, blog):
        raise StopRun("PC 신청 대상과 최신 글 작성자가 다릅니다.")
    single = book.active_one()
    if single and single["blog"] != blog:
        raise StopRun("1건 테스트 대상이 아닙니다.")
    if single:
        book.goal = 1
    if not any(row["blog"] == blog and row["url"] == post and row["status"] == "초안"
               and row["message"] == message for row in book.rows()):
        raise StopRun("선택한 초안의 주소 또는 문구가 다릅니다.")
    if bool(token) != bool(group):
        raise StopRun("일일 실행 토큰과 그룹을 함께 지정하세요.")
    book.claim(blog, message, before_claim=(lambda: check_group(book, token, group)) if token else None)
    print("PC 전송중", blog)


def pc_skip(book, token, blog, reason, rejected=False):
    """Only an explicit refusal in the PC dialog can settle a rejected attempt."""
    with transaction(book.db):
        if rejected:
            if reason not in {"차단", "제한", "그룹가득"}:
                raise StopRun("신청 실패가 확인되지 않았습니다.")
            book.change(blog, "전송중", reason)
        running(book, token)
        if reason == "그룹가득":
            book.db.execute("UPDATE pc_daily SET slots=0 WHERE day=?", (book.day,))
        if not rejected:
            if reason not in SKIPS:
                raise StopRun("제외 사유를 확인하세요.")
            book.skip(blog, reason)


def pc_result(book, blog, sent_message=None, *, notice=None, relation=None):
    """An accepted request can leave 보낸신청 before the next read."""
    row = book.db.execute("""SELECT * FROM records WHERE blog=? AND status IN ('전송중','미확인')
                             ORDER BY day DESC LIMIT 1""", (blog,)).fetchone()
    if not row:
        raise StopRun("해당 대상의 전송중 기록이 없습니다.")
    if (notice == f"{blog}님에게 서로이웃을 신청하였습니다." and relation == "서로이웃"):
        source = "PC 신청 완료 화면 · 내가 추가한 이웃 · 서로이웃"
    elif sent_message and " ".join(sent_message.split()) == " ".join(row["message"].split()):
        source = "PC 보낸신청 · ID와 문구 일치"
    else:
        book.change(blog, row["status"], "미확인", row["day"])
        raise StopRun("PC 신청 결과 미확인. 재전송하지 마세요.")
    book.db.execute("BEGIN IMMEDIATE")
    try:
        book.change(blog, row["status"], "신청완료", row["day"])
        book.db.execute("INSERT INTO pc_receipts VALUES(?,?,?,?)",
                        (row["day"], blog, source, datetime.now(KST).isoformat(timespec="seconds")))
        book.db.commit()
    except BaseException:
        book.db.rollback()
        raise
    print(source, blog)


def batch(book, site, keywords, send, report, stop):
    book.check()
    single = book.active_one()
    if single:
        book.goal = 1
    if not keywords or not all(k.strip() for k in keywords):
        raise StopRun("검색어를 입력하세요.")

    def full():
        return (book.summary().get("신청완료", 0) if send else book.used()) >= book.goal

    if book.summary().get("신청완료", 0) >= book.goal:
        return
    site.account()

    def candidates():
        if single:
            yield single["blog"], True
            return
        for row in book.rows():
            if row["status"] == "초안":
                yield row["blog"], True
                if send and full():
                    return
        if not full():
            for blog in site.discover(keywords):
                if not book.known(blog):
                    yield blog, False
                if full():
                    return

    broken = 0
    for blog, refresh in candidates():
        if stop():
            raise StopRun("사용자 중지")
        book.check()
        report(f"{blog} · 신청 가능 여부와 최신 글 확인 중")
        claimed = False

        def claim():
            nonlocal claimed
            if stop():
                raise StopRun("사용자 중지")
            book.claim(blog, message)
            claimed = True

        try:
            site.inspect(blog)
            post = site.post(blog)
            if post.blog != blog:
                raise StopRun("글 작성자와 신청 대상이 다릅니다.")
            message = book.save(post, refresh=refresh)
            if send:
                site.fill(blog, message)
                if not site.submit(blog, message, claim):
                    raise StopRun(f"{blog} 전송 결과 미확인")
                book.change(blog, "전송중", "신청완료")
                claimed = False
            report(f"{blog} · {'신청완료' if send else '초안'} · 오늘 {book.used()}/{book.goal}")
            broken = 0
        except Skip as exc:
            reason = str(exc)
            if claimed:
                if reason not in {"차단", "제한"}:
                    raise StopRun("신청 결과 확인 필요") from exc
                book.change(blog, "전송중", reason)
                claimed = False
            else:
                book.skip(blog, reason)
            report(f"{blog} · {reason}")
            broken = broken + 1 if reason in {"관계확인불가", "버튼확인불가", "문구란확인불가", "피드오류", "열람불가"} else 0
            if broken >= 4:
                raise StopRun("화면 또는 피드 확인이 연속으로 실패했습니다. 형식을 점검하세요.")
        finally:
            if claimed:
                book.change(blog, "전송중", "미확인")


def online(book, keywords, *, permitted=False, send=False, approved=False, report=print, stop=lambda: False):
    if not permitted:
        raise StopRun("네이버의 자동 검색·수집 및 해당 작업에 대한 사전 허락이 필요합니다.")
    if send and not approved:
        raise StopRun("실제 신청 전송이 승인되지 않았습니다.")
    book.check()
    if stop():
        return
    try:
        with browser() as ctx:
            batch(book, Naver(ctx, stop), keywords, send, report, stop)
    except StopRun as exc:
        if "한도 도달" in str(exc) or "HTTP 429" in str(exc):
            book.pause(str(exc))
        raise
    except Skip as exc:
        raise StopRun("검색 화면에 접속할 수 없습니다.") from exc


def resolve(book, blog, result):
    row = book.db.execute("SELECT * FROM records WHERE blog=? AND status IN ('전송중','미확인')",
                          (blog,)).fetchone()
    if not row or result not in ("신청완료", "제외"):
        raise ValueError("확인할 기록이 없습니다.")
    book.change(blog, row["status"], result, row["day"])


def main(argv=None):
    parser = argparse.ArgumentParser(description="네이버 서로이웃 도우미")
    parser.add_argument("action", choices=["status", "list", "import", "login", "preview", "send", "resolve",
                                           "pc-prepare", "pc-claim", "pc-result", "pc-skip"],
                        nargs="?", default="status")
    parser.add_argument("--goal", type=int, default=115)
    parser.add_argument("--keyword", action="append")
    parser.add_argument("--csv", type=Path)
    parser.add_argument("--blog")
    parser.add_argument("--account")
    parser.add_argument("--popup")
    parser.add_argument("--daily-token")
    parser.add_argument("--group")
    parser.add_argument("--reason", choices=sorted(SKIPS | {"그룹가득"}))
    parser.add_argument("--rejected", action="store_true", help="PC 팝업에서 최종 신청 실패가 명확한 경우만")
    parser.add_argument("--post")
    parser.add_argument("--title")
    parser.add_argument("--message")
    parser.add_argument("--notice")
    parser.add_argument("--relation", choices=["서로이웃"])
    parser.add_argument("--result", choices=["신청완료", "제외"])
    parser.add_argument("--naver-permission", action="store_true", help="네이버 사전 허락이 있는 범위만")
    parser.add_argument("--confirm-send", action="store_true", help="이 실행의 실제 전송 승인")
    args = parser.parse_args(argv)
    if args.action == "login":
        login()
        return
    with closing(Ledger(STORE, args.goal)) as book:
        if args.action == "pc-prepare":
            if not all((args.title, args.post, args.message)):
                parser.error("--post --title --message가 필요합니다.")
            pc_prepare(book, args.post, args.title, args.message)
        elif args.action == "pc-claim":
            if not all((args.popup, args.post, args.message, args.account)):
                parser.error("--account --popup --post --message가 필요합니다.")
            pc_claim(book, account=args.account, popup=args.popup, post=args.post, message=args.message,
                     permitted=args.naver_permission, approved=args.confirm_send,
                     token=args.daily_token, group=args.group)
        elif args.action == "pc-skip":
            if not all((args.blog, args.daily_token, args.reason)):
                parser.error("--blog --daily-token --reason이 필요합니다.")
            pc_skip(book, args.daily_token, blog_ref(args.blog)[0], args.reason, args.rejected)
        elif args.action == "pc-result":
            if not args.blog:
                parser.error("--blog가 필요합니다.")
            pc_result(book, blog_ref(args.blog)[0], args.message, notice=args.notice, relation=args.relation)
        elif args.action == "import":
            if not args.csv:
                parser.error("--csv 파일 경로가 필요합니다.")
            book.import_csv(args.csv)
        elif args.action == "resolve":
            if not args.blog or not args.result:
                parser.error("--blog 와 --result 가 필요합니다.")
            resolve(book, blog_ref(args.blog)[0], args.result)
        elif args.action in {"preview", "send"}:
            online(book, args.keyword or KEYWORDS, permitted=args.naver_permission,
                   send=args.action == "send", approved=args.confirm_send)
        elif args.action == "list":
            details = book.db.execute("""SELECT records.*, source AS verification, checked_at
                FROM records LEFT JOIN pc_receipts USING(day,blog) WHERE day=? ORDER BY records.rowid""",
                (book.day,)).fetchall()
            print(json.dumps([dict(row) for row in details], ensure_ascii=False, indent=2))
            return
        single = book.active_one() if args.action == "status" else None
        if single:
            book.goal = 1
        print(json.dumps({"블로그": OWNER, "한국날짜": book.day, "목표": book.goal,
                          "1건테스트": single["blog"] if single else None, "집계": book.summary(),
                          "추가필요": max(0, book.goal-book.used()), "중지사유": book.stopped()}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, StopRun, OSError) as exc:
        sys.exit(str(exc))
