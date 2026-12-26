"""Shared settings for the Naver publishing worker and the desktop editor."""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import tempfile
import tomllib
from unicodedata import normalize

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / '블로그 운영 설정.json'
CONNECTIONS = ROOT / 'connections.local.json'


def read_connections(path=CONNECTIONS):
    if not path.exists():
        return {}
    data=json.loads(path.read_text('utf-8-sig'))
    patterns={'pc_task_id':r'[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}',
              'web_page':r'page_[a-zA-Z0-9_-]{1,128}', 'web_task_id':r'[a-fA-F0-9]{32}'}
    if not isinstance(data,dict) or set(data)-patterns.keys():
        raise ValueError('connections.local.json 항목을 확인하세요.')
    for key,value in data.items():
        if not isinstance(value,str) or (value and not re.fullmatch(patterns[key],value)):
            raise ValueError('연결 ID 형식을 확인하세요. '+key)
    return data


links = read_connections()
TASK_ID = links.get('pc_task_id','')
TASK = Path.home()/'.codex/automations'/(TASK_ID or 'unconfigured')/'automation.toml'
WEB_ID = links.get('web_task_id','')
WEB = 'https://chatgpt.com/scheduled' + ('?automationId='+WEB_ID+'&automationSource=cloud' if WEB_ID else '')
PRIORITIES = ('경기·화제 소식 우선', '한국 선수 우선', '관심 구단 우선', '자체 분석 우선')
ORIGINS = ('외신과 직접 작성', '직접 작성만', '외신 기반만')
QUEUE = ('동순위면 웹 원고 우선', '동순위면 새 원고 우선', '웹 원고 사용 안 함')
IMAGES = ('사진·도표·AI 삽화 허용', 'AI 삽화 제외', '직접 촬영·제작한 도표만')
CHOICES = dict(priority=PRIORITIES, origins=ORIGINS, queue=QUEUE, images=IMAGES)
DEFAULTS = dict(enabled=True, daily_limit=10, daily_uv_goal=500, duration_goal=100, publish_gap=15, search_gap=15, priority=PRIORITIES[0],
                origins=ORIGINS[0], queue=QUEUE[0], teams='맨유, 레알 마드리드, 바르셀로나, 아틀레티코 마드리드',
                players='손흥민, 이강인, 김민재, 이재성', exclude='', note='',
                match=5, guide=3, people=2, min_images=1, image_chars=450, first_image=250,
                image_gap=550, images=IMAGES[0], max_tags=30, schedule_request=None)
LIMITS = {
    'daily_limit': ('하루 발행 한도', 1, 1440),
    'daily_uv_goal':('하루 순방문자 목표',1,100000000), 'duration_goal':('평균 사용 시간 목표',1,86400),
    'publish_gap': ('최소 발행 간격', 15, 1440), 'search_gap': ('최소 검색 간격', 15, 1440),
    'match': ('한국 선수 경기 분석',0,10), 'guide': ('축구 해설',0,10), 'people': ('해외 인물',0,10),
    'min_images': ('최소 이미지 수',1,100), 'image_chars': ('이미지 한 장당 글자 수',1,10000),
    'first_image': ('첫 이미지 위치',0,10000), 'image_gap': ('이미지 사이 본문',1,10000),
    'max_tags': ('최대 태그 수',1,30)
}
LABELS = dict(enabled='네이버 발행',priority='기사 선택',origins='작성 방식',queue='대기 원고',
              teams='관심 구단',players='관심 선수',exclude='제목 제외어',note='추가 편집 요청',
              images='이미지 종류', **{k:v[0] for k,v in LIMITS.items()})
MIX = ('match','guide','people')
VISUAL = ('min_images','image_chars','first_image','image_gap','max_tags','images')


def validate(raw):
    if isinstance(raw,dict) and 'daily_limit' not in raw:
        raw=dict(raw,daily_limit=DEFAULTS['daily_limit'])
    # Keep settings and backups from before the goal tab was added.
    if isinstance(raw,dict) and set(raw)==set(DEFAULTS)-{'daily_uv_goal','duration_goal'}:
        raw=dict(raw,daily_uv_goal=DEFAULTS['daily_uv_goal'],duration_goal=DEFAULTS['duration_goal'])
    if not isinstance(raw,dict) or set(raw)!=set(DEFAULTS):
        raise ValueError('설정 항목이 빠졌거나 버전이 다릅니다. 이전 저장본을 복구하세요.')
    d=raw.copy()
    for k,value in d.items():
        if k=='schedule_request':
            if value is not None and (not isinstance(value,dict) or set(value)!={'from','to'}
                    or type(value['from']) is not int or type(value['to']) is not int
                    or not 15 <= value['to'] <= 1440 or value['from'] < 1):
                raise ValueError('PC 예약 주기를 확인하세요.')
            continue
        if type(value) is not type(DEFAULTS[k]):
            raise ValueError(f'{LABELS[k]} 값을 확인하세요.')
        if k in LIMITS:
            name,low,high=LIMITS[k]
            if not low<=value<=high:
                raise ValueError(f'{name} 값은 {low}~{high} 사이 정수로 입력하세요.')
        elif k in CHOICES and value not in CHOICES[k]:
            raise ValueError(f'{LABELS[k]} 선택을 확인하세요.')
        elif isinstance(value,str):
            d[k]=value.strip()
            if len(d[k])>1000 or any(ord(c)<32 and c not in '\n\t' for c in value):
                raise ValueError(f'{LABELS[k]} 값은 1,000자 이내로 적어 주세요.')
    if sum(d[k] for k in MIX)!=10:
        raise ValueError('기획 세 항목의 합이 10편이 되도록 맞춰 주세요.')
    if d['first_image']>d['image_gap']:
        raise ValueError('첫 사진까지의 글자 수는 연속 본문 한도 이하여야 합니다.')
    if d['priority']==PRIORITIES[3] and d['origins']==ORIGINS[2]:
        raise ValueError('자체 분석을 우선하려면 직접 작성을 허용하세요.')
    if d['priority']==PRIORITIES[2] and not d['teams']:
        raise ValueError('우선할 구단을 한 곳 이상 입력하세요.')
    return d


def snapshot(path=None):
    path=path or CONFIG
    data=path.read_bytes()
    try:
        d=validate(json.loads(data.decode('utf-8-sig')))
    except (ValueError,UnicodeError) as exc:
        raise ValueError(f'{path.name} 확인 필요 · {exc}') from exc
    return d,sha256(data).hexdigest()


def load():
    return snapshot()[0]


def backup():
    return CONFIG.with_suffix('.json.bak')


def atomic(path,data):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False,prefix=path.name+'.',suffix='.tmp') as fp:
        tmp=Path(fp.name)
        try:
            fp.write(data)
            fp.flush()
            os.fsync(fp.fileno())
        except Exception:
            fp.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)


@contextmanager
def edit_lock():
    with CONFIG.with_suffix('.lock').open('a+b') as fp:
        fp.seek(0)
        if os.name=='nt':
            import msvcrt
            msvcrt.locking(fp.fileno(),msvcrt.LK_LOCK,1)
        else:
            import fcntl
            fcntl.flock(fp,fcntl.LOCK_EX)
        yield


def revision():
    return sha256(CONFIG.read_bytes()).hexdigest() if CONFIG.exists() else None


def writer_data(d):
    return ('window.blogRules='+json.dumps(visual(d),ensure_ascii=False)+';\n').encode()


def save(raw,expected):
    new=validate(raw)
    encoded=(json.dumps(new,ensure_ascii=False,indent=2)+'\n').encode()
    with edit_lock():
        if revision()!=expected:
            raise ValueError('다른 창에서 설정이 바뀌었습니다. F5로 다시 불러와 주세요.')
        js=CONFIG.with_name('writer-options.js')
        if CONFIG.exists():
            try:
                previous,_=snapshot()
            except ValueError:
                previous=None
            if previous==new:
                if not js.exists() or js.read_bytes()!=writer_data(new):
                    atomic(js,writer_data(new))
                return snapshot()
            if previous is not None:
                atomic(backup(),CONFIG.read_bytes())
        old_js=js.read_bytes() if js.is_file() else None
        atomic(js,writer_data(new))
        try:
            atomic(CONFIG,encoded)
        except Exception:
            if old_js is None:
                js.unlink(missing_ok=True)
            else:
                atomic(js,old_js)
            raise
        stored,stamp=snapshot()
        if stored!=new:
            raise ValueError('저장 결과를 다시 확인하세요.')
        return stored,stamp


def task_info():
    if not TASK_ID:
        raise ValueError("PC 예약이 연결되지 않았습니다.")
    with TASK.open('rb') as fp:
        t=tomllib.load(fp)
    if t.get('id')!=TASK_ID or t.get('kind')!='cron':
        raise ValueError('연결된 PC 예약 작업을 확인하세요.')
    rule=t.get('rrule','').removeprefix('RRULE:').strip()
    r=dict(item.split('=',1) for item in rule.split(';') if '=' in item)
    scale={'MINUTELY':1,'HOURLY':60,'DAILY':1440}.get(r.get('FREQ'))
    t['minutes']=int(r.get('INTERVAL','1'))*scale if scale and set(r)<={'FREQ','INTERVAL'} else None
    return t


def schedule_state(d):
    req=d['schedule_request']
    if not req:
        return {'status':'unchanged'}
    try:
        t=task_info()
    except (OSError,ValueError):
        return {'status':'unavailable'}
    current=t['minutes']
    if current==req['to']:
        return {'status':'applied','minutes':current}
    if current!=req['from'] or t.get('status')!='ACTIVE':
        return {'status':'conflict','minutes':current}
    return {'status':'pending','id':TASK_ID,'minutes':current,'requested':req['to']}


def schedule_payload():
    d = load()
    state = schedule_state(d)
    if state['status']!='pending':
        return state
    t=task_info()
    if t['status']!='ACTIVE' or t['minutes']!=state['minutes'] or load()['schedule_request']!=d['schedule_request']:
        raise ValueError('PC 예약 설정이 바뀌었습니다. 다시 확인하세요.')
    if t['target'].get('type')!='project' or t.get('execution_environment')!='local':
        raise ValueError('PC 프로젝트의 예약 작업인지 확인하세요.')
    fields=dict(mode='update',kind='cron',id=TASK_ID,executionEnvironment='local',
                name=t['name'],projectId=t['target']['project_id'],model=t['model'],
                reasoningEffort=t['reasoning_effort'],status=t['status'],prompt=t['prompt'],
                rrule='FREQ=MINUTELY;INTERVAL='+str(state['requested']))
    if 'notification_policy' in t:
        fields['notificationPolicy']=t['notification_policy']
    return {'status':'pending','arguments':fields}


def clear_schedule():
    d,stamp=snapshot()
    if schedule_state(d)['status']!='applied':
        raise ValueError('저장한 실행 주기와 PC 예약 주기가 다릅니다.')
    save(dict(d,schedule_request=None),stamp)


def mix(d):
    return {k:d[k] for k in MIX}


def visual(d):
    return {k:d[k] for k in VISUAL}


def summary(d):
    return {LABELS[k]:v for k,v in d.items() if k in LABELS}


def ensure_enabled(d):
    if not d['enabled']:
        raise ValueError('블로그 설정에서 네이버 발행을 껐습니다. 발행하지 않습니다.')


def check_article(article,d,web=False):
    if web and d['queue']==QUEUE[2]:
        raise ValueError('웹 원고 사용이 꺼져 있습니다.')
    if d['origins']==ORIGINS[1] and article.get('origin','report')!='original':
        raise ValueError('직접 작성 원고만 발행하도록 설정돼 있습니다.')
    if d['origins']==ORIGINS[2] and article.get('origin','report')!='report':
        raise ValueError('외신 기반 원고만 발행하도록 설정돼 있습니다.')
    title=normalize('NFKC',article['title']).casefold()
    for item in re.split(r'[,，\n]',d['exclude']):
        if item.strip() and normalize('NFKC',item.strip()).casefold() in title:
            raise ValueError('제목에 제외어가 들어 있습니다. '+item.strip())
    if len(article['tags'].split(','))>d['max_tags']:
        raise ValueError(f"태그를 {d['max_tags']}개 이내로 줄이세요.")
    for photo in article.get('photos') or []:
        if not isinstance(photo,dict):
            raise ValueError('이미지 정보를 확인하세요.')
        kind=photo.get('kind','source')
        if (kind=='ai' and d['images']!=IMAGES[0]) or (kind=='source' and d['images']==IMAGES[2]):
            raise ValueError('허용한 이미지 종류를 확인하세요. '+d['images'])
