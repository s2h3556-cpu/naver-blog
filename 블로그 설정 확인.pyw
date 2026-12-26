"""Desktop editor for Naver publishing preferences. No post is sent by this UI."""
from datetime import datetime
import sys
import tkinter as tk
from tkinter import messagebox,ttk
from tkinter.scrolledtext import ScrolledText
import webbrowser

sys.dont_write_bytecode=True
import blog_settings as cfg
import visitor_goal
import daily_review as daily

NAVY, GREEN, GRAY, ORANGE = '#102f46','#04745e','#455f73','#9b430a'
FONT='맑은 고딕'


class Editor:
    def __init__(self,root):
        self.root=root
        root.title('승훈의 놀이터  |  블로그 설정 확인 · 수정')
        root.configure(bg='white')
        root.geometry(f'{min(940,root.winfo_screenwidth()-60)}x{min(735,root.winfo_screenheight()-75)}')
        root.minsize(760,530)
        self.fields={}
        self.controls={}
        self.loaded=None
        self.task={}
        self.stamp=None
        self.loading=True
        self.dirty=False
        self.schedule_changed=False
        self.schedule_base=None
        root.option_add('*TCombobox*Listbox.font',(FONT,10))
        style=ttk.Style(root)
        style.configure('TNotebook.Tab',font=(FONT,10,'bold'),padding=(8,7))
        style.configure('TButton',font=(FONT,10),padding=(8,4))
        style.configure('TCheckbutton',font=(FONT,11,'bold'),background='white')
        head=tk.Frame(root,bg=NAVY,padx=22,pady=12)
        head.pack(fill='x')
        tk.Label(head,text='블로그 운영 설정',font=(FONT,17,'bold'),bg=NAVY,fg='white').pack(side='left')
        self.state=tk.Label(head,bg=NAVY,fg='#a9ebe3',font=(FONT,10,'bold'),justify='right')
        self.state.pack(side='right')
        footer=tk.Frame(root,bg='white',padx=20,pady=10)
        footer.pack(side='bottom',fill='x')
        self.notice=tk.Label(root,bg='white',font=(FONT,10),anchor='w',justify='left',wraplength=760)
        self.notice.pack(side='bottom',fill='x',padx=22,pady=(6,0))
        self.submit=tk.Button(footer,text='저장 및 적용',bg=GREEN,fg='white',activebackground='#07594a',
                              activeforeground='white',relief='flat',font=(FONT,11,'bold'),command=self.save,
                              padx=21,pady=6,cursor='hand2')
        self.submit.pack(side='right')
        ttk.Button(footer,text='새로고침  F5',command=self.reload).pack(side='right',padx=10)
        for label,fn in [('이전 저장본',self.restore),('기본값',self.reset),
                         ('웹 예약 열기',lambda:webbrowser.open(cfg.WEB)),
                         ('블로그 열기',lambda:webbrowser.open('https://blog.naver.com/s2h3556'))]:
            ttk.Button(footer,text=label,command=fn).pack(side='left',padx=(0,6))
        self.tabs=ttk.Notebook(root)
        self.tabs.pack(fill='both',expand=True,padx=20,pady=(14,0))
        schedule=self.page('발행과 예약')
        self.heading(schedule,'네이버 자동 발행')
        self.fields['enabled']=tk.BooleanVar()
        self.controls['enabled']=ttk.Checkbutton(schedule,text='네이버 발행 허용',variable=self.fields['enabled'])
        self.controls['enabled'].pack(anchor='w',pady=(2,6))
        self.hint(schedule,'끄면 발행 대기 중에도 다음 검사에서 멈춥니다. 기존 게시글과 서로이웃 예약은 유지됩니다.')
        self.field(schedule,'daily_limit','하루 발행 한도','편   ·   발행과 예약 합산, 한국 시각 자정에 초기화')
        self.field(schedule,'publish_gap','최소 발행 간격','분   ·   직전 글의 실제 발행 시각부터 계산')
        self.field(schedule,'search_gap','최소 검색 간격','분   ·   새 기사 검색을 다시 허용하는 간격')
        self.heading(schedule,'PC 예약 작업')
        self.field(schedule,'minutes','예약 실행 주기','분   ·   15~1,440분')
        self.timer_info=self.hint(schedule,'')
        self.hint(schedule,'발행 옵션은 저장 즉시 적용합니다. PC 실행 주기는 다음 PC 예약 실행에서 변경합니다.\n발행과 검색 간격은 각각 15분 이상입니다. 앱에서 예약을 껐다면 예약 작업 메뉴에서 먼저 켜세요. 웹 초안 예약은 별도입니다.')
        goals=self.page('4주 목표')
        self.heading(goals,'2026.12.21 ~ 2027.01.17   ·   블로그 성장 목표')
        self.field(goals,'daily_uv_goal','하루 순방문자','명 이상   ·   집계가 끝난 하루 기준')
        self.field(goals,'duration_goal','평균 사용 시간','초 이상   ·   4주차 블로그 전체 기준')
        self.goal_hint=self.hint(goals,'')
        self.goal_grid=tk.Frame(goals,bg='#eef5f6')
        self.goal_grid.pack(fill='x',pady=4)
        self.hint(goals,'1주차와 4주차의 본문 광고 클릭 수와 블로그 전체 수입 예정액을 비교합니다.\n일평균은 7일 모두 확인한 뒤 표시합니다. 빈칸은 미집계입니다. 광고 실적은 개인용입니다.')
        links=tk.Frame(goals,bg='white')
        links.pack(fill='x')
        for title,link in [('순방문자 통계',visitor_goal.ADMIN),('사용 시간 통계','https://admin.blog.naver.com/s2h3556/stat/averageDuration'),('애드포스트','https://adpost.naver.com/')]:
            ttk.Button(links,text=title,command=lambda url=link:webbrowser.open(url)).pack(side='left',padx=(0,8))
        review=self.page('일별 분석')
        bar=tk.Frame(review,bg='white')
        bar.pack(fill='x',pady=(12,5))
        self.review_day=tk.StringVar()
        self.review_picker=ttk.Combobox(bar,width=13,state='readonly',textvariable=self.review_day,font=(FONT,11))
        self.review_picker.pack(side='left')
        self.review_picker.bind('<<ComboboxSelected>>',self.show_review)
        ttk.Button(bar,text='전날로 이동',command=self.reset_review).pack(side='left',padx=6)
        self.review_status=tk.Label(bar,bg='white',fg=GREEN,font=(FONT,10),wraplength=400,justify='left')
        self.review_status.pack(side='right')
        self.review_grid=tk.Frame(review,bg='white')
        self.review_grid.pack(fill='x',pady=(6,0))
        self.review_values=[]
        for j in range(4):
            self.review_grid.columnconfigure(j,weight=1,uniform='stat')
            box=tk.Frame(self.review_grid,bg='#eef5f6',pady=7)
            box.grid(row=0,column=j,sticky='nsew',padx=2)
            title=tk.Label(box,bg='#eef5f6',fg=GRAY,font=(FONT,10))
            value=tk.Label(box,bg='#eef5f6',fg=NAVY,font=(FONT,11,'bold'),wraplength=158)
            title.pack()
            value.pack()
            self.review_values.append((title,value))
        self.review_notes=self.hint(review,'')
        self.hint(review,'괄호는 직전일 대비 변화입니다. 광고 클릭과 수입은 블로그 전체 기준이며 개별 글에 배분하지 않습니다.')
        self.heading(review,'오늘 기사에 반영할 점')
        self.review_advice=self.hint(review,'')
        self.heading(review,'실제 검색 유입어')
        self.review_queries=self.hint(review,'')
        self.heading(review,'그날 많이 읽힌 글')
        self.review_posts=self.hint(review,'')
        self.review_posts.configure(fg=NAVY)
        self.tabs.bind('<<NotebookTabChanged>>',lambda e:self.reset_review()
                       if self.tabs.tab('current','text')=='일별 분석' else None)
        topics=self.page('기사 선택')
        self.heading(topics,'어떤 글을 먼저 쓸까요?')
        for key in ['priority','origins','queue']:
            self.field(topics,key)
        self.field(topics,'teams')
        self.field(topics,'players')
        self.field(topics,'exclude')
        self.hint(topics,'구단·선수·제외어는 쉼표로 나눕니다. 제목에 제외어가 하나라도 들어가면 발행을 멈춥니다.')
        mix=self.page('기획과 작성')
        self.heading(mix,'기획 기사 10편의 구성')
        self.hint(mix,'속보는 비중 계산에서 뺍니다. 세 항목의 합을 10편으로 맞춰 주세요.')
        line=tk.Frame(mix,bg='white')
        line.pack(fill='x',pady=6)
        for key in cfg.MIX:
            self.fields[key]=tk.StringVar()
            cell=tk.Frame(line,bg='#edf4f5',padx=12,pady=10)
            cell.pack(side='left',expand=True,fill='x',padx=(0,5))
            tk.Label(cell,text=cfg.LABELS[key],bg='#edf4f5',fg=NAVY,font=(FONT,10,'bold')).pack(anchor='w')
            box=ttk.Spinbox(cell,from_=0,to=10,width=7,textvariable=self.fields[key],font=(FONT,12))
            self.controls[key]=box
            box.pack(anchor='w',pady=(5,0))
        self.total=self.hint(mix,'')
        self.heading(mix,'추가 편집 요청')
        self.note=ScrolledText(mix,height=4,font=(FONT,11),wrap='word',relief='solid',borderwidth=1,padx=10,pady=7)
        self.note.pack(fill='both',expand=True,pady=(1,5))
        self.note.bind('<<Modified>>',self.note_changed)
        self.hint(mix,'예시  ·  맨유 기사는 다음 경기의 한국 시각을 함께 써 주세요.   (최대 1,000자)')
        images=self.page('이미지와 태그')
        self.heading(images,'본문 이미지 배치')
        for k,l,h in [('min_images','글당 최소 이미지','장'),('image_chars','이미지 한 장당','자   ·   소수점은 올림'),
                      ('first_image','첫 이미지까지','자 이내   ·   0은 글 맨 앞'),('image_gap','연속 본문 한도','자 이내')]:
            self.field(images,k,l,h)
        self.field(images,'images')
        self.field(images,'max_tags','최대 태그 수','개   ·   1~30개')
        self.example=self.hint(images,'')
        self.hint(images,'파일 중복·손상 검사와 외부 사진의 출처·이용 조건 검사는 항상 적용합니다.')
        docs=self.page('지시문과 규칙',False)
        self.hint(docs,'공통 작업 절차입니다. 개인 설정은 앞의 탭에서 바꾸며, 저장한 값이 문서의 기본값보다 우선합니다.')
        sub=ttk.Notebook(docs)
        sub.pack(expand=True,fill='both',pady=6)
        self.boxes=[]
        for title in ['PC 작업 지시문','프로젝트 규칙']:
            box=ScrolledText(sub,wrap='word',font=(FONT,10),bg='#f3f7f8',fg=NAVY,relief='flat',
                             padx=14,pady=9,spacing2=4,spacing3=6)
            sub.add(box.frame,text=title)
            self.boxes.append(box)
        for k,v in self.fields.items():
            v.trace_add('write',lambda *_,key=k:self.changed(key))
        root.protocol('WM_DELETE_WINDOW',self.close)
        root.bind('<Control-s>',self.save)
        root.bind('<F5>',self.reload)
        root.bind('<Escape>',self.close)
        self.reload()

    def page(self,text,scroll=True):
        panel=tk.Frame(self.tabs,bg='white')
        self.tabs.add(panel,text=text)
        if not scroll:
            panel.configure(padx=14,pady=9)
            return panel
        canvas=tk.Canvas(panel,bg='white',highlightthickness=0)
        bar=ttk.Scrollbar(panel,orient='vertical',command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side='right',fill='y')
        canvas.pack(side='left',fill='both',expand=True)
        inner=tk.Frame(canvas,bg='white',padx=20,pady=6)
        handle=canvas.create_window((0,0),anchor='nw',window=inner)
        inner.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>',lambda e:canvas.itemconfigure(handle,width=e.width))
        def wheel(e):
            if str(e.widget).startswith(str(panel)) and not isinstance(e.widget,tk.Text):
                if inner.winfo_height()>canvas.winfo_height():
                    canvas.yview_scroll(-int(e.delta/120)*2,'units')
        self.root.bind('<MouseWheel>',wheel,add='+')
        return inner

    def heading(self,parent,title):
        tk.Label(parent,text=title,bg='white',fg=GREEN,font=(FONT,13,'bold')).pack(anchor='w',pady=(12,6))

    def hint(self,parent,title):
        lbl=tk.Label(parent,text=title,bg='white',fg=GRAY,anchor='w',justify='left',font=(FONT,10),wraplength=640)
        lbl.pack(fill='x',pady=(3,5))
        lbl.bind('<Configure>',lambda e:lbl.configure(wraplength=max(300,e.width-6)))
        return lbl

    def field(self,parent,key,label=None,hint=''):
        v=self.fields[key]=tk.StringVar()
        line=tk.Frame(parent,bg='white')
        line.pack(fill='x',pady=6)
        tk.Label(line,text=label or cfg.LABELS[key],width=18,anchor='w',font=(FONT,10,'bold'),bg='white',fg=NAVY).pack(side='left')
        opts=dict(textvariable=v,font=(FONT,11))
        if key in cfg.CHOICES:
            widget=ttk.Combobox(line,values=cfg.CHOICES[key],state='readonly',**opts)
        elif key in cfg.LIMITS or key=='minutes':
            _,low,high=cfg.LIMITS.get(key,('',15,1440))
            widget=ttk.Spinbox(line,from_=low,to=high,width=9,**opts)
        else:
            widget=ttk.Entry(line,**opts)
        widget.pack(side='left',fill='x',expand=not hint,ipady=3)
        widget.bind('<MouseWheel>',lambda e:'break')
        self.controls[key]=widget
        if hint:
            tk.Label(line,text=hint,bg='white',fg=GRAY,font=(FONT,10),anchor='w').pack(side='left',padx=10)

    def say(self,text,error=False):
        self.notice.configure(text=text,fg=ORANGE if error else GREEN)

    def note_changed(self,*_):
        if self.note.edit_modified():
            self.note.edit_modified(False)
            self.changed('note')

    def changed(self,key):
        if self.loading:
            return
        self.dirty=True
        if key=='minutes':
            self.schedule_changed=True
        self.say('저장 전 변경 사항이 있습니다.   Ctrl+S로 저장하세요.',True)
        self.preview(key)

    def preview(self,key=None):
        if key in (None,'daily_uv_goal','duration_goal'):
            self.show_goal()
        try:
            n=sum(int(self.fields[k].get()) for k in cfg.MIX)
            self.total.configure(text=f'합계 {n} / 10편',fg=GREEN if n==10 else ORANGE)
        except ValueError:
            self.total.configure(text='편수를 숫자로 입력하세요.',fg=ORANGE)
        try:
            width=int(self.fields['image_chars'].get())
            count=int(self.fields['min_images'].get())
            if width<1 or count<1:
                raise ValueError
            self.example.configure(text='예상 최소 수량    '+'     ·     '.join(
                f'{n:,}자 글  {max(count,(n+width-1)//width)}장' for n in [450,1000,1600]),fg=GREEN)
        except ValueError:
            self.example.configure(text='이미지 수와 글자 수를 확인하세요.',fg=ORANGE)

    def reset_review(self):
        yesterday=daily.now_kst().date()-daily.DAY
        days=[str(yesterday-i*daily.DAY) for i in range(31)]
        self.review_picker.configure(values=days)
        self.review_day.set(days[0])
        self.show_review()

    def show_review(self,*_):
        for pair in self.review_values:
            for label in pair:
                label.configure(text='')
        for label in [self.review_notes,self.review_advice,self.review_queries,self.review_posts]:
            label.configure(text='')
        try:
            data=daily.display(daily.date.fromisoformat(self.review_day.get()))
            self.review_status.configure(text=data['status'],fg=GREEN)
            for (title,value),(name,number) in zip(self.review_values,data['metrics']):
                title.configure(text=name)
                value.configure(text=number)
            for k in ('notes','advice','queries','posts'):
                getattr(self,'review_'+k).configure(text=data[k])
        except daily.ERRORS:
            self.review_status.configure(text='날짜와 비공개 통계 파일을 확인하세요.',fg=ORANGE)

    def show_goal(self):
        for child in self.goal_grid.winfo_children():
            child.destroy()
        try:
            target=int(self.fields['daily_uv_goal'].get())
            seconds=int(self.fields['duration_goal'].get())
            if min(target,seconds)<1:
                raise ValueError('목표는 양수로 입력하세요.')
            report=visitor_goal.report(target)
            metrics=visitor_goal.weekly_data()
            base=report['baseline']
            status=report['status']
            if report['first_hit']:
                status+=' · 최초 '+report['first_hit']
            baseline=f"직전 7일 평균 {base['average']}명 · 최고 {base['peak']}명" if base['known']==7 else '기준 통계 미집계'
            self.goal_hint.configure(text=f"{status}   |   {baseline}   |   사용 시간 목표 {seconds//60}분 {seconds%60}초",fg=GREEN)
            headers=['기간','일평균','최고','달성일/확인일','사용 시간','본문 클릭','수입 예정액']
            grid=[headers]
            for wk,ad in zip(report['weeks'],metrics):
                clock=ad['seconds']
                grid.append([wk['period'],str(wk['average'])+'명' if wk['average'] is not None else '',
                        f"{wk['peak']:,}명" if wk['peak'] is not None else '',f"{wk['hits']} / {wk['known']}일" if wk['known'] else '',
                        f'{clock//60}:{clock%60:02d}' if clock is not None else '',
                        f"{ad['clicks']:,}회" if ad['clicks'] is not None else '',
                        f"{ad['revenue']:,}원" if ad['revenue'] is not None else ''])
            for i,row in enumerate(grid):
                for j,val in enumerate(row):
                    self.goal_grid.columnconfigure(j,weight=1)
                    tk.Label(self.goal_grid,text=val,pady=4,fg='white' if not i else NAVY,
                             bg=NAVY if not i else ('#f0f6f6' if i%2 else 'white'),
                             font=(FONT,9,'bold' if not i else 'normal')).grid(row=i,column=j,sticky='nsew')
        except (ValueError,OSError,KeyError,AttributeError,TypeError,visitor_goal.csv.Error) as err:
            self.goal_hint.configure(text='목표 또는 통계 확인 필요 · '+str(err),fg=ORANGE)

    def fill(self,d,minutes):
        self.loading=True
        for k,v in self.fields.items():
            v.set(minutes if k=='minutes' else d[k])
        self.note.delete('1.0','end')
        self.note.insert('1.0',d['note'])
        self.note.edit_modified(False)
        self.loading=False
        self.preview()

    def confirm_discard(self):
        return not self.dirty or messagebox.askyesno('설정 확인','저장하지 않은 변경을 버릴까요?',parent=self.root)

    def reload(self,*_,force=False):
        if not force and not self.confirm_discard():
            return
        self.reset_review()
        self.loading=True
        problem=''
        try:
            d,self.stamp=cfg.snapshot()
        except (OSError,ValueError) as err:
            problem=str(err)
            try:
                self.stamp=cfg.revision()
            except OSError:
                self.stamp=None
            d=dict(cfg.DEFAULTS,enabled=False)
        try:
            self.task=cfg.task_info() if cfg.TASK_ID else {}
        except (OSError,ValueError) as err:
            self.task={}
            problem=problem or str(err)
        self.loaded=d
        cur=self.schedule_base=self.task.get('minutes')
        request=d.get('schedule_request')
        status=cfg.schedule_state(d)['status']
        wanted=request['to'] if request and status=='pending' else cur
        self.fill(d,wanted if wanted is not None else '')
        self.schedule_changed=False
        self.dirty=False
        active=self.task.get('status')=='ACTIVE'
        self.controls['minutes'].configure(state='normal' if cur and active else 'disabled')
        job='예약 켜짐' if active else '예약 중지' if self.task else '예약 확인 필요' if cfg.TASK_ID else 'PC 예약 미연결'
        cycle=f'{cur}분마다' if cur else '앱에서 주기 확인'
        self.state.configure(text=job+'   ·   '+cycle+'   ·   '+('발행 허용' if d['enabled'] else '발행 중지'))
        msg='현재 PC 예약은 '+cycle+'입니다.' if cur else '앱의 예약 작업 메뉴에서 주기를 확인하세요.'
        if status=='pending':
            msg+=f"   →   {wanted}분으로 변경 대기 중입니다. 현재 주기를 입력하고 저장하면 요청을 취소합니다."
        elif status in ('unavailable','conflict'):
            msg+=' 기존 요청과 앱 설정이 다릅니다. 새 주기를 다시 지정하세요.'
        self.timer_info.configure(text=msg,fg=GREEN if not request else ORANGE)
        try:
            rules=(cfg.ROOT/'AGENTS.md').read_text('utf-8-sig')
        except OSError as err:
            rules=str(err)
        for box,value in zip(self.boxes,[self.task.get('prompt','예약 작업 없음'),rules]):
            box.configure(state='normal')
            box.delete('1.0','end')
            box.insert('1.0',value)
            box.configure(state='disabled')
        if problem:
            self.say('확인 필요 · '+problem,True)
        else:
            stamp=datetime.fromtimestamp(cfg.CONFIG.stat().st_mtime).strftime('%Y.%m.%d  %H:%M:%S')
            self.say('최근 저장  '+stamp+'     ·     Ctrl+S 저장     ·     F5 새로고침')

    def values(self):
        d=self.loaded.copy()
        for key,var in self.fields.items():
            if key=='minutes':
                continue
            val=var.get()
            if key in cfg.LIMITS:
                try:
                    val=int(val.strip())
                except ValueError:
                    raise ValueError(cfg.LABELS[key]+'에 정수를 입력하세요.') from None
            d[key]=val
        d['note']=self.note.get('1.0','end-1c')
        if self.schedule_changed:
            task=cfg.task_info()
            current=task.get('minutes')
            if current!=self.schedule_base or not current or task.get('status')!='ACTIVE':
                raise ValueError('앱의 PC 예약이 변경됐습니다. F5로 다시 확인하세요.')
            try:
                target=int(self.fields['minutes'].get().strip())
            except ValueError:
                raise ValueError('예약 주기를 분 단위 숫자로 입력하세요.') from None
            d['schedule_request']=None if target==current else {'from':current,'to':target}
        elif cfg.schedule_state(d)['status'] in ('applied','conflict'):
            d['schedule_request']=None
        return cfg.validate(d)

    def save(self,*_):
        try:
            d=self.values()
            stored,stamp=cfg.save(d,self.stamp)
            self.reload(force=True)
            if self.stamp!=stamp or self.loaded!=stored:
                raise ValueError('저장 후 값이 달라졌습니다. F5로 다시 확인하세요.')
            text='저장 완료 · '+('네이버 발행 허용' if d['enabled'] else '네이버 발행 중지')
            if cfg.schedule_state(d)['status']=='pending':
                text+='  PC 예약 주기만 다음 예약 실행 때 변경됩니다.'
            self.say(text)
            return True
        except (OSError,ValueError) as err:
            self.say('저장 실패 · '+str(err),True)
            messagebox.showerror('저장 실패',str(err),parent=self.root)
            return False

    def reset(self):
        if self.confirm_discard():
            self.fill(dict(cfg.DEFAULTS,enabled=self.loaded['enabled']),self.schedule_base or '')
            self.schedule_changed=bool(self.schedule_base and self.task.get('status')=='ACTIVE')
            self.changed('reset')
            self.say('기본값을 불러왔습니다. 발행 허용 상태와 현재 PC 주기는 유지합니다. 저장해야 적용됩니다.',True)

    def restore(self):
        try:
            d,_=cfg.snapshot(cfg.backup())
            if self.confirm_discard():
                self.fill(d,self.schedule_base or '')
                self.schedule_changed=bool(self.schedule_base and self.task.get('status')=='ACTIVE')
                self.changed('restore')
                self.say('이전 발행 옵션을 불러왔습니다. PC 주기는 유지합니다. 확인 후 저장하세요.',True)
        except (OSError,ValueError):
            self.say('복구할 이전 저장본이 없습니다.',True)

    def close(self,*_):
        if self.confirm_discard():
            self.root.destroy()


if __name__=='__main__':
    if '--check' in sys.argv:
        options=cfg.load()
        print(cfg.task_info()['minutes'] if cfg.TASK_ID else 'PC 예약 미연결',cfg.schedule_state(options),cfg.summary(options))
    else:
        root=tk.Tk()
        app=Editor(root)
        root.mainloop()
