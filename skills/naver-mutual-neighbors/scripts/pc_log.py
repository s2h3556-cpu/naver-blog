"""Temporary, loopback-only record form for the current PC run. No Naver access."""
import html
import json
import secrets
import sys
import time
from contextlib import closing
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

from daily import running
from neighbors import Ledger, STORE, OWNER, StopRun, blog_ref, pc_claim, pc_prepare, pc_result, pc_skip


def record(book, token, item):
    action = item["action"]
    blog, number = blog_ref(item["id"])
    if blog == OWNER or number or blog != item["id"]:
        raise ValueError("블로그 ID 확인 필요")
    if action == "결과":
        unfinished = book.db.execute("SELECT blog FROM records WHERE day=? AND status='전송중'",
                                     (book.day,)).fetchone()
        if not unfinished or unfinished[0] != blog:
            raise StopRun("전송중인 대상과 불일치")
        pc_result(book, blog, item["receipt"])
        return f"신청완료 {blog}"
    running(book, token)
    if book.known(blog):
        return f"기존 대상 {blog}"
    if action == "제외":
        pc_skip(book, token, blog, item["reason"])
        return f"제외 {blog}"
    if action != "기록" or blog_ref(item["url"])[0] != blog:
        raise ValueError("현재 글 확인 필요")
    pc_prepare(book, item["url"], item["title"], item["message"])
    pc_claim(book, account=item["account"], popup=item["popup"], post=item["url"],
             message=item["message"], permitted=True, approved=True, token=token, group=item["group"])
    return f"PC 전송중 {blog}"


def serve(book, token):
    running(book, token)
    csrf = secrets.token_hex(24)
    class Form(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            if self.path != "/" or self.headers.get("Host") != host:
                return self.send_error(404)
            self.show("준비")

        def do_POST(self):
            if (self.path != "/" or self.headers.get("Host") != host or
                    self.headers.get("Origin") != address or self.headers.get("Sec-Fetch-Site") != "same-origin"):
                return self.send_error(403)
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length < 20000:
                    return self.send_error(413)
                data = parse_qs(self.rfile.read(length).decode())
                if data.get("key") != [csrf]:
                    return self.send_error(403)
                if data.get("finish"):
                    self.server.done = True
                    return self.show("기록 창 종료")
                msg = record(book, token, json.loads(data["entry"][0]))
            except (StopRun, ValueError, TypeError, KeyError, IndexError) as exc:
                msg = "확인 필요 " + str(exc)
            self.show(msg)

        def show(self, msg):
            count = book.summary().get("신청완료", 0)
            body = f"""<!doctype html><html lang="ko"><meta charset="utf-8">
            <title>서로이웃 신청 기록</title>
            <style>body{{font:17px/1.6 'Malgun Gothic',sans-serif;margin:5vh auto;width:min(88%,660px);color:#183447}}
            h2{{color:#007055}}textarea{{box-sizing:border-box;width:100%;padding:12px;font:15px/1.6 sans-serif}}
            button{{margin:10px 12px 0 0;padding:8px 18px;background:#226056;color:white;border:0;border-radius:5px}}
            </style><h1>서로이웃 신청 기록</h1><p>{book.day} · {OWNER} · 오늘 {count} / {book.goal}건</p>
            <h2>{html.escape(msg)}</h2><p>이 PC에만 저장합니다. 실제 신청은 Chrome의 네이버 신청 창에서 진행합니다.</p>
            <form method="post"><input type="hidden" name="key" value="{csrf}">
            <label>신청 기록<textarea name="entry" rows="8"></textarea></label>
            <button>기록 저장</button><button name="finish" value="1">기록 창 종료</button></form></html>""".encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with HTTPServer(("127.0.0.1", 0), Form) as app:
        host = f"127.0.0.1:{app.server_port}"
        address = "http://" + host
        print(address, flush=True)
        app.timeout, app.done = 2, False
        end = time.monotonic() + 7200
        while not app.done and time.monotonic() < end:
            app.handle_request()


if __name__ == "__main__":
    with closing(Ledger(STORE)) as ledger:
        serve(ledger, sys.stdin.readline().strip())
