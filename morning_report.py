"""Produce a private KST morning brief, with a per-date receipt for late updates."""
import argparse
from datetime import date, time
import json

import daily_review as review

FIELDS=(*review.REQUIRED,'views','total_likes','total_comments','search_share','query_share')
TOTALS=('uv','views','seconds','clicks','revenue','total_likes','total_comments','search_share')
MORNING=time(9,30)


def latest_due(now):
    local=now.astimezone(review.KST)
    return local.date()-review.DAY*(1 if local.time()>=MORNING else 2)


def receipt(day):
    path=review.ROOT/'아침보고'/(str(day)+'.json')
    if not path.exists():
        return None
    data=json.loads(path.read_text(encoding='utf-8'))
    if data['date']!=str(day) or data['blog']!=review.BLOG or not isinstance(data['fields'],list):
        raise ValueError('보고 이력 확인 필요')
    return set(data['fields'])


def prepare(now=None,*,login_day=None):
    now=(now or review.now_kst()).astimezone(review.KST)
    day=login_day or now.date()-review.DAY
    if login_day and day!=latest_due(now):
        raise ValueError('로그인 시점의 최근 보고 대상일을 확인하세요.')
    done=receipt(day)
    result=dict(date=str(day),today=str(now.date()),action='skip')
    if done is not None and (login_day or done.issuperset(review.REQUIRED)):
        return result
    r,a=review.analyze(day)
    known={k for k in FIELDS if k in r}
    missing=review.missing(r)
    added=known-(done or set())
    result['missing']=missing
    if done is not None:
        if not added.intersection(review.REQUIRED):
            result['action']='check'
            return result
        action='supplement'
    elif not login_day and (now.time()<MORNING or (missing and now.time()<time(11,30))):
        result['action']='wait'
        return result
    else:
        action='morning'
    before=day-review.DAY
    try:
        prev=review.read_day(before,review.goal.read_log()[3])
    except review.ERRORS:
        prev={}
    current={k:r.get(k) for k in TOTALS}
    previous={k:prev.get(k) for k in TOTALS}
    delta={k:review.change(r,prev,k) for k in TOTALS}
    if delta['search_share'] is not None:
        delta['search_share']=round(delta['search_share'],2)
    token=','.join(sorted(known)) or 'none'
    result.update(action=action,newFields=sorted(added),metrics=current,previousDate=str(before),
                  previous=previous,delta=delta,previous7dayMeanUV=a['prior_uv'],
                  markCommand=f'python -B -X utf8 morning_report.py mark {day} {token}')
    if login_day:
        result['markCommand']+=' --login'
    top=a['ranked'][:5]
    result['top']=[dict(p,url=f"https://blog.naver.com/{review.BLOG}/{p['id']}") for p in top]
    result['moreTied']=sum(p['rank']==top[-1]['rank'] for p in a['ranked'][5:]) if top else 0
    result['queries']=r.get('queries',[])[:10]
    result['queryShare']=r.get('query_share',{})
    result['advice']=a['advice']
    result['sources']=r['sources']
    return result


def mark(day,token,now=None,*,login=False):
    now=(now or review.now_kst()).astimezone(review.KST)
    if day!=(latest_due(now) if login else now.date()-review.DAY):
        raise ValueError('현재 보고 대상일만 기록합니다.')
    fields=set(token.split(',')) if token!='none' else set()
    with review.cfg.edit_lock():
        old=receipt(day)
        if old is not None and (login or fields<=old):
            return dict(action='skip')
        brief=prepare(now,login_day=day if login else None)
        if brief['action'] not in ('morning','supplement'):
            raise ValueError('현재 보고할 항목이 없습니다.')
        if fields!=set(brief['newFields'])|(old or set()):
            raise ValueError('실적이 갱신됐습니다. 최신 보고 자료를 다시 확인하세요.')
        directory=review.ROOT/'아침보고'
        directory.mkdir(parents=True,exist_ok=True)
        review.save_json(directory/(str(day)+'.json'),
                         dict(date=str(day),blog=review.BLOG,fields=sorted(fields),
                              recordedAt=now.isoformat(timespec='seconds')))
        return dict(action=brief['action'],date=str(day),recorded=True)


def main():
    cli=argparse.ArgumentParser()
    sub=cli.add_subparsers(dest='action')
    cmd=sub.add_parser('mark')
    cmd.add_argument('day',type=date.fromisoformat)
    cmd.add_argument('fields')
    cmd.add_argument('--login',action='store_true')
    sub.add_parser('login').add_argument('day',type=date.fromisoformat)
    args=cli.parse_args()
    if args.action=='mark':
        out=mark(args.day,args.fields,login=args.login)
    else:
        out=prepare(login_day=args.day if args.action=='login' else None)
    print(json.dumps(out,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
