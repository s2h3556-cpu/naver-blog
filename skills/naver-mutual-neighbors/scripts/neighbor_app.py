"""Windows dashboard. Scheduling is opt-in and ends when the window closes."""
import queue
import threading
import tkinter as tk
import webbrowser
from contextlib import closing
from datetime import datetime, timedelta
from tkinter import filedialog, messagebox, ttk

from neighbor_core import KEYWORDS, KST, OWNER, STORE, Ledger, Post, Skip, StopRun, blog_ref, today
from neighbors import login, online, resolve


def next_time(text, now):
    clock = datetime.strptime(text, "%H:%M").time()
    target = datetime.combine(now.date(), clock, KST)
    return target if target > now else target + timedelta(days=1)


class App:
    def __init__(self, root, folder=STORE):
        self.root, self.folder = root, folder
        self.book = Ledger(folder)
        self.single = self.book.active_one()
        if self.single:
            self.book.goal = 1
        self.events, self.stop = queue.Queue(), threading.Event()
        self.running = self.plan = self.selected = None
        self.rows = {}
        self.goal = tk.StringVar(value=str(self.book.goal))
        self.query = tk.StringVar(value=self.single["keyword"] if self.single else ", ".join(KEYWORDS))
        self.when = tk.StringVar(value="09:00")
        self.permission = tk.BooleanVar(value=bool(self.single))
        self.send = tk.BooleanVar(value=bool(self.single))
        self.note = tk.StringVar(value="최신 글을 직접 추가하거나 자동 실행 탭에서 후보를 찾으세요.")
        self.schedule = tk.StringVar(value="예약 없음")
        root.title("서로이웃 도우미")
        root.geometry("1010x670")
        root.minsize(960, 610)
        root.configure(bg="#f1f5f7")
        root.option_add("*Font", ("맑은 고딕", 10))
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(".", font=("맑은 고딕", 10), background="#f1f5f7", foreground="#163447")
        style.configure("Treeview", rowheight=32, background="white", fieldbackground="white")
        style.map("Treeview", background=[("selected", "#d3f1e6")], foreground=[("selected", "#073c33")])
        style.configure("Treeview.Heading", padding=6, background="#e5edef")
        style.configure("TButton", padding=(10, 6), background="#ffffff")
        style.configure("Go.TButton", background="#006e55", foreground="white")
        style.map("Go.TButton", background=[("active", "#075446")])
        style.configure("TNotebook.Tab", padding=(18, 8))
        head = tk.Frame(root, bg="#0a2a3c", padx=22, pady=15)
        head.pack(fill="x")
        tk.Label(head, text="서로이웃 도우미", bg="#0a2a3c", fg="white",
                 font=("맑은 고딕", 16, "bold")).pack(side="left")
        tk.Label(head, text=OWNER, bg="#0a2a3c", fg="#84deba").pack(side="left", padx=14)
        self.counts = tk.Label(head, bg="#0a2a3c", fg="white", font=("맑은 고딕", 11))
        self.counts.pack(side="right")
        bottom = ttk.Frame(root, padding=(18, 10))
        bottom.pack(fill="x", side="bottom")
        ttk.Button(bottom, text="실행·예약 중지", command=self.cancel).pack(side="right")
        ttk.Label(bottom, textvariable=self.note, wraplength=700).pack(side="left")
        self.tabs = ttk.Notebook(root)
        self.tabs.pack(fill="both", expand=True, padx=18, pady=(16, 0))
        self.list_tab = ttk.Frame(self.tabs, padding=14)
        self.auto_tab = ttk.Frame(self.tabs, padding=20)
        self.tabs.add(self.list_tab, text="오늘의 후보와 기록")
        self.tabs.add(self.auto_tab, text="독립 실행 · Chrome PC")
        self.make_list()
        self.make_controls()
        self.refresh()
        if self.single:
            self.tree.selection_set(self.single["blog"])
            self.note.set(f"오늘 1건 테스트 · {self.single['blog']} · 자동 검색과 신청 선택됨 · 전송 전")
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(400, self.tick)

    def make_list(self):
        top = ttk.Frame(self.list_tab)
        top.pack(fill="x", pady=(0, 10))
        ttk.Button(top, text="최신 글 직접 추가", style="Go.TButton", command=self.add).pack(side="left")
        ttk.Button(top, text="CSV 불러오기", command=self.load).pack(side="left", padx=8)
        ttk.Button(top, text="새로고침", command=self.refresh).pack(side="right")
        ttk.Label(top, text="직접 추가한 블로그의 이웃 관계는 네이버에서 확인하세요.").pack(side="left")
        actions = ttk.Frame(self.list_tab)
        actions.pack(fill="x", side="bottom", pady=(9, 0))
        for title, cmd in (("글 열기", self.open_post), ("문구 복사", self.copy),
                           ("보낸 신청 기록", lambda: self.mark("신청완료")),
                           ("서로이웃", lambda: self.mark("서로이웃")), ("신청 중", lambda: self.mark("신청중")),
                           ("차단", lambda: self.mark("차단")), ("상대 한도", lambda: self.mark("제한")),
                           ("제외", lambda: self.mark("제외"))):
            ttk.Button(actions, text=title, command=cmd).pack(side="left", padx=(0, 5))
        self.message = tk.Text(self.list_tab, height=3, wrap="word", padx=12, pady=9,
                               relief="flat", font=("맑은 고딕", 11), fg="#123846")
        self.message.pack(fill="x", side="bottom")
        ttk.Label(self.list_tab, text="신청 문구   ·   복사 전 수정 가능", padding=(0, 9)).pack(side="bottom", anchor="w")
        table = ttk.Frame(self.list_tab)
        table.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(table, show="headings", selectmode="browse", columns=("blog", "state", "title"))
        for column, label, width in (("blog", "블로그", 175), ("state", "상태", 130), ("title", "최신 글", 490)):
            self.tree.heading(column, text=label, anchor="w")
            self.tree.column(column, width=width, stretch=column == "title")
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(fill="y", side="right")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.select)

    def make_controls(self):
        f = self.auto_tab
        ttk.Label(f, text="Chrome PC에서 검색과 신청", font=("맑은 고딕", 14, "bold")).pack(anchor="w")
        ttk.Label(f, text="현재 로그인된 Chrome은 Codex에서 ‘서로이웃 신청’으로 이용합니다. 이 탭은 별도 Chrome 프로필을 씁니다.").pack(anchor="w")
        ttk.Label(f, text="검색어는 쉼표로 구분합니다. 중복과 신청 불가 대상은 목표에서 제외합니다.").pack(anchor="w", pady=7)
        ttk.Entry(f, textvariable=self.query).pack(fill="x", ipady=5)
        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=14)
        ttk.Label(bar, text="하루 목표").pack(side="left")
        ttk.Spinbox(bar, from_=1, to=120, textvariable=self.goal, width=5).pack(side="left", padx=10)
        ttk.Label(bar, text="곳   ·   한국 시간 기준, 최대 120곳").pack(side="left")
        ttk.Button(bar, text="독립 실행용 Chrome 로그인", command=self.sign_in).pack(side="right")
        ttk.Separator(f).pack(fill="x", pady=6)
        ttk.Label(f, text="네이버는 자동 검색·수집·소통에 사전 허락을 요구합니다. 허락 범위 안에서만 실행하세요.",
                  foreground="#94431e").pack(anchor="w", pady=8)
        ttk.Checkbutton(f, variable=self.permission, text="선택한 작업에 네이버의 사전 허락을 받았습니다.",
                        command=self.unarm).pack(anchor="w")
        ttk.Checkbutton(f, variable=self.send, text="최신 공개 글로 문구를 다시 만들고 실제 서로이웃 신청까지 보냅니다.",
                        command=self.unarm).pack(anchor="w", pady=7)
        ttk.Label(f, text="두 번째 항목을 끄면 초안만 준비합니다. 본인 한도·인증·결과 미확인 시 실행이 멈춥니다.").pack(anchor="w")
        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=16)
        ttk.Button(bar, text="지금 실행", style="Go.TButton", command=lambda: self.start(False)).pack(side="left")
        ttk.Label(bar, text="매일").pack(side="left", padx=(24, 6))
        ttk.Entry(bar, width=7, textvariable=self.when).pack(side="left", ipady=4)
        ttk.Button(bar, text="예약 시작", command=lambda: self.start(True)).pack(side="left", padx=8)
        ttk.Label(bar, textvariable=self.schedule, foreground="#006e55").pack(side="left")
        ttk.Label(f, text="예약은 이 창을 열어 둔 동안만 유지됩니다. 예약 후 설정을 바꾸면 다시 예약하세요.").pack(anchor="w")
        for var in (self.goal, self.query, self.when):
            var.trace_add("write", lambda *_: self.unarm())

    def refresh(self):
        if self.single and not self.book.active_one():
            self.unarm()
        if self.book.day != today():
            self.book.close()
            self.book = Ledger(self.folder)
        pending = self.book.db.execute("SELECT * FROM records WHERE day<>? AND status IN ('미확인','전송중')",
                                       (self.book.day,)).fetchall()
        records = pending + self.book.rows()
        self.rows = {r["blog"]: r for r in records}
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for r in records:
            self.tree.insert("", "end", iid=r["blog"], values=(r["blog"], r["status"], r["title"] or "—"))
        if selected and selected[0] in self.rows:
            self.tree.selection_set(selected[0])
            self.tree.see(selected[0])
        self.select()
        counts = self.book.summary()
        self.counts.configure(text=f"{self.book.day}     초안 {counts.get('초안', 0)}     신청 완료 {counts.get('신청완료', 0)}"
                                   f"     제외 {sum(counts.values()) - self.book.used()}")
        if self.book.stopped():
            self.note.set(self.book.stopped())

    def select(self, *_):
        keys = self.tree.selection()
        self.selected = self.rows.get(keys[0]) if keys else None
        self.message.delete("1.0", "end")
        if self.selected:
            self.message.insert("1.0", self.selected["message"] or "")

    def add(self):
        if self.running:
            return
        win = tk.Toplevel(self.root)
        win.title("최신 공개 글 추가")
        win.transient(self.root)
        win.grab_set()
        fields = []
        for title in ("블로그 ID 또는 최신 글 주소", "글 제목", "본문 일부   ·   완전한 문장으로 입력하세요"):
            ttk.Label(win, text=title).pack(anchor="w", padx=16, pady=(10, 3))
            box = tk.Text(win, width=64, height=6 if len(fields)==2 else 1, wrap="word")
            box.pack(padx=16, ipady=5)
            fields.append(box)

        def save():
            try:
                value, title, body = [box.get("1.0", "end").strip() for box in fields]
                blog, number = blog_ref(value)
                self.sync_goal()
                self.book.save(Post(blog, number, title, body))
                win.destroy()
                self.refresh()
                self.tree.selection_set(blog)
                self.tree.see(blog)
                self.note.set("초안 저장 완료 · 전송하지 않았습니다.")
            except (ValueError, StopRun, Skip) as exc:
                messagebox.showinfo("추가할 수 없습니다", str(exc), parent=win)

        ttk.Button(win, text="문구 만들기", command=save).pack(pady=14)
        fields[0].focus_set()

    def sync_goal(self):
        if not self.goal.get().isdigit() or not 1 <= int(self.goal.get()) <= 120:
            raise ValueError("목표를 1~120 사이로 입력하세요.")
        self.book.goal = int(self.goal.get())

    def load(self):
        if self.running:
            return
        path = filedialog.askopenfilename(filetypes=[("CSV 파일", "*.csv")])
        if path:
            try:
                self.sync_goal()
                self.book.import_csv(path)
                self.note.set("가져오기 완료 · 초안만 저장했습니다.")
            except (OSError, ValueError, StopRun) as exc:
                self.note.set(str(exc))
            self.refresh()

    def open_post(self):
        if self.selected:
            webbrowser.open(self.selected["url"] or "https://blog.naver.com/" + self.selected["blog"])

    def copy(self):
        value = self.message.get("1.0", "end").strip()
        if value and self.selected and self.selected["status"] == "초안":
            self.root.clipboard_clear()
            self.root.clipboard_append(value)
            self.note.set("문구 복사 완료 · 전송하지 않았습니다.")

    def mark(self, state):
        r = self.selected
        if self.running or not r:
            return
        if r["status"] in ("미확인", "전송중"):
            if state not in ("신청완료", "제외"):
                self.note.set("보낸 신청 내역 확인 후 ‘보낸 신청 기록’ 또는 ‘제외’를 선택하세요.")
                return
            if not messagebox.askyesno("결과 확인", f"네이버 보낸 신청에서 확인한 {r['blog']}의 상태를 {state}로 기록할까요?"):
                return
            resolve(self.book, r["blog"], state)
        elif r["status"] == "초안":
            if state == "신청완료" and not messagebox.askyesno("기록만 변경", "이미 직접 보낸 신청인가요?"):
                return
            self.book.change(r["blog"], "초안", state)
        self.refresh()

    def sign_in(self):
        if not self.running:
            self.note.set("독립 실행용 Chrome에서 로그인하고 해당 탭을 닫으세요.")
            self.launch(None)

    def start(self, daily):
        if self.running:
            return
        if self.single and (daily or not self.book.active_one()):
            self.note.set("1건 테스트는 오늘 선택한 초안으로만 실행됩니다. 예약은 해제 후 별도로 설정하세요.")
            return
        try:
            self.sync_goal()
            if not self.permission.get():
                raise ValueError("네이버의 사전 허락이 필요한 작업입니다.")
            words = tuple(w.strip() for w in self.query.get().split(",") if w.strip())
            if not words:
                raise ValueError("검색어를 입력하세요.")
            if daily:
                target = next_time(self.when.get(), datetime.now(KST))
        except ValueError as exc:
            self.note.set("시간을 09:00 형식으로 입력하세요." if "format" in str(exc) else str(exc))
            return
        send = self.send.get()
        if send and not messagebox.askyesno("실제 전송 승인",
                f"{OWNER}에서 {'매일 ' + self.when.get() if daily else '오늘'} 최대 {self.book.goal}곳에 신청합니다.\n"
                "기존 초안도 최신 글 기준으로 새로 작성해 보냅니다. 계속할까요?", default="no"):
            return
        config = self.book.goal, words, send
        if daily:
            self.plan = target, config
            self.schedule.set(f"매일 {target:%H:%M} · {'실제 신청' if send else '초안만'}")
            self.note.set(f"다음 실행 {target:%m월 %d일 %H:%M} (한국 시간)")
        else:
            self.launch(config)

    def launch(self, config):
        self.stop.clear()
        if config:
            self.note.set("독립 실행용 Chrome PC 창을 열고 있습니다.")

        def work():
            try:
                if config is None:
                    login()
                    msg = "로그인 창을 닫았습니다."
                else:
                    goal, words, send = config
                    with closing(Ledger(self.folder, goal)) as book:
                        online(book, words, permitted=True, send=send, approved=send,
                               stop=self.stop.is_set, report=lambda text: self.events.put(("info", text)))
                        used = book.summary().get("신청완료", 0) if send else book.used()
                        msg = f"오늘 {'신청 완료' if send else '후보 및 완료'} {used}/{goal}곳 · 부족 {max(0, goal-used)}곳"
                self.events.put(("done", msg))
            except Exception as exc:
                self.events.put(("error", str(exc).splitlines()[0][:150] if str(exc) else type(exc).__name__))

        self.running = threading.Thread(target=work, daemon=True)
        self.running.start()

    def tick(self):
        while not self.events.empty():
            kind, text = self.events.get()
            self.note.set(text)
            if kind != "info":
                self.running = None
                if kind == "error":
                    self.unarm()
                self.refresh()
        if not self.running and self.book.day != today():
            self.refresh()
        now = datetime.now(KST)
        if not self.running and self.plan and now >= self.plan[0]:
            target, config = self.plan
            self.plan = next_time(self.when.get(), now), config
            if target.date() == now.date() and self.permission.get():
                self.launch(config)
        self.root.after(400, self.tick)

    def unarm(self):
        if self.single:
            self.single = None
            self.book.deactivate_one()
            self.send.set(False)
            self.permission.set(False)
        if self.running and not self.permission.get():
            self.stop.set()
        self.plan = None
        self.schedule.set("예약 없음")

    def cancel(self):
        self.unarm()
        self.stop.set()
        self.note.set("예약 해제 · 진행 중인 요청은 결과 확인 후 중지합니다.")

    def close(self):
        if self.running:
            self.cancel()
            self.note.set("중지 후 닫으세요. 로그인 중이면 독립 실행용 Chrome 창을 닫으세요.")
            return
        if self.plan and not messagebox.askyesno("예약 종료", "창을 닫으면 매일 예약이 종료됩니다. 닫을까요?"):
            return
        self.book.close()
        self.root.destroy()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
