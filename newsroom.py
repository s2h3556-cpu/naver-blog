"""Local editorial log. Never stores credentials or sends posts."""
import argparse
import json
import re
import sqlite3
import sys
import time
import unicodedata
import uuid
from contextlib import closing
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit, parse_qsl, urlencode
from urllib.request import urlopen
import xml.etree.ElementTree as ET
import blog_settings as cfg
import visitor_goal
import daily_review

ROOT = Path(__file__).resolve().parent
OUT = ROOT / '원고'
KST = timezone(timedelta(hours=9))
LEGACY_EDITOR_GRACE = timedelta(minutes=25)
WORKER_LEASE = timedelta(minutes=15)
WEB_PAGE = cfg.links.get('web_page','')
CATEGORIES = {'football': '축구 소식', 'celebrity': '기타 소식'}
MIX = cfg.MIX
sys.path.insert(0, str(ROOT / 'skills/naver-news-writing/scripts'))
from build import build, load_draft
from visuals import check_visuals


def clock():
    return datetime.now(KST).isoformat(timespec='microseconds')


def key(value):
    return re.sub(r'[\W_]+', '', unicodedata.normalize('NFKC', value).casefold())


def source(url):
    p = urlsplit(url.strip())
    if p.scheme not in ('https','http') or not p.hostname or p.username or p.password or re.search(r'\s',url.strip()):
        raise ValueError('기사 URL 확인 필요')
    params = [(k,v) for k,v in parse_qsl(p.query)
              if not k.lower().startswith(('utm_', 'fbclid', 'gclid', 'ref_src'))]
    return p.hostname.removeprefix('www.') + p.path.rstrip('/') + '?' + urlencode(sorted(params))


def connect(folder):
    folder.mkdir(exist_ok=True, parents=True)
    db = sqlite3.connect(folder/'news.sqlite3',timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS articles (
       id TEXT PRIMARY KEY, event TEXT, angle TEXT, fact TEXT UNIQUE,
       url TEXT UNIQUE, title TEXT, category TEXT, claim TEXT, status TEXT, created TEXT,
       updated TEXT, post TEXT UNIQUE, UNIQUE(event,angle))""")
    db.execute("""CREATE TABLE IF NOT EXISTS web_drafts (
       article_id TEXT PRIMARY KEY REFERENCES articles(id), draft_id TEXT UNIQUE NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS editorial (
       article_id TEXT PRIMARY KEY REFERENCES articles(id), origin TEXT, reference TEXT,
       series TEXT, query TEXT, question TEXT, draft_path TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS pc_worker (
       slot INTEGER PRIMARY KEY CHECK(slot=1), owner TEXT, expires TEXT, searched TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS naver_schedule (
       article_id TEXT PRIMARY KEY REFERENCES articles(id), at_kst TEXT NOT NULL UNIQUE)""")
    return db


def daily_count(db, day, public_times=None):
    times = public_times or {}
    public = {k for k,t in times.items() if t.astimezone(KST).isoformat()[:10] == day}
    published = set()
    bookings = []
    for row in db.execute("""SELECT status,post,updated,at_kst FROM articles
        LEFT JOIN naver_schedule ON article_id=id
        WHERE status IN ('published','scheduled','submitting')
        AND (substr(updated,1,10)=? OR substr(at_kst,1,10)=?)""",(day,day)):
        if row['status']=='published':
            number = (row['post'] or '').rstrip('/').split('/')[-1]
            if number not in times or number in public:
                published.add(number)
        elif row['at_kst']:
            bookings.append(row['at_kst'])
    # A scheduled post can appear in RSS before the local review records its URL.
    unmatched = [times[k].astimezone(KST).isoformat()[:16] for k in public - published]
    total = len(public | published)
    for slot in bookings:
        if slot[:16] in unmatched:
            unmatched.remove(slot[:16])
        else:
            total += 1
    return total


def check_limit(db, day, settings, public_times=None):
    limit = settings['daily_limit']
    if daily_count(db,day,public_times) >= limit:
        raise ValueError(f'{day} 하루 발행 한도 {limit}편 도달 · 발행과 예약 중지')


def worker(db, action, token='', public_times=None):
    """One local editor at a time, even if the next scheduled check starts early."""
    db.execute('BEGIN IMMEDIATE')
    now = datetime.fromisoformat(clock())
    state = db.execute('SELECT * FROM pc_worker WHERE slot=1').fetchone()
    if action == 'start':
        settings = cfg.load()
        if not settings['enabled']:
            return {'mode':'paused','pc':now.isoformat()}
        if daily_count(db,now.date().isoformat(),public_times) >= settings['daily_limit']:
            return {'mode':'paused','pc':now.isoformat(),'reason':'하루 발행 한도 도달'}
        if state is None:
            # An editor started before the first scheduled check can still be working.
            prior = db.execute("SELECT updated FROM articles WHERE status='ready'").fetchone()
            if prior and now < datetime.fromisoformat(prior[0]) + LEGACY_EDITOR_GRACE:
                return {'mode':'busy','pc':now.isoformat()}
            db.execute('INSERT INTO pc_worker(slot) VALUES(1)')
        elif state['owner'] and datetime.fromisoformat(state['expires']) > now:
            return {'mode':'busy','pc':now.isoformat()}
        token = uuid.uuid4().hex
        db.execute('UPDATE pc_worker SET owner=?,expires=? WHERE slot=1',
                   (token,(now+WORKER_LEASE).isoformat()))
        return {'mode':'check','token':token,'pc':now.isoformat(),'page':WEB_PAGE}
    if not state or not token or token != state['owner']:
        raise ValueError('다른 실행이 진행 중이거나 이미 종료됨')
    if action == 'finish':
        db.execute('UPDATE pc_worker SET owner=NULL,expires=NULL WHERE slot=1')
        return {'mode':'finished'}
    if action not in ('search','renew') or datetime.fromisoformat(state['expires']) <= now:
        raise ValueError('유효한 실행 확인 필요')
    db.execute('UPDATE pc_worker SET expires=? WHERE slot=1',((now+WORKER_LEASE).isoformat(),))
    if action == 'renew':
        return {'mode':'renewed','pc':now.isoformat()}
    settings=cfg.load()
    if not settings['enabled']:
        return {'mode':'paused','pc':now.isoformat()}
    if state['searched'] and now < datetime.fromisoformat(state['searched']) + timedelta(minutes=settings['search_gap']):
        return {'mode':'skip'}
    db.execute('UPDATE pc_worker SET searched=? WHERE slot=1',(now.isoformat(),))
    return {'mode':'search'}


def article_tags(value):
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        value = ','.join(value)
    if not isinstance(value, str):
        raise ValueError('기사 해시태그를 tags에 입력하세요.')
    tags = {}
    for part in re.split(r'[,，#＃\r\n]+', unicodedata.normalize('NFC', value)):
        tag = re.sub(r'\s+', '', part)
        if tag:
            tags.setdefault(tag.lower(), tag)
    if not 1 <= len(tags) <= 30:
        raise ValueError('기사 해시태그를 중복 제외 1~30개 입력하세요.')
    return ', '.join(tags.values())


def preflight(d,settings=None):
    settings=settings or cfg.load()
    origin = d.setdefault('origin', 'report')
    if origin not in ('original', 'report'):
        raise ValueError('origin은 original 또는 report여야 합니다.')
    required = ['id','eventKey','angleKey','claim','title','date','body','topic']
    for k in required + (['url','media'] if origin == 'report' else []):
        if not isinstance(d.get(k),str) or not key(d[k]):
            raise ValueError('빈 항목 '+k)
    if any(k in d and not isinstance(d[k], str) for k in ('media','url','query','question')):
        raise ValueError('참고 자료와 검색어, 후속 질문은 문자열로 입력하세요.')
    if d.get('url'):
        source(d['url'])
        if not str(d.get('media') or '').strip():
            raise ValueError('참고 자료의 제공 기관을 적으세요.')
    elif d.get('media'):
        raise ValueError('참고 자료 주소를 확인하세요.')
    if not re.fullmatch(r'[a-zA-Z0-9_-]{3,100}',d['id']):
        raise ValueError('원고 ID에는 영문, 숫자, 밑줄, 하이픈만 사용하세요.')
    if d.get('series','news') not in (*MIX, 'news'):
        raise ValueError('series는 match, guide, people, news 중 하나입니다.')
    category = CATEGORIES[d['topic']]
    if d.get('category',category)!=category:
        raise ValueError('카테고리 불일치')
    d['category']=category
    d['tags'] = article_tags(d.get('tags'))
    if d.get('videoMode') in ('embed','link') and not (d.get('verified') and d.get('channel') and d.get('fixture') and d.get('videoUrl')):
        raise ValueError('경기 영상 검증 필요')
    cfg.check_article(d,settings,web=bool(d.get('webId')))
    return check_visuals(d,settings)


def plan(db,public_times=None):
    settings=cfg.load()
    target=cfg.mix(settings)
    rows = db.execute("""SELECT series,query,question,title,post FROM editorial e
        JOIN articles a ON a.id=e.article_id WHERE a.status='published'
        ORDER BY a.updated DESC""")
    counts = dict.fromkeys(MIX, 0)
    followups = []
    for row in rows:
        if row['series'] in MIX and sum(counts.values()) < 9:
            counts[row['series']] += 1
        if row['question'] and len(followups) < 10:
            followups.append(dict(row))
        if sum(counts.values()) == 9 and len(followups) == 10:
            break
    review=daily_review.brief()
    return {'dailyCount':daily_count(db,clock()[:10],public_times),'settings':cfg.summary(settings),'goal':visitor_goal.overview(settings),'target':target, 'lastNine': counts,
            'consider': [k for k in MIX if counts[k] < target[k]], 'daily':review,
            'followups':daily_review.apply_to(followups,review)}


def reserve(db, d, *, web=False, path=None,settings=None,public_times=None):
    settings=settings or cfg.load()
    cfg.ensure_enabled(settings)
    preflight(d,settings)
    if web and (not WEB_PAGE or d.get('webPage') != WEB_PAGE or not isinstance(d.get('webId'),str)
                or not re.fullmatch(r'[A-Za-z0-9-]{1,100}',d['webId'])):
        raise ValueError('비공개 원고함의 webPage와 webId 확인 필요')
    if not web and ('webId' in d or 'webPage' in d):
        raise ValueError('웹 원고는 prepare-web 사용')
    # A league table may support many distinct original articles.
    report_url = source(d['url']) if d['origin']=='report' else None
    now=clock()
    db.execute('BEGIN IMMEDIATE')
    check_limit(db,now[:10],settings,public_times)
    hit=db.execute("""SELECT id,status,claim FROM articles
      WHERE id=? OR (event=? AND angle=?) OR fact=? OR url=? OR title=?""",
      (d['id'],key(d['eventKey']),key(d['angleKey']),key(d['claim']),report_url,d['title'])).fetchone()
    if hit: raise ValueError('중복 후보 '+str(dict(hit)))
    pending=db.execute("SELECT id,status FROM articles WHERE status IN ('ready','submitting')").fetchone()
    if pending: raise ValueError('기존 발행 상태 먼저 확인 '+str(dict(pending)))
    db.execute('INSERT INTO articles VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
        (d['id'],key(d['eventKey']),key(d['angleKey']),key(d['claim']),report_url,d['title'],d['category'],d['claim'],'ready',now,now,None))
    db.execute('INSERT INTO editorial VALUES(?,?,?,?,?,?,?)',
               (d['id'],d['origin'],d.get('url'),d.get('series','news'),d.get('query'),
                d.get('question'),str(path.resolve()) if path else None))
    if web:
        db.execute('INSERT INTO web_drafts VALUES(?,?)',(d['id'],d['webId'].lower()))


def publication_times(xml, now):
    times = {}
    for item in ET.fromstring(xml).findall('./channel/item'):
        link = (item.findtext('link') or '').split('?', 1)[0].rstrip('/')
        match = re.fullmatch(r'https?://(?:m\.)?blog\.naver\.com/s2h3556/(\d+)', link)
        if not match:
            continue
        try:
            stamp = parsedate_to_datetime(item.findtext('pubDate') or '')
        except (ValueError, TypeError, OverflowError):
            continue
        if stamp.tzinfo and stamp <= now:
            times[match[1]] = stamp.astimezone(KST)
    return times


def read_public_times():
    # Public blog RSS only. Never hold a SQLite lock during the request.
    try:
        with urlopen('https://rss.blog.naver.com/s2h3556.xml', timeout=3) as feed:
            return publication_times(feed.read(5_000_000), datetime.now(KST))
    except (OSError, URLError, ET.ParseError, ValueError):
        print('네이버 RSS 확인 불가 · 로컬 발행 기록 사용', file=sys.stderr)
        return {}


def publish_interval(settings):
    return timedelta(minutes=settings['publish_gap'])


def next_publish_time(db, public_times=None, *, ident=None,settings=None):
    times = public_times or {}
    last = db.execute("SELECT updated,post FROM articles WHERE status='published' ORDER BY updated DESC LIMIT 1").fetchone()
    stamps = list(times.values())
    if last:
        number = (last['post'] or '').rstrip('/').split('/')[-1]
        stamps.append(times.get(number, datetime.fromisoformat(last['updated'])))
    return max(stamps) + publish_interval(settings or cfg.load()) if stamps else None


def verify_ready(db, ident, settings):
    row = db.execute("""SELECT a.*,e.draft_path,e.origin,e.reference FROM articles a
                        LEFT JOIN editorial e ON a.id=e.article_id WHERE a.id=?""",(ident,)).fetchone()
    if not row or row['status'] != 'ready':
        raise ValueError('현재 상태 확인 필요')
    path = Path(row['draft_path']) if row['draft_path'] else OUT / ident / '기사.json'
    d = load_draft(path)
    preflight(d,settings)
    if settings['queue']==cfg.QUEUE[2] and db.execute('SELECT 1 FROM web_drafts WHERE article_id=?',(ident,)).fetchone():
        raise ValueError('웹 원고 사용이 꺼져 있습니다.')
    if (d['id'] != ident or d['title'] != row['title'] or key(d['claim']) != row['fact']
            or key(d['eventKey']) != row['event'] or key(d['angleKey']) != row['angle']
            or d['category'] != row['category'] or d['origin'] != (row['origin'] or 'report')
            or (row['origin'] and d.get('url') != row['reference'])
            or (row['url'] and source(d['url']) != row['url'])):
        raise ValueError('등록된 기사와 원고가 다릅니다. 발행 전 확인하세요.')


def change(db, ident, state, post='', *, public_times=None, token='', check_files=False, at=''):
    if at and (state not in ('submitting','scheduled') or not token
               or not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:[0-5]0',at)):
        raise ValueError('네이버 예약은 본인 토큰과 한국시각 YYYY-MM-DDTHH:MM 필요')
    if state=='scheduled' and not at:
        raise ValueError('확인한 네이버 예약 시각 필요')
    if state=='published':
        if not re.fullmatch(r'https://(?:m\.)?blog\.naver\.com/s2h3556/\d+/?',post):
            raise ValueError('승훈 블로그의 발행 URL 확인 필요')
    prior={'submitting':('ready',),'scheduled':('submitting',),'published':('submitting','scheduled'),'held':('ready','submitting'),'ready':('held',)}[state]
    announced = None
    verified = None
    while True:
        settings = None
        verify_files = False
        if state=='submitting':
            settings,revision=cfg.snapshot()
            cfg.ensure_enabled(settings)
            verify_files=check_files and verified!=revision
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT status FROM articles WHERE id=?',(ident,)).fetchone()
        if not row or row[0] not in prior:
            raise ValueError('현재 상태 확인 필요')
        if state in ('ready','submitting') and db.execute("SELECT 1 FROM articles WHERE id!=? AND status IN ('ready','submitting')",(ident,)).fetchone():
            raise ValueError('다른 원고의 발행 상태를 먼저 확인하세요.')
        due = next_publish_time(db, public_times, ident=ident,settings=settings) if state == 'submitting' else None
        now = clock()
        if state == 'submitting':
            check_limit(db,now[:10],settings,public_times)
            if at and at[:10] != now[:10]:
                check_limit(db,at[:10],settings,public_times)
        remaining = (due - datetime.fromisoformat(now)).total_seconds() if due else 0
        if at:
            slot = datetime.fromisoformat(at).replace(tzinfo=KST)
            if state == 'submitting':
                last_slot = db.execute('SELECT max(at_kst) FROM naver_schedule').fetchone()[0]
                if slot <= datetime.fromisoformat(now) or (due and slot < due):
                    raise ValueError('예약 시각이 지났거나 발행 간격 부족')
                if last_slot and slot < datetime.fromisoformat(last_slot) + publish_interval(settings):
                    raise ValueError('예약 중복 또는 간격 부족')
                remaining = 0
            elif not db.execute('SELECT 1 FROM naver_schedule WHERE article_id=? AND at_kst=?',
                                (ident,slot.isoformat())).fetchone():
                raise ValueError('신청한 예약 시각과 다름')
        if state in ('submitting','scheduled') and token:
            owner = db.execute('SELECT owner,expires FROM pc_worker WHERE slot=1').fetchone()
            if not owner or token != owner['owner'] or datetime.fromisoformat(owner['expires']) <= datetime.fromisoformat(now):
                raise ValueError('발행 전 실행 권한 만료 또는 다른 작업이 진행 중')
            db.execute('UPDATE pc_worker SET expires=? WHERE slot=1',
                       ((datetime.fromisoformat(now)+WORKER_LEASE).isoformat(),))
        if remaining <= 0 and not verify_files:
            if state=='submitting' and revision!=cfg.revision():
                db.rollback()
                continue
            if state == 'submitting' and at:
                db.execute('INSERT INTO naver_schedule(article_id,at_kst) VALUES (?,?)',(ident,slot.isoformat()))
            if state == 'held':
                db.execute('DELETE FROM naver_schedule WHERE article_id=?',(ident,))
            if state == 'published' and row[0]=='scheduled':
                booked = db.execute('SELECT at_kst FROM naver_schedule WHERE article_id=?',(ident,)).fetchone()
                if not booked or datetime.fromisoformat(booked[0])>datetime.fromisoformat(now):
                    raise ValueError('네이버 예약 시각을 확인하세요.')
                now=booked[0]
            db.execute('UPDATE articles SET status=?,updated=?,post=? WHERE id=?',(state,now,post or None,ident))
            return
        # Leave the draft ready and release SQLite while other runs can inspect or hold it.
        if token:
            db.commit()
        else:
            db.rollback()
        if remaining <= 0:
            # Decode files once outside the lock, then recheck ownership and timing.
            verify_ready(db, ident,settings)
            public_times = read_public_times() if announced is not None else public_times
            verified = revision
            continue
        if announced != due:
            print('발행 대기', ident, due.isoformat(), flush=True)
            announced = due
        time.sleep(min(remaining, 5))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['goal','record-day','settings','schedule-request','schedule-applied','list','plan','check','prepare','prepare-web','submitting','scheduled','published','held','ready','start','search','renew','finish'])
    parser.add_argument('--at',default='')
    parser.add_argument('--token',default='')
    parser.add_argument('ref',nargs='?',default='')
    parser.add_argument('post',nargs='?',default='')
    args=parser.parse_args()
    if args.mode in ('goal','record-day'):
        if args.mode=='record-day':
            visitor_goal.record(visitor_goal.date.fromisoformat(args.ref),int(args.post))
        print(json.dumps(visitor_goal.overview(cfg.load()),ensure_ascii=False))
        return
    if args.mode=='schedule-request':
        print(json.dumps(cfg.schedule_payload(),ensure_ascii=False))
        return
    if args.mode=='schedule-applied':
        cfg.clear_schedule()
        print('PC 예약 주기 적용 확인')
        return
    if args.mode=='settings':
        settings=cfg.load()
        print(json.dumps({'enabled':settings['enabled'],'schedule':cfg.schedule_state(settings),
                          'options':cfg.summary(settings)},ensure_ascii=False))
        return
    if args.mode=='check':
        print(json.dumps(preflight(load_draft(Path(args.ref))),ensure_ascii=False))
        return
    public_times = read_public_times() if args.mode in ('start','prepare','prepare-web','submitting','plan') else None
    with closing(connect(OUT)) as db, db:
        if args.mode in ('start','search','renew','finish'):
            result = worker(db,args.mode,args.ref,public_times)
            db.commit()
            print(json.dumps(result,ensure_ascii=False))
        elif args.mode=='plan':
            print(json.dumps(plan(db,public_times),ensure_ascii=False))
        elif args.mode=='list':
            rows=db.execute('''SELECT id,event,angle,title,category,claim,status,updated,post,draft_id AS webId,at_kst AS scheduledAt
                               FROM articles LEFT JOIN web_drafts w ON w.article_id=id LEFT JOIN naver_schedule s ON s.article_id=id ORDER BY updated DESC''')
            for row in rows:
                if not args.ref or key(args.ref) in key(str(tuple(row))):
                    print(json.dumps(dict(row),ensure_ascii=False))
        elif args.mode in ('prepare','prepare-web'):
            d=load_draft(Path(args.ref))
            settings=cfg.load()
            reserve(db,d,web=args.mode=='prepare-web',path=Path(args.ref),settings=settings,public_times=public_times)
            path=OUT/(d['id']+'.html')
            with path.open('x',encoding='utf-8') as f:
                f.write(build([d],rules=cfg.visual(settings)))
            print(d['category'],path)
            due = next_publish_time(db, public_times, ident=d['id'])
            if due and due > datetime.fromisoformat(clock()):
                print('편집 가능 · 발행 가능 시각', due.isoformat())
        else:
            change(db,args.ref,args.mode,args.post,public_times=public_times,token=args.token,check_files=True,at=args.at)
            db.commit()
            print(args.mode,args.ref,args.post)


if __name__=='__main__':
    try:
        main()
    except (ValueError,KeyError,sqlite3.IntegrityError,OSError) as exc:
        sys.exit(str(exc))
