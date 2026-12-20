"""Naver daily review. Input comes from the signed-in PC's visible reports."""
import argparse
import csv
import json
from datetime import date, datetime, timedelta
from pathlib import Path
import re
import sys

import blog_settings as cfg
import visitor_goal as goal

BLOG='s2h3556'
ROOT=cfg.ROOT/'원고'/'일별분석'
START=date(2026,12,19)
DAY=timedelta(days=1)
KST=goal.KST
ADMIN='https://admin.blog.naver.com/'+BLOG+'/stat/'
REPORT='https://adpost.naver.com/report/revenue'
LINKS={'uv':'uv','seconds':'averageDuration','posts':'rank_pv','queries':'referer',
       'views':'visit_pv','likes':'rank_like','comments':'rank_comment',
       'total_likes':'today','total_comments':'today','search_share':'referer','query_share':'referer'}
ADS=('clicks','revenue','impressions','body_clicks','body_impressions')
REQUIRED=('uv','seconds','posts','queries','clicks','revenue')
LABELS=dict(uv='순방문자',seconds='평균 사용 시간',posts='조회수 순위',queries='검색 유입어',
            clicks='광고 클릭',revenue='수입 예정액',body_clicks='본문 광고 클릭')
POLICY='기존 순서와 화제성을 먼저 적용하고 비슷한 후보에서만 가산합니다. 다른 주제도 계속 검토하며 같은 사실을 다시 쓰지 않습니다.'
ERRORS=(OSError,ValueError,KeyError,TypeError,AttributeError,csv.Error)


def now_kst():
    return datetime.now(KST)


def number(v):
    if type(v) is not int or v<0:
        raise ValueError('확인된 0 이상의 정수만 기록하세요.')
    return v


def short(s,limit):
    if not isinstance(s,str) or not 0<len(s.strip())<=limit or not s.isprintable():
        raise ValueError('제목과 검색어는 한 줄로 확인하세요.')
    return s.strip()


def checked(key,value):
    if key=='search_share':
        if type(value) not in (int,float) or not 0<=value<=100:
            raise ValueError('보고서에 표시된 백분율을 확인하세요.')
        return value
    if key=='query_share':
        if not isinstance(value,dict) or len(value)>10:
            raise ValueError('검색어별 비중을 확인하세요.')
        return {short(k,100):checked('search_share',v) for k,v in value.items()}
    if key=='queries':
        if not isinstance(value,list) or len(value)>30:
            raise ValueError('검색어 목록 확인 필요')
        return list(dict.fromkeys(short(q,100) for q in value))
    if key!='posts':
        return number(value)
    if not isinstance(value,list) or len(value)>300:
        raise ValueError('조회수 순위 목록 확인 필요')
    posts={}
    for p in value:
        if (not isinstance(p,dict) or set(p)-{'id','title','views','likes','comments'}
                or not re.fullmatch('[0-9]{1,20}',str(p.get('id','')))):
            raise ValueError('게시물 번호와 필드 확인 필요')
        ident=str(p['id'])
        if ident in posts:
            raise ValueError('동일 게시물 중복')
        post=dict(id=ident,title=short(p['title'],300),views=number(p['views']))
        for field in ('likes','comments'):
            if field in p:
                post[field]=number(p[field])
        posts[ident]=post
    return sorted(posts.values(),key=lambda p:-p['views'])


def save_json(path,obj):
    ROOT.mkdir(parents=True,exist_ok=True)
    cfg.atomic(path,(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))


def read_day(day,rows):
    path=ROOT/(str(day)+'.json')
    r={'date':str(day),'blog':BLOG,'sources':{}}
    if path.exists():
        r=json.loads(path.read_text(encoding='utf-8-sig'))
        if r['blog']!=BLOG or r['date']!=str(day) or not isinstance(r['sources'],dict):
            raise ValueError('분석 날짜 또는 블로그 확인 필요')
        for k in (*LINKS,*ADS):
            if k in r:
                if r['sources'].get(k)!=(ADMIN+LINKS[k] if k in LINKS else REPORT):
                    raise ValueError('통계 출처 확인 필요')
                r[k]=checked(k,r[k])
    row=rows.get(day)
    if row and row['근거']=='관리자통계' and row['증빙'].strip():
        for key,field in [('uv','순방문자수'),('seconds','평균사용시간')]:
            value=row[field].strip()
            if re.fullmatch('[0-9]+',value):
                r[key]=int(value)
                r['sources'][key]=ADMIN+LINKS[key]
    return r


def missing(r):
    return [k for k in REQUIRED if k not in r]


def record(payload,now=None):
    now=(now or now_kst()).astimezone(KST)
    if not isinstance(payload,dict) or set(payload)-{'date','blog','admin','adpost'} or payload.get('blog')!=BLOG:
        raise ValueError('블로그와 입력 형식을 확인하세요.')
    d=date.fromisoformat(payload['date'])
    if d>=now.date():
        raise ValueError('한국시간 기준 완료일만 기록합니다.')
    values={}
    for section,keys in [('admin',LINKS),('adpost',ADS)]:
        part=payload.get(section,{})
        if not isinstance(part,dict) or any(k not in keys or k in ('likes','comments') for k in part):
            raise ValueError(section+' 항목과 출처를 확인하세요.')
        for k,v in part.items():
            values[k]=checked(k,v)
    if not values:
        raise ValueError('확인한 항목만 입력하세요.')
    with cfg.edit_lock():
        r=read_day(d,goal.read_log()[3])
        for k,v in values.items():
            if k in r and r[k]!=v:
                raise ValueError(str(d)+' 기존 '+k+' 기록과 다릅니다. 원자료를 보존했습니다.')
            r[k]=v
            r['sources'][k]=ADMIN+LINKS[k] if k in LINKS else REPORT
        for name in ('likes','comments'):
            if any(name in p for p in r.get('posts',[])):
                r['sources'][name]=ADMIN+LINKS[name]
        for part,total in [('body_clicks','clicks'),('body_impressions','impressions')]:
            if part in r and total in r and r[part]>r[total]:
                raise ValueError('본문 실적과 전체 합계를 대조하세요.')
        if not set(r.get('query_share',{})).issubset(r.get('queries',[])):
            raise ValueError('유입어 목록에 있는 주제어의 비중만 저장하세요.')
        if 'uv' in values or 'seconds' in values:
            goal.merge_admin(d,values.get('uv'),values.get('seconds'))
        r['checked_at']=now.isoformat(timespec='minutes')
        save_json(ROOT/(str(d)+'.json'),r)
        return dict(date=str(d),saved=list(values),missing=missing(r))


def schedule(now=None,take=False):
    """Reserve at most one attempt per day/slot, shared by overlapping PC jobs."""
    now=(now or now_kst()).astimezone(KST)
    y=now.date()-DAY
    slot=max(x for x in (0,8,11,15,20) if x<=now.hour)
    with cfg.edit_lock():
        rows=goal.read_log()[3]
        path=ROOT/'확인시각.json'
        attempts=json.loads(path.read_text('utf-8')) if path.exists() else {}
        if attempts.get('date')!=str(now.date()):
            attempts={'date':str(now.date()),'checked':{}}
        checks=attempts['checked']
        due=[]
        pending=[]
        # Yesterday first. Catch up older days independently, one per run.
        for i in range(7):
            day=y-DAY*i
            if day<START:
                break
            try:
                fields=missing(read_day(day,rows))
            except ERRORS:
                pending.append(dict(date=str(day),warning='기존 기록 확인 필요'))
                continue
            if not fields:
                continue
            item=dict(date=str(day),fields=fields)
            pending.append(item)
            if (checks.get(str(day))==slot or
                    (i and (str(day) in checks or any(t['date']!=str(y) for t in due)))):
                continue
            due.append(item)
            if take:
                checks[str(day)]=slot
        if take and due:
            save_json(path,attempts)
        return dict(yesterday=str(y),due=due,pending=pending,slot=slot,
                    action=('collect' if take else 'due') if due else 'skip')


def change(r,prev,key):
    if key not in r or key not in prev:
        return None
    return r[key]-prev[key]


def analyze(day=None):
    day=day or now_kst().date()-DAY
    rows=goal.read_log()[3]
    r=read_day(day,rows)
    try:
        prev=read_day(day-DAY,rows)
    except ERRORS:
        prev={}
    delta={k:change(r,prev,k) for k in LABELS if k not in ('posts','queries')}
    recent=[int(rows[d]['순방문자수']) for d in (day-i*DAY for i in range(1,8))
            if d in rows and rows[d]['순방문자수'].isdecimal()
            and rows[d]['근거']=='관리자통계' and rows[d]['증빙'].strip()]
    posts=r.get('posts',[])
    ranked=[]
    for i,p in enumerate(posts):
        if i==0 or p['views']!=posts[i-1]['views']:
            rank=i+1
        ranked.append(dict(p,rank=rank))
    # One-view ties carry no topic preference without another signal.
    leaders=[p for p in ranked if (p['rank']<=3 and p['views']>=2) or
             p.get('likes',0)>0 or p.get('comments',0)>0]
    advice=[]
    if delta['uv'] is not None and delta['uv']<0:
        advice.append('실제 검색어와 오늘 경기의 새 사실을 대조하고 제목 첫머리에 주인공과 결과를 담습니다.')
    if delta['seconds'] is not None and delta['seconds']<0:
        advice.append('평균 사용 시간이 줄었습니다. 첫 두 문장에서 답하고, 비교 기록과 다음 일정은 앞쪽에 배치합니다.')
    if not advice:
        advice.append('첫 문단에서 답을 주고 관련 글과 다음에 확인할 기록을 연결합니다.')
    if not leaders:
        advice.append('뚜렷한 상위 글이 없어 글별 가산은 보류합니다.')
    elif max(p['views'] for p in leaders)<5:
        advice.append('상위 글도 조회가 5회 미만입니다. 관련 새 소식이 있을 때만 약하게 반영합니다.')
    if delta['clicks'] is not None and delta['revenue'] is not None and delta['clicks']>0 and delta['revenue']<=0:
        advice.append('클릭 증가가 수입 증가로 이어지지 않았습니다. 광고 관련 편집은 바꾸지 않습니다.')
    return r,dict(delta=delta,ranked=ranked,leaders=leaders,advice=advice,
                  prior_uv=round(sum(recent)/7,1) if len(recent)==7 else None)


def brief(day=None):
    """Local editorial signals only. No raw advertising metrics in the plan."""
    try:
        r,a=analyze(day)
        def trend(v):
            return '비교 대기' if v is None else '증가' if v>0 else '감소' if v<0 else '동일'
        interests=[dict(title=p['title'],rank=p['rank'],post='https://blog.naver.com/'+BLOG+'/'+p['id'])
                   for p in a['leaders'][:10]]
        return dict(date=r['date'],pending=[LABELS[k] for k in missing(r)],policy=POLICY,
                    signals=interests,queries=r.get('queries',[])[:10],advice=a['advice'],
                    trends={LABELS[k]:trend(v) for k,v in a['delta'].items()})
    except ERRORS:
        return dict(policy=POLICY,signals=[],queries=[],warning='일별 통계 오류. 기본 기사 선정 순서를 유지하세요.')


def apply_to(followups,review):
    """Stable preference within the existing list. Never filter out a candidate."""
    ids={p['post'].split('/')[-1] for p in review['signals']}
    def matching(item):
        post=(item.get('post') or '').split('?')[0].rstrip('/').split('/')[-1]
        return post in ids
    return sorted(followups,key=matching,reverse=True)


def display(day):
    r,a=analyze(day)
    def value(k,unit):
        if k not in r:
            return '미확인'
        n=r[k]
        diff=a['delta'].get(k)
        val=f'{n//60}분 {n%60}초' if k=='seconds' else f'{n:,}{unit}'
        return val+(f'  ({diff:+,}{unit})' if diff is not None else '')
    metrics=[(LABELS[k],value(k,u)) for k,u in [('uv','명'),('seconds','초'),('clicks','회'),('revenue','원')]]
    notes=['본문 클릭  '+value('body_clicks','회')]
    if a['prior_uv'] is not None:
        notes.append(f"이전 7일 일평균 순방문자  {a['prior_uv']}명")
    if 'views' in r:
        notes.append(f"전체 조회  {r['views']:,}회")
    posts=[]
    for p in a['ranked']:
        extras=''.join(f"   {label} {p[k]}" for k,label in [('likes','공감'),('comments','댓글')] if k in p)
        posts.append(f"{p['rank']}위   {p['views']}회{extras}    {p['title']}")
    queries='  ·  '.join(r.get('queries',[])) or ('검색어 없음' if 'queries' in r else '확인 대기')
    status='확인 대기  '+', '.join(LABELS[k] for k in missing(r)) if missing(r) else '기본 지표 확인 완료'
    return dict(metrics=metrics,notes='     |     '.join(notes),status=status,
                advice='\n'.join(a['advice']+[POLICY]),queries=queries,
                posts='\n'.join(posts) or ('순위 없음' if 'posts' in r else '확인 대기'))


def main():
    cli=argparse.ArgumentParser()
    sub=cli.add_subparsers(dest='action',required=True)
    for name in ('status','take','brief'):
        sub.add_parser(name)
    sub.add_parser('record').add_argument('input',nargs='?',default='-')
    args=cli.parse_args()
    if args.action=='record':
        raw=sys.stdin.buffer.read() if args.input=='-' else Path(args.input).read_bytes()
        out=record(json.loads(raw.decode('utf-8-sig')))
    elif args.action=='brief':
        out=brief()
    else:
        out=schedule(take=args.action=='take')
    print(json.dumps(out,ensure_ascii=False,indent=2))


if __name__=='__main__':
    try:
        main()
    except ERRORS as exc:
        raise SystemExit('일별 분석 입력 확인 필요 · '+str(exc))
