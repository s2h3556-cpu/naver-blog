"""Four-week Naver UV tracking. Only completed, evidenced days count."""
import csv
from datetime import date, datetime, timedelta, timezone
from io import StringIO
import re

import blog_settings as cfg

START = date(2026,12,21)
END = START+timedelta(days=27)
BASE = date(2026,12,13)
KST = timezone(timedelta(hours=9))
ADMIN = 'https://admin.blog.naver.com/s2h3556/stat/uv'
LOG = cfg.ROOT/'통계입력.csv'
WEEKLY = cfg.ROOT/'4주성과.csv'
HEAD = '블로그,날짜,근거,순방문자수,평균사용시간,증빙,참고수치'.split(',')


def read_log():
    if not LOG.exists():
        return b'','utf-8-sig',[],{}
    data=LOG.read_bytes()
    encoding='utf-8-sig'
    try:
        text=data.decode(encoding)
    except UnicodeDecodeError:
        encoding='cp949'
        text=data.decode(encoding)
    reader=csv.DictReader(StringIO(text))
    if reader.fieldnames!=HEAD:
        raise ValueError('통계입력.csv의 열 이름을 확인하세요.')
    rows=list(reader)
    by_date={}
    for row in rows:
        if None in row or None in row.values():
            raise ValueError('통계입력.csv의 열 개수를 확인하세요.')
        if row['블로그'].strip()!='s2h3556':
            continue
        d=date.fromisoformat(row['날짜'].strip())
        if d in by_date:
            raise ValueError(f'{d} 중복 기록 확인 필요')
        by_date[d]=row
    return data,encoding,rows,by_date


def record(day,visitors,today=None):
    today=today or datetime.now(KST).date()
    if not START<=day<=END or day>=today or type(visitors)!=int or visitors<0:
        raise ValueError('목표 기간 중 집계가 끝난 날짜와 일 순방문자 수를 확인하세요.')
    with cfg.edit_lock():
        merge_admin(day,visitors,None)


def merge_admin(day,visitors,seconds):
    """Called with the edit lock and verified, completed admin data only."""
    data,encoding,rows,by_date=read_log()
    row=by_date.get(day)
    if row is None:
        row=dict.fromkeys(HEAD,'')
        row.update(블로그='s2h3556',날짜=day.isoformat())
        rows.append(row)
    old=dict(row)
    links=[s.strip() for s in row['증빙'].split('|') if s.strip()]
    if row['근거']!='관리자통계':
        if row['순방문자수'].strip() or row['평균사용시간'].strip():
            raise ValueError('기존 출처와 다른 수치를 합칠 수 없습니다.')
        row['참고수치']=(row['참고수치']+' '+row['증빙']).strip()
        links=[]
    for key,value,url in [('순방문자수',visitors,ADMIN),('평균사용시간',seconds,ADMIN[:-2]+'averageDuration')]:
        if value is None:
            continue
        if row[key].strip() and row[key].strip()!=str(value):
            raise ValueError('이미 기록된 '+key+' 확인 필요. 그대로 보존했습니다.')
        row[key]=str(value)
        if url not in links:
            links.append(url)
    row.update(근거='관리자통계',증빙=' | '.join(links))
    if old==row:
        return
    stream=StringIO(newline='')
    writer=csv.DictWriter(stream,fieldnames=HEAD)
    writer.writeheader()
    writer.writerows(rows)
    if (LOG.read_bytes() if LOG.exists() else b'')!=data:
        raise ValueError('다른 창에서 통계가 변경됐습니다.')
    cfg.atomic(LOG,stream.getvalue().encode(encoding))


def report(target,today=None):
    today=today or datetime.now(KST).date()
    rows=read_log()[3]
    values={}
    for day,r in rows.items():
        raw=r['순방문자수'].strip()
        if day>=today or not r['증빙'].strip() or r['근거'].strip() not in ('관리자통계','공개통계'):
            continue
        if re.fullmatch(r'(?:\d+|\d{1,3}(?:,\d{3})+)명?',raw):
            values[day]=int(raw.rstrip('명').replace(',',''))
    def week(start):
        days=[start+timedelta(days=i) for i in range(7)]
        v=[values[d] for d in days if d in values]
        return dict(period=f'{start.month}/{start.day}~{days[-1].month}/{days[-1].day}',known=len(v),
                    average=round(sum(v)/7,1) if len(v)==7 else None,peak=max(v,default=None),
                    hits=sum(n>=target for n in v))
    weeks=[week(START+timedelta(days=i*7)) for i in range(4)]
    reached=sorted(d for d,n in values.items() if START<=d<=END and n>=target)
    missing=[d.isoformat() for d in (START+timedelta(days=i) for i in range(28))
             if d<today and d not in values]
    status=('달성' if reached else '시작 전' if today<START else '집계 중' if today<=END
            else '기록 미완료' if missing else '미달')
    return dict(target=target,start=START.isoformat(),end=END.isoformat(),status=status,
                first_hit=reached[0].isoformat() if reached else None,days_met=len(reached),
                baseline=week(BASE),weeks=weeks,missing=missing)


def weekly_data(today=None):
    today=today or datetime.now(KST).date()
    with WEEKLY.open(encoding='utf-8-sig',newline='') as fp:
        rows=list(csv.DictReader(fp))
    if len(rows)!=4:
        raise ValueError('4주성과.csv 기간을 확인하세요.')
    totals=[]
    for i,r in enumerate(rows):
        start=START+timedelta(days=7*i)
        end=start+timedelta(days=6)
        if r['시작일']!=str(start) or r['종료일']!=str(end):
            raise ValueError('4주성과.csv 시작일과 종료일이 다릅니다.')
        def number(key,source):
            val=r[key].strip().replace(',','')
            if not val or end>=today or not r[source].strip():
                return None
            if not val.isdecimal():
                raise ValueError(key+' 항목의 숫자를 확인하세요.')
            return int(val)
        imp=number('본문광고노출수','광고근거')
        clicks=number('본문광고클릭수','광고근거')
        totals.append(dict(seconds=number('평균사용시간_초','통계근거'),impressions=imp,clicks=clicks,
                           ctr=round(clicks*100/imp,2) if imp and clicks is not None else None,
                           revenue=number('블로그전체수입예정액_원','광고근거')))
    return totals


def overview(settings,today=None):
    result={'daily_target':settings['daily_uv_goal'],'seconds_target':settings['duration_goal'],
            'compare':'1주차 대비 4주차 본문 광고 클릭 수와 블로그 전체 수입 예정액 증가'}
    try:
        data=report(settings['daily_uv_goal'],today)
        result.update(data)
        weekly=weekly_data(today)
        for row,week in zip(data['weeks'],weekly):
            row['seconds']=week['seconds']
        for field in ('clicks','revenue'):
            a,b=weekly[0][field],weekly[-1][field]
            result[field]='미집계' if None in (a,b) else ('증가' if b>a else '동일' if a==b else '감소')
    except (ValueError,OSError,KeyError,TypeError,AttributeError,csv.Error) as exc:
        result['warning']='통계 입력 확인 필요 · '+str(exc)
    return result
