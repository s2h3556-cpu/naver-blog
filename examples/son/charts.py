"""MLS regular-season appearance data. Rebuild the three plots next to the draft."""
import csv
import os
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

base = Path(__file__).parent
with (base/'mls.csv').open(encoding='utf-8-sig') as src:
    rows = sorted((d, *map(int, nums)) for d, *nums in list(csv.reader(src))[1:])
assert len(rows) == len({r[0] for r in rows}) == 41
def summary(games):
    minutes, goals, left, right, head, sot, assists = [sum(c) for c in list(zip(*games))[1:]]
    shots = left + right + head
    return dict(n=len(games), minutes=minutes, goals=goals, left=left, right=right, head=head,
                sot=sot, assists=assists, shots=shots, rate=goals/shots, target=sot/shots,
                finish=goals/sot, shots90=shots*90/minutes, goals90=goals*90/minutes,
                sot90=sot*90/minutes, sot_list=[r[6] for r in games], zero=sum(r[6]==0 for r in games))
games = [[r for r in rows if r[0].startswith(y)] for y in ('2025','2026')]
years = list(map(summary,games))
ten = [summary(g[:10]) for g in games]
tail = summary(games[1][10:])
for s, exp in zip(years, [(10,806,9,13,22,1,20,3),(31,2550,7,52,53,4,32,15)]):
    assert tuple(s.values())[:8] == exp
for s in [*years,*ten,tail]:
    print({k:round(v,5) if isinstance(v,float) else v for k,v in s.items() if k!='sot_list'})
assert [s['zero'] for s in ten] == [0,7]
assert [s['sot'] for s in ten] == [20,4]
navy = '#08243A'
deep = '#051D30'
light = '#F7FAF9'
grey = '#4A6272'
line = '#D2DEE2'
pale = '#C1D4DE'
mint = '#54E0C0'
gold = '#FFD275'
teal = '#007765'
copper = '#99510A'
@lru_cache(maxsize=80)
def font(size, wt):
    f=ImageFont.truetype(os.environ.get('NOTO_SANS_KR','C:/Windows/Fonts/NotoSansKR-VF.ttf'),size)
    f.set_variation_by_axes([wt])
    return f
def txt(x,y,string,sz,color,weight=650,anchor='l',limit=None):
    f=font(sz,weight)
    l,t,r,b=draw.textbbox((0,0),string,font=f)
    w=r-l
    if limit is not None:
        assert w<=limit,(string,w,limit)
    x=round(x-{'l':0,'c':.5,'r':1}[anchor]*w)
    assert x>=0 and x+w<=1200, (x,w,string)
    draw.text((x-l,round(y-(t+b)/2)),string,font=f,fill=color)
def rect(x,y,w,h,c):
    draw.rectangle([x,y,x+w-1,y+h-1],fill=c)
def start(height,dark,label,title):
    global chart,draw
    chart=Image.new('RGB',(1200,height),navy if dark else light)
    draw=ImageDraw.Draw(chart)
    ink='white' if dark else navy
    accent=mint if dark else teal
    rect(64,52,12,35,accent)
    txt(96,69,label,37,accent,730,limit=970)
    txt(64,164,title,70,ink,870,limit=1080)
    rect(64,238,1072,3,'#386076' if dark else line)
def end(name):
    chart.save(base/name,optimize=True)
start(968,True,'손흥민   /   LAFC  ·  MLS 정규시즌','90분당 슈팅은 비슷했지만')
for x in range(4):
    rect(1000+36*x,49,4,48,'#36627B')
for y in (49,72,95):
    rect(998,y,113,3,'#36627B')
draw.line([(990,101),(990,40),(1118,40),(1118,101)],fill=pale,width=7)
for i,(label,key,unit) in enumerate([('슈팅','shots90','개'),('득점','goals90','골')]):
    y=308+i*297
    txt(64,y,label,50,'white',760)
    for j,s in enumerate(years):
        yy=y+85+91*j
        val=s[key]
        col=(mint,gold)[j]
        txt(66,yy,str(2025+j),45,'white',650)
        rect(222,yy-21,666,42,'#21465B')
        rect(222,yy-21,round(666*val/4.25),42,col)
        txt(1135,yy,f'{val:.2f}{unit}',62,col,800,'r',226)
rect(64,847,1072,3,'#386076')
txt(600,903,'2025년  806분     /     2026년  2,550분 출전',40,pale,560,'c',1072)
end('per90.png')

start(1050,False,'손흥민   /   MLS 정규시즌  ·  슈팅 분석','두 단계에서 낮아진 득점률')
for i,(label,key,k1,k2) in enumerate([('전체 슈팅 중 유효슈팅','target','sot','shots'),('유효슈팅 중 득점','finish','goals','sot')]):
    y=310+i*318
    txt(64,y,label,53,navy,800)
    for j,s in enumerate(years):
        yy=y+91+j*92
        val=s[key]
        col=(teal,copper)[j]
        txt(64,yy,str(2025+j),44,navy,640)
        rect(213,yy-20,462,40,'#DFE9E8')
        rect(213,yy-20,round(462*val),40,col)
        txt(916,yy,f"{s[k1]} / {s[k2]}",42,grey,570,'r',215)
        txt(1137,yy,f'{val:.1%}',57,col,850,'r',211)
    rect(64,y+247,1072,3,line)
rect(0,925,1200,125,navy)
txt(64,988,'슈팅 대비 득점',42,'white',680)
txt(1136,988,'25.0%  →  6.4%',58,gold,800,'r')
end('conversion.png')

start(1140,True,'손흥민   /   각 시즌 MLS 정규리그 출전 순서','첫 10경기, 유효슈팅은 몇 개?')
for j,s in enumerate(ten):
    y=310+394*j
    c=(mint,gold)[j]
    txt(64,y,str(2025+j)+'년',52,'white',780)
    txt(1135,y,f"유효슈팅 {s['sot']}개",53,c,800,'r')
    bottom=y+246
    for i,n in enumerate(s['sot_list']):
        x=114+i*108
        if n:
            rect(x-29,bottom-36*n,58,36*n,c)
        else:
            rect(x-29,bottom-5,58,5,'#90AFBF')
        txt(x,bottom-n*36-35,str(n),47,c if n else pale,760,'c')
        txt(x,bottom+42,str(i+1),36,pale,550,'c')
    rect(64,bottom,1072,3,'#638494')
rect(0,1027,1200,113,deep)
txt(600,1083,'유효슈팅 0개인 경기     2025년 0회   /   2026년 7회',39,'white',660,'c',1090)
end('first10.png')
