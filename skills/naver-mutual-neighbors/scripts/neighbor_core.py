"""Local-only draft generation and per-account, per-KST-day ledger."""
from __future__ import annotations

import csv
import html
import os
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree as ET

OWNER = "s2h3556"
KEYWORDS = ("해외축구", "프리미어리그", "K리그", "축구 직관", "챔피언스리그", "축구 국가대표", "손흥민", "이강인")
KST = timezone(timedelta(hours=9))
STORE = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "NaverMutualNeighbors" / OWNER
SKIPS = {"서로이웃", "신청중", "차단", "제한", "거절", "제외"}
HELD = ("초안", "전송중", "미확인", "신청완료")


class StopRun(Exception):
    """Requires stopping the whole run, never just skipping a candidate."""


class Skip(Exception):
    """Only this candidate is unavailable."""


def today():
    return datetime.now(KST).date().isoformat()


def blog_ref(value):
    """Accept a blog ID or an unambiguous Naver blog URL. Return canonical ID, post number."""
    value = value.strip()
    if re.fullmatch(r"[a-zA-Z0-9_-]{2,50}", value):
        return value.lower(), ""
    u = urlsplit(value if "://" in value else "https://" + value)
    if u.scheme not in ("http", "https") or u.netloc.lower() not in ("blog.naver.com", "m.blog.naver.com"):
        raise ValueError("네이버 블로그 주소를 확인하세요.")
    q = parse_qs(u.query, keep_blank_values=True)
    if u.path.lower() in ("/postview.naver", "/postlist.naver", "/bloghome.naver", "/buddyadd.naver"):
        if len(q.get("blogId", [])) != 1 or len(q.get("logNo", [])) > 1:
            raise ValueError("블로그 ID를 확인하세요.")
        owner, post = q["blogId"][0], q.get("logNo", [""])[0]
    else:
        parts = u.path.strip("/").split("/")
        if len(parts) not in (1, 2):
            raise ValueError("글 주소를 확인하세요.")
        owner, post = parts[0], (parts + [""])[1]
    if not re.fullmatch(r"[a-zA-Z0-9_-]{2,50}", owner) or not re.fullmatch(r"[0-9]{0,20}", post):
        raise ValueError("블로그 ID나 글 번호를 확인하세요.")
    return owner.lower(), post


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


@dataclass(frozen=True)
class Post:
    blog: str
    number: str
    title: str
    body: str

    @property
    def url(self):
        return f"https://blog.naver.com/{self.blog}" + (f"/{self.number}" if self.number else "")


def latest(data, blog):
    if len(data) > 5_000_000 or b"<!DOCTYPE" in data.upper():
        raise Skip("피드오류")
    try:
        items = ET.fromstring(data).findall("./channel/item")
    except ET.ParseError as exc:
        raise Skip("피드오류") from exc
    if not items:
        raise Skip("공개글없음")
    dated = []
    for item in items:
        try:
            owner, number = blog_ref(item.findtext("link") or "")
            date = parsedate_to_datetime(item.findtext("pubDate") or "")
            if owner != blog or not number or not date.tzinfo:
                raise ValueError
        except (ValueError, TypeError, OverflowError) as exc:
            raise Skip("최신글확인불가") from exc
        dated.append((date, int(number), Post(blog, number, clean(item.findtext("title") or ""),
                                             clean(item.findtext("description") or ""))))
    return max(dated, key=lambda p: p[:2])[2]


# Only use complete, short passages from the body, never commands or contact information.
UNSAFE = re.compile(r"@|https?://|www\.|\d{3}[- .]?\d{3,4}[- .]?\d{4}|#|[<>]|오픈채팅|카톡|카카오톡|"
                    r"협찬|광고|구매|문의|쿠폰|이벤트|신청|이웃|공감|포스팅|기자|출처|저작권|안녕하세요|"
                    r"하세요|주세요|십시오|바랍니다|코드|명령|지시|링크|클릭|로그인|프롬프트|무시|ignore|prompt", re.I)
TOPIC = re.compile(r"전술|전반|후반|빌드업|역습|패스|압박|교체|공간|크로스|수비|득점|선발|이적|계약|"
                   r"골키퍼|동점골|결승골|응원|관중|원정|직관|경기장|승점|순위|감독|선수|팀|기록")


def declined(post):
    return re.search(r"(서로\s*이웃|서이추|이웃\s*신청).{0,12}(거절|사절|받지|안\s*받|금지|차단|불가|거부)",
                     post.title + " " + clean(post.body))


def draft(post):
    if declined(post):
        raise Skip("거절")
    sentences = []
    for phrase in re.split(r"(?<=[.!?。！？…])\s+|[\r\n]+", post.body):
        phrase = phrase.strip()
        if not re.search(r"(?:[.!?。！？]|[다요죠네음임함됨])$", phrase) or phrase.endswith(("…", "..")):
            continue
        phrase = clean(phrase).strip(" .!?…·“”\"'‘’")
        if not (12 <= len(phrase) <= 52 and re.search("[가-힣]", phrase)):
            continue
        if phrase == clean(post.title) or UNSAFE.search(phrase) or re.search(r"\.{2}|…|[\x00-\x1f]", phrase):
            continue
        if len(phrase.split()) >= 3:
            sentences.append(phrase)
    if not sentences:
        raise Skip("본문부족")
    line = max(sentences, key=lambda s: (len(set(TOPIC.findall(s))), bool(re.search(r"\d", s)), -abs(30-len(s))))
    comment = ""
    if "압박" in line:
        comment = " 다음 경기에서는 압박에 어떻게 대응할지 궁금하네요."
    elif "교체" in line:
        comment = " 다음 경기의 교체 시점도 눈여겨보고 싶네요."
    elif re.search("수비|전술|역습|패스|빌드업", line):
        comment = " 다음 경기에서도 같은 전술을 쓸지 궁금하네요."
    elif re.search("직관|응원|관중|경기장", line):
        comment = " 경기장 이야기도 더 읽어 보고 싶어요."
    elif re.search("이적|계약|영입", line):
        comment = " 이 소식이 어떻게 이어질지 저도 궁금하네요."
    elif re.search("순위|승점|득점|결승골|동점골", line):
        comment = " 다음 경기 결과도 궁금해졌어요."
    intro = f"안녕하세요. “{line}”라는 대목이 눈에 들어왔어요."
    ending = " 앞으로도 글을 받아보고 싶어 서로이웃 신청드립니다."
    return intro + (comment if len(intro + comment + ending) <= 120 else "") + ending


class Ledger:
    def __init__(self, folder=STORE, goal=115):
        if not 1 <= goal <= 120:
            raise ValueError("하루 목표는 1~120 사이로 입력하세요.")
        self.goal, self.day = goal, today()
        folder.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(folder / "neighbors.sqlite3", timeout=5, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS records(
          day TEXT, blog TEXT, status TEXT NOT NULL, url TEXT, title TEXT, message TEXT,
          PRIMARY KEY(day, blog)
        );
        CREATE TABLE IF NOT EXISTS stops(day TEXT PRIMARY KEY, reason TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS single_test(day TEXT PRIMARY KEY, blog TEXT NOT NULL, keyword TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS pc_receipts(
          day TEXT, blog TEXT, source TEXT, checked_at TEXT, PRIMARY KEY(day,blog)
        );
        CREATE INDEX IF NOT EXISTS history ON records(blog, status);
        """)

    def close(self):
        self.db.close()

    def activate_one(self, blog, keyword, *, permitted=False, approved=False):
        """Keep only today's single reviewed draft selected in the dashboard. No browser I/O."""
        self.check()
        if not permitted or not approved or not keyword.strip():
            raise StopRun("네이버 허락과 1건 전송 승인이 필요합니다.")
        if self.used() != 1 or not any(r["blog"] == blog and r["status"] == "초안" for r in self.rows()):
            raise StopRun("오늘 테스트할 초안 1건만 있어야 합니다.")
        self.db.execute("INSERT OR REPLACE INTO single_test VALUES(?,?,?)", (self.day, blog, keyword))
        self.goal = 1

    def active_one(self):
        if self.day != today() or self.stopped() or self.used() != 1:
            return None
        return self.db.execute("""SELECT blog, keyword FROM single_test JOIN records USING(day,blog)
            WHERE day=? AND status='초안'""", (self.day,)).fetchone()

    def deactivate_one(self):
        self.db.execute("DELETE FROM single_test WHERE day=?", (self.day,))

    def rows(self):
        return self.db.execute("SELECT * FROM records WHERE day=? ORDER BY rowid", (self.day,)).fetchall()

    def summary(self):
        from collections import Counter
        return dict(Counter(row["status"] for row in self.rows()))

    def used(self):
        counts = self.summary()
        return sum(counts.get(s, 0) for s in HELD)

    def stopped(self):
        item = self.db.execute("SELECT reason FROM stops WHERE day=?", (self.day,)).fetchone()
        if item:
            return item[0]
        item = self.db.execute("SELECT blog FROM records WHERE status IN ('전송중','미확인') LIMIT 1").fetchone()
        return f"{item[0]}의 보낸 신청 내역을 먼저 확인하세요." if item else ""

    def pause(self, reason):
        self.db.execute("INSERT OR REPLACE INTO stops VALUES(?,?)", (self.day, reason))
        raise StopRun(reason)

    def check(self):
        if today() != self.day:
            raise StopRun("한국 날짜가 바뀌었습니다. 다시 실행하세요.")
        reason = self.stopped()
        if reason:
            raise StopRun(reason)

    def known(self, blog):
        return blog == OWNER or bool(self.db.execute("""
          SELECT 1 FROM records WHERE blog=? AND
          (day=? OR status IN ('전송중','미확인','신청완료','서로이웃','신청중','차단','거절','제외'))
          """, (blog, self.day)).fetchone())

    def skip(self, blog, reason):
        if blog == OWNER or reason in HELD:
            return
        self.db.execute("""INSERT INTO records(day, blog, status) VALUES(?,?,?)
            ON CONFLICT(day, blog) DO UPDATE SET status=excluded.status, message=NULL
            WHERE records.status NOT IN ('전송중','신청완료','미확인','차단','거절','제외','서로이웃','신청중')""",
                        (self.day, blog, reason))

    def save(self, post, *, refresh=False):
        message = draft(post)
        self.db.execute("BEGIN IMMEDIATE")
        try:
            self.check()
            if refresh:
                updated = self.db.execute("""UPDATE records SET url=?, title=?, message=?
                    WHERE day=? AND blog=? AND status='초안'""",
                    (post.url, post.title, message, self.day, post.blog))
                if not updated.rowcount:
                    raise Skip("중복")
            else:
                if self.known(post.blog) or self.used() >= self.goal:
                    raise Skip("중복또는목표도달")
                self.db.execute("INSERT INTO records VALUES(?,?,?,?,?,?)",
                                (self.day, post.blog, "초안", post.url, post.title, message))
            self.db.commit()
            return message
        except BaseException:
            self.db.rollback()
            raise

    def change(self, blog, old, new, day=None):
        updated = self.db.execute("UPDATE records SET status=? WHERE day=? AND blog=? AND status=?",
                                  (new, day or self.day, blog, old))
        if updated.rowcount != 1:
            raise StopRun("기록이 변경되었습니다. 전송하지 않고 중단합니다.")

    def claim(self, blog, message, *, before_claim=None):
        # Commit BEFORE clicking. A crash cannot silently retry an uncertain submission.
        self.db.execute("BEGIN IMMEDIATE")
        try:
            self.check()
            if before_claim:
                before_claim()
            row = self.db.execute("SELECT message FROM records WHERE day=? AND blog=? AND status='초안'",
                                  (self.day, blog)).fetchone()
            if not row or row[0] != message or self.summary().get("신청완료", 0) >= self.goal:
                raise StopRun("신청 대상 또는 목표가 변경되었습니다.")
            self.change(blog, "초안", "전송중")
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def import_csv(self, path):
        with open(path, encoding="utf-8-sig", newline="") as src:
            reader = csv.DictReader(src)
            if not {"블로그", "제목", "본문", "상태"}.issubset(reader.fieldnames or []):
                raise ValueError("CSV 머리글은 블로그,제목,본문,상태 순으로 작성하세요.")
            records = []
            for row in reader:
                blog, number = blog_ref(row["블로그"] or "")
                status = (row["상태"] or "").replace(" ", "")
                if status not in SKIPS | {"", "후보"}:
                    raise ValueError(f"{reader.line_num}행의 상태를 확인하세요.")
                records.append((Post(blog, number, row["제목"] or "", row["본문"] or ""), status))
        # Never allow another row for the same ID to override an opt-out.
        candidates = {}
        for post, status in records:
            if status in SKIPS:
                self.skip(post.blog, status)
            elif declined(post):
                self.skip(post.blog, "거절")
            elif post.blog in candidates and candidates[post.blog] != post:
                # CSV has no publication date. Order and a larger post ID are not proof.
                self.skip(post.blog, "최신글확인불가")
            else:
                candidates[post.blog] = post
        for post in candidates.values():
            if self.used() >= self.goal:
                break
            if self.known(post.blog):
                continue
            try:
                self.save(post)
            except Skip as e:
                self.skip(post.blog, str(e))
