'use strict';
const get=id=>document.getElementById(id);
const home='https://blog.naver.com/';
const owner=home+'s2h3556/';
const stories=[
 {pic:'Coach',label:'감독 교체',date:'10.31',title:'‘손흥민 은사’ 포체티노, 결국 맨유로! 에메리 보상금만 최대 2,400만 유로?',key:'coach',id:'224460158658'},
 {pic:'Transfer',label:'이적시장',date:'10.31',title:'‘시속 36.3km’ 아라우호, 경합 5전 전승! 리버풀 5,500만 유로 쓸까',key:'deal',id:'224460152999'},
 {pic:'Stadium',label:'구장 소식',date:'10.30',title:'산시로를 대신할 7만 1,500석 새 구장, 팬들 반응은?',id:'224459581100'},
 {pic:'Award',label:'선수 소식',date:'10.26',title:'73골을 넣은 해리 케인, 발롱도르 지지를 받은 이유',id:'224454029715'}
];
const rows=[
['agentwannabe','SPOTLIGHT','35,829','종목별 메뉴와 185px 정사각형 사진','224427328483','감독의 발언과 다음 경기 관전 포인트를 연결'],
['forehfrhdiddl','오늘의 스포츠픽','81,719','128px 타이틀 영역 아래 200px 정사각형 사진','224522191601','이전 계약과 현재 기록을 비교해 금액에 맥락을 제공'],
['ryan901','스포츠에미친인간','59,123','인물형 배너와 200px 정사각형 사진','224522852274','경력의 전환점을 시간순으로 배치'],
['jelpy0706','레미','19,019','노란색으로 제목과 메뉴를 연결하고 200px 정사각형 사진 배치','224522597979','이전 선수와 새 선수를 같은 기준으로 비교'],
['baekhw1','빠게룽','41,491','대형 배경 사진 다음에 186px 정사각형 사진','224351464775','경기 결과를 먼저 알려주고 평점은 별도 소제목으로 분리'],
['kwonhc11','더 해피라이프','8,850','300px 풍경 타이틀 아래 32px 제목과 본문','224522395573','팀 순위와 상대 전적으로 경기 결과를 해석']
];
const external=(url,text)=>'<a href="'+url+'" target="_blank" rel="noopener">'+text+'</a>';
get('bench').innerHTML=rows.map(([id,n,uv,look,post,idea])=>'<tr><td>'+external(home+id,n)+'</td><td>'+external('https://www.ndex.kr/data/'+id,uv)+'</td><td>'+look+'</td><td>'+external(home+id+'/'+post,idea)+'</td></tr>').join('');
for (const s of stories) {
 const img='<img src="images/'+s.pic+'.png" width="1254" height="1254" alt="">';
 const content=img+'<span class="meta">'+s.label+'<time>'+s.date+'</time></span><strong>'+s.title+'</strong>';
 const tile=s.key?'<button data-copy="'+s.key+'" aria-haspopup="dialog">'+content+'</button>':external(owner+s.id,content);
 for(const key of ['deskCards','mobCards'])get(key).insertAdjacentHTML('beforeend',tile);
 get('downloads').insertAdjacentHTML('beforeend','<a href="images/'+s.pic+'.png" download>'+img+s.label+' ↓</a>');
}
const notes={
 home:'PC 개편 예시 · 첫 두 기사는 수정 원고로, 나머지는 기존 글로 연결됩니다. 실제 블로그에는 반영하지 않았습니다.',
 mobile:'모바일 개편 예시 · 커버 잘림과 대표글 배열은 네이버 앱에서 달라질 수 있습니다.',
 old:'기존 PC 배치 재구성 · 400px 타이틀과 공지 3개를 반영했습니다. 프로필 사진과 연락처는 생략했습니다.',
 research:'2026년 12월 19일 확인 · 공개 화면의 관찰 결과이며 체류시간 개선 효과는 아직 측정하지 않았습니다.',
 setup:'이미지 6종과 스킬 4개 · 실제 계정 설정과 게시물은 변경하지 않았습니다.'
};
const nav=[...document.querySelectorAll('[data-page]')];
function activate(){
 const key=nav.some(b=>b.dataset.page===location.hash.slice(1))?location.hash.slice(1):'home';
 for(const b of nav){const on=b.dataset.page===key; b.setAttribute('aria-pressed',String(on));get(b.dataset.page).hidden=!on;}
 get('foot').textContent=notes[key];
 window.scrollTo(0,0);
}
nav.forEach(b=>b.addEventListener('click',()=>{const h='#'+b.dataset.page;if(location.hash===h)activate();else location.hash=h;}));
window.addEventListener('hashchange',activate);activate();
const copy={
 coach:`<p class="kicker">기존 글 수정안　/　2026.10.31 게시</p>
 <h1 id="postTitle">${stories[0].title}</h1>
 <p>토트넘에서 손흥민에게 ${external('https://www.tottenhamhotspur.com/news/1040851/sonny-thrilled-with-spurs-bow','프리미어리그 데뷔 기회')}를 준 마우리시오 포체티노가 맨유 지휘봉을 잡았습니다.</p>
 <p class="update"><b>후속 소식</b>　맨체스터 유나이티드는 이후 ${external('https://www.manutd.com/en/news/club-statement-on-michael-carrick-departure','마이클 캐릭 감독의 퇴임')}을 알렸습니다. 구단은 ${external('https://www.manutd.com/en/news/mauricio-pochettino-agrees-to-become-united-head-coach','마우리시오 포체티노가 11월 18일부터 감독을 맡는다고 발표')}했습니다. 아래는 10월 당시 에메리의 이름이 거론된 배경입니다.</p>
 <p>맨유가 우나이 에메리를 데려오려면 최대 2,400만 유로가 필요할 수 있다는 보도가 나왔습니다. 에메리가 받는 연봉과 별개로, 애스턴 빌라와 남은 계약을 조기에 끝내려면 구단에 지급할 수 있는 보상금이었습니다.</p>
 <h2>왜 에메리와 나겔스만이 함께 거론됐나</h2>
 <figure><img src="images/Coach.png" alt="감독석을 표현한 AI 삽화"></figure>
 <p>10월 23일 스페인 매체 문도 데포르티보는 영국 가디언을 인용해 캐릭이 물러날 경우 맨유가 고려할 감독으로 에메리와 율리안 나겔스만을 꼽았습니다. 당시 맨유는 코모전에서 1대4로 패하며 공식전 7경기 연속 승리를 거두지 못했습니다.</p>
 <h2>두 후보를 가른 계약 조건</h2>
 <p>에메리는 빌라와 2029년까지 계약이 남아 있었습니다. 반면 나겔스만은 독일 대표팀을 떠난 뒤 소속팀이 없어 같은 조건의 구단 간 보상금이 걸려 있지 않았습니다.</p>
 <p>원문의 ‘podría llegar a’는 그 액수에 이를 수도 있다는 뜻입니다. 2,400만 유로는 당시 매체가 제시한 상한 추정치입니다. 양 구단이 이 금액에 합의했다는 내용은 원문에 없습니다.</p>
 <p>${external(owner+'224454682982','함께 읽기 · 본머스전 뒤 캐릭 경질 논의가 나온 배경')}</p>
 <p class="note">${external('https://www.mundodeportivo.com/futbol/premier-league/20261023/1004242238/posibles-candidatos-united-despide-carrick-suena-unai-emery.html','원본 기사 · 문도 데포르티보, 2026.10.23 ↗')}</p>`,
 deal:`<p class="kicker">기존 글 수정안　/　2026.10.31 게시 · 10월 30일 보도 기준</p>
 <h1 id="postTitle">${stories[1].title}</h1>
 <p>리버풀이 임대로 데려온 로날드 아라우호를 완전히 영입할 때 적용할 수 있는 금액은 5,500만 유로입니다. 10월 30일 스페인 매체 문도 데포르티보에 따르면 아라우호의 에이전트는 당시 거취를 얘기하기에는 아직 이르다고 밝혔습니다.</p>
 <h2>브라이턴전에서 주목받은 한 장면</h2>
 <figure><img src="images/Transfer.png" alt="계약서와 유니폼을 표현한 AI 삽화"></figure>
 <p>브라이턴의 말리크 얄쿠예가 리버풀 오른쪽 뒷공간을 파고들 때였습니다. 아라우호가 빠르게 따라붙어 진로를 막았습니다. 이 경기에서 아라우호는 최고 속도 시속 36.3km를 기록했고 일대일 경합 다섯 번을 모두 이겼습니다.</p>
 <p class="update">${external('https://www.youtube.com/watch?v=oQ801H0LOT8','경기 하이라이트 · 리버풀 2–0 브라이턴 ↗')}<br><small>영상 출처 · Liverpool FC 공식 유튜브</small></p>
 <h2>선수가 만족해도 이적이 정해지지 않은 이유</h2>
 <p>원문에서 사용한 표현은 ‘opción de compra’입니다. 임대 계약에 포함된 완전 영입 선택권을 가리킵니다. 리버풀이 이 권리를 행사하는 단계가 남아 있었습니다.</p>
 <p>에이전트는 아라우호가 리버풀 생활에 만족하고 있다고 전했습니다. 당시 발언으로 알 수 있는 건 선수의 적응 상태까지입니다. 구단의 영입 결정은 따로 확인해야 합니다.</p>
 <p class="note">${external('https://www.mundodeportivo.com/futbol/fc-barcelona/20261030/1004244924/agente-araujo-habla-futuro.html','원본 기사 · 문도 데포르티보, 2026.10.30 ↗')}</p>`
};
const reader=get('reader');
document.querySelectorAll('[data-copy]').forEach(b=>b.addEventListener('click',()=>{
 const s=stories.find(s=>s.key===b.dataset.copy);
 get('story').innerHTML='<div class="actions"><a href="기사작성기.html">기사 작성기 ↗</a>'+external(owner+s.id,'기존 게시글 ↗')+'<a download href="images/'+s.pic+'.png">대표 이미지 저장 ↓</a></div>'+copy[s.key];
 reader.showModal();reader.scrollTop=0;
}));
reader.querySelector('.close').onclick=()=>reader.close();
reader.addEventListener('click',e=>{if(e.target===reader)reader.close()});
document.querySelectorAll('a[href^="https:"]').forEach(a=>{a.target='_blank';a.rel='noopener'});
