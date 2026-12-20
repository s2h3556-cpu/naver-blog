"""PC-only browser workflow for the independent desktop runner and isolated tests."""
from __future__ import annotations

import re
import time
from contextlib import contextmanager
from urllib.parse import urlencode, urlsplit

from neighbor_core import OWNER, STORE, Post, Skip, StopRun, blog_ref, draft, latest

FORM = "https://blog.naver.com/BuddyAdd.naver?blogId="
HOME = "https://blog.naver.com/MyBlog.naver"


def classify(text):
    """Classify Naver UI feedback only. Never classify a blogger's post as a system message."""
    s = re.sub(r"\s+", "", text)
    if re.search(r"자동입력|보안문자|비정상적인접근|접근이제한|로봇이아닙|로그인(이필요|해주세요|후이용)|본인인증|captcha", s, re.I):
        raise StopRun("네이버 로그인 또는 인증 확인 필요")
    if re.search(r"(상대방?|해당블로그|이블로그|님[은의]).{0,35}(받을수있|받을수없|수신).{0,24}(초과|한도|제한|없)", s):
        raise Skip("제한")
    if re.search(r"(하루|오늘|일일|1일|금일).{0,30}(초과|한도|제한|더이상|신청할수없)|"
                 r"(이웃그룹|그룹에|그룹의).{0,30}(가득|초과|제한|더이상)|이용이제한|요청이너무많", s):
        raise StopRun("네이버 계정 또는 그룹 한도 도달")
    if re.search(r"이미서로이웃|서로이웃(관계)?(입니다|이에요|을맺고|을맺은|으로등록된)", s):
        raise Skip("서로이웃")
    if re.search(r"(이웃|이미).{0,10}(신청중|신청한상태|신청하신|신청을보낸|신청한블로그)|수락대기|신청취소|이미.{0,12}신청하였", s):
        raise Skip("신청중")
    if re.search(r"차단(된|한|했|하였|되|됐)|신청.{0,10}(받지않|받고있지않|받지못|거부|비허용|꺼두|사용하지않)", s):
        raise Skip("차단")
    if re.search(r"(상대|해당블로그|이블로그|님[은의]).{0,50}(초과|한도|제한|불가|할수없|받을수없|가득|5,?000)|"
                 r"(서로이웃|신청).{0,12}(제한된블로그|할수없는블로그|받을수없|받을수있는.{0,12}초과)", s):
        raise Skip("제한")
    if re.search(r"초과|한도|제한[되된됐]|더이상|신청할수없|오류가발생|잠시후다시|5,?000명.{0,8}(도달|채웠)", s):
        raise StopRun("제한 또는 오류 안내 확인 필요")


def verified_form(url, blog, *, step_two=False):
    """The desktop wizard can drop its query on navigation to the message step."""
    from urllib.parse import parse_qs
    try:
        u = urlsplit(url)
        if u.scheme != "https" or u.netloc != "blog.naver.com" or u.path != "/BuddyAdd.naver":
            return False
        return (step_two and not u.query) or parse_qs(u.query, keep_blank_values=True).get("blogId") == [blog]
    except ValueError:
        return False


def check_http(status):
    if status in (401, 403, 429) or status >= 500:
        raise StopRun(f"네이버 접근 중단 (HTTP {status})")
    if status >= 300:
        raise Skip("열람불가")


@contextmanager
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as play:
        context = play.chromium.launch_persistent_context(
            str(STORE / "ChromePC"), channel="chrome", headless=False, locale="ko-KR",
            viewport={"width": 1100, "height": 820}, service_workers="block")
        try:
            context.set_default_timeout(5000)
            context.set_default_navigation_timeout(15000)
            yield context
        finally:
            context.close()


def login():
    """Only the account owner enters credentials in the standalone Chrome window."""
    with browser() as context:
        page = context.pages[0] if context.pages else context.new_page()
        page.goto(HOME, wait_until="domcontentloaded")
        try:
            page.wait_for_event("close", timeout=600000)
        except Exception:
            if not page.is_closed():
                raise


class Naver:
    def __init__(self, context, stop):
        self.context = context
        self.stop = stop
        self.search = context.new_page()
        self.article = context.new_page()
        self.form = None
        self.identity = context.new_page()
        self.alerts = []
        self.article.on("dialog", self.dialog)

    def dialog(self, dialog):
        self.alerts.append(dialog.message)
        # Never accept an unexpected confirmation, prompt or navigation.
        dialog.dismiss()

    def guard(self):
        if self.stop():
            raise StopRun("사용자 중지")

    def visit(self, page, url):
        self.guard()
        response = page.goto(url, wait_until="domcontentloaded")
        if response is None:
            raise StopRun("페이지 응답 없음")
        check_http(response.status)
        if urlsplit(page.url).netloc in {"nid.naver.com", "auth.naver.com"}:
            raise StopRun("독립 실행용 Chrome 창에서 네이버 로그인을 확인하세요.")

    def account(self):
        try:
            self.visit(self.identity, HOME)
        except Skip as exc:
            raise StopRun("내 블로그 접속 실패") from exc
        try:
            actual = blog_ref(self.identity.url)[0]
        except ValueError:
            actual = ""
        if actual != OWNER:
            raise StopRun(f"현재 내 블로그가 {OWNER}인지 확인할 수 없습니다.")

    def discover(self, keywords):
        seen = {OWNER}
        for word in keywords:
            url = "https://search.naver.com/search.naver?" + urlencode(
                {"where": "blog", "query": word, "nso": "so:dd,p:all"})
            self.visit(self.search, url)
            if urlsplit(self.search.url).netloc != "search.naver.com":
                raise StopRun("검색 화면 확인 필요")
            stale = 0
            for turn in range(8):
                self.guard()
                self.search.wait_for_timeout(850)
                if self.search.locator("iframe[src*='captcha'], #captcha, input[name='captcha']").count():
                    raise StopRun("검색 화면 인증 필요")
                hrefs = self.search.locator("a[href*='blog.naver.com/']").evaluate_all(
                    "items => items.map(item => item.href)")
                if not hrefs:
                    classify(self.search.locator("body").inner_text()[:500])
                before = len(seen)
                for href in hrefs:
                    try:
                        blog, number = blog_ref(href)
                    except ValueError:
                        continue
                    if number and blog not in seen:
                        seen.add(blog)
                        yield blog
                stale = 0 if len(seen) > before else stale + 1
                if stale >= 2:
                    break
                self.search.mouse.wheel(0, 12000)

    def post(self, blog):
        self.guard()
        post = self.feed_post(blog)
        try:
            draft(post)
            return post
        except Skip as exc:
            if str(exc) != "본문부족":
                raise
        # A short RSS excerpt may contain only the author's greeting.
        page = self.context.new_page()
        try:
            self.visit(page, post.url)
            try:
                if blog_ref(page.url) != (blog, post.number):
                    raise Skip("최신글확인불가")
            except ValueError as exc:
                raise Skip("최신글확인불가") from exc
            paragraphs = self.content(page).locator(".se-main-container .se-text .se-text-paragraph:visible")
            text = "\n".join(paragraphs.all_inner_texts())
            return Post(blog, post.number, post.title, post.body + "\n" + text)
        finally:
            page.close()

    def feed_post(self, blog):
        res = self.context.request.get(f"https://rss.blog.naver.com/{blog}.xml",
                                       max_redirects=0, timeout=12000)
        try:
            check_http(res.status)
            return latest(res.body(), blog)
        finally:
            res.dispose()

    def feedback(self):
        for text in self.alerts:
            classify(text)
        if self.alerts:
            raise StopRun("신청 창의 안내 메시지 확인 필요")
        classify(self.form.locator("body").inner_text())

    @staticmethod
    def content(page):
        frame = page.frame(name="mainFrame")
        if frame is not None:
            if urlsplit(frame.url).netloc != "blog.naver.com":
                raise StopRun("PC 본문 프레임 주소가 다릅니다.")
            return frame
        return page

    def inspect(self, blog):
        """Open only the real button on the PC blog. Never synthesize a popup URL."""
        from playwright.sync_api import TimeoutError as BrowserTimeout
        if self.form and not self.form.is_closed():
            self.form.close()
        self.form = None
        self.alerts.clear()
        self.visit(self.article, f"https://blog.naver.com/{blog}")
        self.article.wait_for_load_state("load")
        if self.article.url.split("?")[0].rstrip("/") != f"https://blog.naver.com/{blog}":
            raise Skip("관계확인불가")
        content = self.content(self.article)
        if content.locator("a.btn_nb_both:visible").count():
            raise Skip("서로이웃")
        add = content.locator("a.btn_addbuddy:visible").filter(has_text="이웃추가")
        if not add.count():
            add = content.locator("a.btn_add_nb:visible").filter(has_text="이웃추가")
        if add.count() != 1:
            if content.get_by_role("link", name=re.compile(r"서로이웃\s*신청\s*중")).count():
                raise Skip("신청중")
            raise Skip("관계확인불가")
        try:
            with self.article.expect_popup(timeout=10000) as popup:
                add.click(timeout=8000)
            self.form = popup.value
        except BrowserTimeout as exc:
            for text in self.alerts:
                classify(text)
            raise StopRun("PC 이웃추가 팝업을 확인하세요.") from exc
        self.form.on("dialog", self.dialog)
        self.form.wait_for_load_state("domcontentloaded")
        self.feedback()
        if not verified_form(self.form.url, blog):
            raise StopRun("PC 신청 창 대상 주소가 다릅니다.")
        self.popup_url = self.form.url
        if not self.has_target(blog):
            raise StopRun("팝업에 표시된 상대 ID가 다릅니다.")
        self.mutual = self.form.get_by_role("radio", name="서로이웃", exact=True)
        if self.mutual.count() != 1:
            raise Skip("관계확인불가")
        if not self.mutual.is_enabled():
            raise Skip("차단")

    def has_target(self, blog):
        return self.form.locator("p strong:visible").filter(
            has_text=re.compile(r"^\s*" + re.escape(blog) + r"\s*$", re.I)).count() == 1

    def message_step(self, blog):
        return (verified_form(self.form.url, blog, step_two=True) and self.has_target(blog)
                and self.form.get_by_role("heading", name="서로이웃 신청", exact=True).count() == 1
                and self.form.locator("textarea#message:visible:enabled").count() == 1)

    def fill(self, blog, message):
        self.guard()
        if not verified_form(self.form.url, blog) or not self.has_target(blog):
            raise StopRun("첫 단계에서 신청 대상이 바뀌었습니다.")
        self.mutual.check(timeout=15000)
        self.feedback()
        if not self.mutual.is_checked() or self.form.get_by_role("radio", name="이웃", exact=True).is_checked():
            raise StopRun("서로이웃 선택을 확인할 수 없습니다.")
        self.button = self.form.get_by_role("button", name="다음", exact=True)
        if self.button.count() != 1:
            raise Skip("버튼확인불가")
        self.button.click(timeout=15000)
        self.form.wait_for_load_state("domcontentloaded")
        self.feedback()
        if not self.message_step(blog):
            raise Skip("문구란확인불가")
        self.box = self.form.locator("textarea#message:visible:enabled")
        maximum = self.box.get_attribute("maxlength")
        if maximum and maximum.isdigit() and len(message) > int(maximum):
            raise Skip("문구길이초과")
        self.box.fill(message)
        if self.button.count() != 1 or not self.button.is_enabled():
            raise Skip("버튼확인불가")

    def submit(self, blog, message, claim):
        self.account()
        self.guard()
        self.feedback()
        if (not self.message_step(blog) or not verified_form(self.popup_url, blog)
                or self.box.input_value() != message or self.button.count() != 1):
            raise StopRun("전송 직전 PC 신청 대상 또는 문구가 바뀌었습니다.")
        claim()
        self.button.click(timeout=15000)
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            if self.form.is_closed() or not verified_form(self.form.url, blog, step_two=True):
                return False
            self.feedback()
            text = re.sub(r"\s+", "", self.form.locator("body").inner_text())
            if (self.has_target(blog) and f"{blog}님에게서로이웃을신청하였습니다." in text
                    and not self.form.locator("textarea#message:visible").count()):
                return True
            self.form.wait_for_timeout(250)
        return False
