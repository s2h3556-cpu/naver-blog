'use strict';
const $=id=>document.getElementById(id);
const limits={image_chars:450,first_image:250,image_gap:550,min_images:1,max_tags:30,images:'',...globalThis.blogRules};
$('imageRules').textContent='본문 '+limits.image_chars+'자당 1장, 글마다 최소 '+limits.min_images+'장입니다. 첫 사진은 '+limits.first_image+'자 안, 연속 본문은 '+limits.image_gap+'자 이하로 나눕니다. '+limits.images;
const list=selector=>Array.from(document.querySelectorAll(selector));
const button=(label,action,cl='')=>{
  const b=document.createElement('button');
  b.textContent=label;b.onclick=action;b.className=cl;return b;
};
const str=x=>typeof x==='string'?x.trim():'';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function linkValue(v) {
  if(!/^https?:\/\/[^\s<>"]+$/i.test(str(v)))return '';
  try {const u=new URL(str(v));return u.username||u.password?'':u.href;} catch{return '';}
}
const validImage=v=>typeof v==='string'&&/^data:image\/(jpeg|png|gif|webp|bmp);base64,[a-z0-9+/=]+$/i.test(v);
const anchor=(url,t)=>linkValue(url)?'<a href="'+esc(linkValue(url))+'" target="_blank" rel="noopener noreferrer" style="color:#24559b;text-decoration:underline;text-underline-offset:3px">'+esc(t)+'</a>':esc(t);
const localImages=new Map();
function pictureSrc(p){
  if(localImages.has(p))return localImages.get(p);
  if(validImage(p.src)){
    const [prefix,encoded]=p.src.split(',');
    const bytes=Uint8Array.from(atob(encoded),c=>c.charCodeAt(0));
    localImages.set(p,URL.createObjectURL(new Blob([bytes],{type:prefix.slice(5,-7)})));
    return localImages.get(p);
  }
  return linkValue(p.src);
}
function release(p){if(localImages.has(p)){URL.revokeObjectURL(localImages.get(p));localImages.delete(p);}}
const fonts={'나눔고딕':"NanumGothic, 'Nanum Gothic', 나눔고딕, 'Malgun Gothic', sans-serif",'마루부리':"MaruBuri, 'Maru Buri', 'Noto Serif KR', serif",'시스템 글꼴':"system-ui, 'Malgun Gothic', sans-serif"};
const presets={
  main:{font:'나눔고딕',size:'19',leading:'1.8',align:'left',sub:'24',ink:'#222222',accent:'#17519a'},
  news:{font:'나눔고딕',size:'15',leading:'1.8',align:'left',sub:'19',ink:'#333333',accent:'#387cbb'},
  review:{font:'시스템 글꼴',size:'16',leading:'1.8',align:'left',sub:'24',ink:'#222222',accent:'#086453'}
};
const fields=['title','tags','body','media','url','date','hook','event','twist','fixture','channel','videoUrl','origin','series','query','question'];
function tagList(value){
  const seen=new Set(), tags=[];
  const raw=Array.isArray(value)?value.map(str).join(','):str(value);
  for(const part of raw.normalize('NFC').split(/[,，#＃\r\n]+/)){
    const tag=part.replace(/\s+/g,''), key=tag.toLowerCase();
    if(tag&&!seen.has(key)){seen.add(key);tags.push(tag);}
  }
  return tags;
}
const videoActive=()=>['embed','link'].includes(draft.videoMode);
function watchURL(value){
  if(!linkValue(value))return '';
  const u=new URL(str(value));
  if(u.port)return '';
  let id='';
  if(u.hostname==='youtu.be')id=u.pathname.slice(1);
  else if(['youtube.com','www.youtube.com','m.youtube.com','www.youtube-nocookie.com'].includes(u.hostname)){
    id=u.pathname==='/watch'?u.searchParams.get('v'):u.pathname.match(/^\/(?:embed|shorts|live)\/([^/]+)\/?$/)?.[1];
  }
  return /^[A-Za-z0-9_-]{11}$/.test(id||'')?'https://www.youtube.com/watch?v='+id:'';
}
function showVideo(){
  $('videoMode').value=draft.videoMode;$('verified').checked=draft.verified;
  $('videoFields').hidden=!videoActive();
  const url=watchURL(draft.videoUrl);
  $('videoLink').innerHTML=url?anchor(url,'유튜브에서 경기 확인 ↗'):'채널이나 검색 페이지가 아닌 개별 영상 주소를 넣으세요.';
  $('goVideo').textContent=videoActive()?'경기 영상　'+(str(draft.channel)||'구단 공식 채널')+'　→':draft.videoMode==='missing'?'경기 영상　공개 대기　→':'＋ 구단 공식 경기 영상 넣기';
}
const styleKeys=Object.keys(presets.main);
const bundled=JSON.parse($('bundled').textContent);
$('bundled').remove();
let draft,changed=false,model,db,timer,serial=0,toastTimer;
const dbKey=location.pathname;
function toast(message) {
  const el=$('toast');
  ($('transfer').open?$('transfer'):document.body).append(el);
  el.textContent=message;el.hidden=false;
  clearTimeout(toastTimer);toastTimer=setTimeout(()=>el.hidden=true,2600);
}
function normalize(raw) {
  if(!raw||typeof raw!=='object'||Array.isArray(raw))throw Error('원고 JSON 형식을 확인하세요.');
  const d={label:str(raw.label),originalTitle:str(raw.originalTitle),category:raw.category==='기타 소식'?'기타 소식':'축구 소식',choices:[],style:{...presets.main},photos:[],candidates:[]};
  for(const k of ['eventKey','angleKey','claim','topic','id','webPage','webId'])if(str(raw[k]))d[k]=str(raw[k]);
  for(const k of fields)d[k]=typeof raw[k]==='string'?raw[k]:'';
  d.origin=d.origin==='original'?'original':'report';
  if(!['match','guide','people'].includes(d.series))d.series='news';
  d.tags=tagList(raw.tags).join(', ');
  d.body=d.body.replace(/\r\n?/g,'\n');
  d.videoMode=['embed','link','missing'].includes(raw.videoMode)?raw.videoMode:'off';
  d.verified=raw.verified===true;
  for(const k of styleKeys){
    const v=String(raw.style?.[k]??'');
    if($(k).type==='color'?/^#[0-9a-f]{6}$/i.test(v):Array.from($(k).options).some(o=>o.value===v))d.style[k]=v;
  }
  if(Array.isArray(raw.choices))d.choices=raw.choices.map(str).filter(Boolean).slice(0,8);
  if(Array.isArray(raw.candidates))d.candidates=raw.candidates.filter(c=>c&&linkValue(c.src)).map(c=>({src:linkValue(c.src),credit:str(c.credit),page:linkValue(c.page),context:str(c.context)}));
  if(Array.isArray(raw.photos))for(const p of raw.photos){
    const id=Number(p.id);
    if(!Number.isSafeInteger(id)||id<1||d.photos.some(x=>x.id===id))throw Error('사진 번호가 중복되거나 올바르지 않습니다.');
    d.photos.push({id,src:validImage(p.src)?p.src:linkValue(p.src),credit:str(p.credit),desc:str(p.desc),page:linkValue(p.page),via:str(p.via),license:str(p.license),originalUrl:linkValue(p.originalUrl),kind:['ai','own','graphic','source'].includes(p.kind)?p.kind:'source'});
  }
  return d;
}
function autosave(){
  clearTimeout(timer);const ver=++serial;
  $('saveState').textContent='편집 중';
  timer=setTimeout(()=>{
    if(!db){$('saveState').textContent='파일 저장 권장';return;}
    try{
      const t=db.transaction('drafts','readwrite');
      t.objectStore('drafts').put(draft,dbKey);
      t.oncomplete=()=>{if(ver===serial)$('saveState').textContent='이 기기에 저장됨';};
      t.onabort=()=>{$('saveState').textContent='파일 저장 필요';};
    }catch{$('saveState').textContent='파일 저장 필요';}
  },550);
}
function boot(){
  $('samples').append(new Option('내 원고','mine'));
  bundled.forEach((d,i)=>$('samples').append(new Option(d.label||d.title||'원고 '+(i+1),i)));
  loadDraft(bundled[0]||{origin:'original'},bundled.length?'0':'mine');
  try{
    const req=indexedDB.open('huni-football-writer-v1',1);
    req.onupgradeneeded=()=>req.result.createObjectStore('drafts');
    req.onsuccess=()=>{
      db=req.result;
      const get=db.transaction('drafts').objectStore('drafts').get(dbKey);
      get.onsuccess=()=>{
        if(!serial&&get.result){loadDraft(get.result,'mine');changed=true;$('saveState').textContent='임시 원고 복원';}
      };
    };
    req.onerror=()=>$('saveState').textContent='파일로 저장';
  }catch{$('saveState').textContent='파일로 저장';}
}
function loadDraft(raw,sel){
  const d=normalize(raw);
  localImages.forEach((_,p)=>release(p));
  draft=d;changed=false;
  $('samples').value=sel;$('samples').dataset.prev=sel;
  $('saveState').textContent=sel==='mine'?'내 원고':'기본 원고';
  for(const k of fields)$(k).value=draft[k];
  $('body').setSelectionRange(draft.body.length,draft.body.length);
  $('body').scrollTop=0;$('canvas').scrollTop=0;
  $('ideas').open=false;
  showStyle();showChoices();showVideo();photoPanel();showTab(!d.body&&d.originalTitle?'sources':'edit');render();
}
function okReplace(){return !changed||confirm('작성 중인 원고가 교체됩니다. 계속할까요? 보관하려면 취소 후 원고 저장을 누르세요.');}
function switchDraft(raw,sel='mine'){
  if(!okReplace()){$('samples').value=$('samples').dataset.prev;return false;}
  loadDraft(raw,sel);autosave();return true;
}
function update(){
  changed=true;$('samples').value='mine';$('samples').dataset.prev='mine';render();autosave();
}
function showTab(tab){
  list('[data-tab]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.tab===tab)));
  list('.panel').forEach(p=>p.hidden=p.id!==tab);
  document.querySelector('.panels').scrollTop=0;
}
function showStyle(){
  for(const k of styleKeys)$(k).value=draft.style[k];
  list('[data-preset]').forEach(b=>b.setAttribute('aria-pressed',String(styleKeys.every(k=>presets[b.dataset.preset][k]===draft.style[k]))));
}
function showChoices(){
  $('nideas').textContent=draft.choices.length||'조합';
  $('choices').replaceChildren(...draft.choices.map(t=>button(t,()=>{
    draft.title=$('title').value=t;update();$('ideas').open=false;$('canvas').scrollTop=0;
  })));
}
function caption(p){
  if(p.kind==='ai')return '';
  if(p.kind==='graphic')return '자료 출처 · '+(str(p.credit)||'자료 출처 확인 필요');
  if(p.kind==='own')return '사진 출처 · '+(str(p.credit)||'직접 촬영');
  return '사진 출처 · '+(str(p.credit)||str(p.via)||'출처 확인 필요')+
    (str(p.credit)&&str(p.via)&&str(p.via)!==str(p.credit)?' / '+str(p.via):'');
}
function photoPanel(){
  $('original').innerHTML=draft.origin==='original'?'확인한 공식 자료는 글 끝에 연결합니다. 별도 자료가 없는 자체 의견은 링크와 기관명을 모두 비우세요.':draft.originalTitle?anchor(draft.url,draft.originalTitle+' ↗'):'기사 원문은 글 끝에 연결합니다.';
  $('photos').replaceChildren();$('candidates').replaceChildren();
  for(const p of draft.photos){
    const card=document.createElement('section');
    card.className='photo';card.id='photo'+p.id;
    card.innerHTML='<div class="row"><b>사진 '+p.id+'</b></div>'+
      '<label>사진 파일<input type="file" accept="image/png,image/jpeg,image/gif,image/webp,image/bmp"></label>'+
      '<label>또는 이미지 주소<input data-p="src" type="url" placeholder="https://…"></label>'+
      '<label>이미지 종류<select data-p="kind"><option value="source">기사·외부 사진</option><option value="own">직접 촬영</option><option value="graphic">직접 제작한 도표</option><option value="ai">AI 설명용 삽화</option></select></label>'+
      '<label>대체 텍스트 · 캡션에 표시 안 함<input data-p="desc" placeholder="선택 사항"></label>'+
      '<label>촬영자·제공처 또는 도표 제작자·자료 출처<input data-p="credit" placeholder="출처 표기를 확인해 입력"></label>'+
      '<div class="extra"><label>게재 매체<input data-p="via" placeholder="사진을 실은 매체"></label>'+
      '<label>사진이 실린 페이지<input type="url" data-p="page" placeholder="https://…"></label>'+
      '<label>이용 조건 또는 라이선스 링크<input data-p="license" placeholder="허용 근거 확인 후 입력"></label></div>'+
      '<div class="caption"></div><div class="actions"></div>';
    const q=s=>card.querySelector(s);
    q('.row').append(button('삭제',()=>{
      if(!confirm('사진 '+p.id+'과 본문의 해당 위치를 삭제할까요?'))return;
      release(p);draft.photos=draft.photos.filter(x=>x!==p);
      draft.body=$('body').value=draft.body.replaceAll('[사진'+p.id+']','');photoPanel();update();
    }));
    const refresh=()=>{
      q('.extra').hidden=p.kind!=='source';
      q('[data-p=credit]').parentElement.hidden=p.kind==='ai';
      q('.caption').hidden=p.kind==='ai';
      q('.actions button').hidden=p.kind==='ai';
      q('.caption').textContent=caption(p);
      q('.row img')?.remove();
      if(pictureSrc(p)){const img=new Image();img.src=pictureSrc(p);img.className='thumb';img.alt='사진 '+p.id;q('.row').prepend(img);}
    };
    const resetCredit=()=>{
      p.kind='source';p.credit='';p.desc='';p.via='';p.page='';p.license='';p.originalUrl='';
      for(const k of ['kind','credit','desc','page','via','license'])q('[data-p="'+k+'"]').value=p[k];
    };
    card.querySelectorAll('[data-p]').forEach(input=>{
      const k=input.dataset.p;
      input.value=k==='src'&&!linkValue(p.src)?'':p[k];
      input.oninput=()=>{
        if(k==='src'){release(p);resetCredit();q('input[type=file]').value='';}
        if(k==='kind'){p.credit=q('[data-p=credit]').value='';}
        p[k]=input.value;
        if(k==='kind'||k==='src')refresh();else q('.caption').textContent=caption(p);
        update();
      };
    });
    q('input[type=file]').onchange=async e=>{
      const file=e.target.files[0];if(!file)return;
      if(file.size>20*1024*1024||!/^image\/(jpeg|png|webp|gif|bmp)$/.test(file.type)){
        e.target.value='';return toast('20MB 이하의 JPG·PNG·WEBP·GIF·BMP 파일을 선택하세요.');
      }
      const reader=new FileReader();
      reader.onerror=()=>toast('사진 파일을 읽지 못했습니다.');
      reader.onload=()=>{
        if(!draft.photos.includes(p))return;
        release(p);resetCredit();p.src=reader.result;q('[data-p=src]').value='';refresh();update();
      };
      reader.readAsDataURL(file);
    };
    q('.actions').append(button('설명 복사',()=>copy(caption(p))),button('본문 위치로',()=>{
      showTab('edit');const t=$('body'),token='[사진'+p.id+']',i=t.value.indexOf(token);
      if(i<0)insertBlock(token);else {t.focus();t.setSelectionRange(i,i+token.length);}
    }));
    refresh();$('photos').append(card);
  }
  if(!draft.photos.length)$('photos').innerHTML='<p>사진을 추가하면 본문 커서 위치에 사진 번호가 들어갑니다.</p>';
  if(draft.candidates.length){
    $('candidates').innerHTML='<h2 class="block">원문에서 찾은 사진</h2><p>사진별 표기와 사용 가능 여부를 원문에서 확인한 뒤 선택하세요. 외부 주소는 사진을 선택할 때 열립니다.</p>';
    for(const c of draft.candidates){
      const el=document.createElement('div');el.className='candidate';
      el.innerHTML='<b>'+esc(c.credit||'출처 확인 필요')+'</b><p>'+esc(c.context)+'</p><div class="actions">'+anchor(c.page||draft.url,'원문 확인 ↗')+'</div>';
      el.lastElementChild.append(button('이 사진 선택',()=>addPhoto(c)));$('candidates').append(el);
    }
  }
}
function addPhoto(c={}){
  const id=1+Math.max(0,...draft.photos.map(p=>p.id),...Array.from(draft.body.matchAll(/\[사진(\d{1,7})\]/g),m=>Number(m[1])));
  const p={id,kind:'source',src:c.src||'',desc:'',credit:c.credit||'',page:c.page||'',via:c.src?draft.media:'',license:''};
  const t=$('body'),token='[사진'+id+']';
  t.setSelectionRange(t.selectionEnd,t.selectionEnd);
  draft.photos.push(p);insertBlock(token,token.length,token.length);photoPanel();showTab('sources');
  $('photo'+id).scrollIntoView({block:'nearest'});
}
function insertBlock(text,selectStart=0,selectEnd=text.length,inline=false){
  const t=$('body'),a=t.selectionStart,b=t.selectionEnd;
  const before=!inline&&a&&t.value[a-1]!=='\n'?'\n':'';
  const after=!inline&&t.value[b]!=='\n'?'\n':'';
  t.setRangeText(before+text+after,a,b,'end');draft.body=t.value;
  t.focus();t.setSelectionRange(a+before.length+selectStart,a+before.length+selectEnd);update();
}

function imageLayout(body, errors){
  const gaps=[0];
  for(const raw of body.split('\n')){
    const line=raw.trim();
    if(!line||line==='---'||line==='[경기영상]')continue;
    if(/^\[사진[1-9]\d*\]$/.test(line)){gaps.push(0);continue;}
    if(/\[사진\d+\]/.test(line))errors.push('사진 번호를 [사진1] 형식으로 별도 줄에 놓으세요.');
    const visible=line.replace(/^(?:##|>|!|※)\s+/,'').replace(/\[([^\]]+)\]\([^)]*\)/g,'$1').replace(/https?:\/\/\S+/g,'').replaceAll('**','').trim();
    gaps[gaps.length-1]+=Array.from(visible).length;
  }
  const chars=gaps.reduce((a,b)=>a+b,0),minimum=Math.max(limits.min_images,Math.ceil(chars/limits.image_chars));
  if(!chars)errors.push('본문을 입력하세요.');
  if(gaps.length-1<minimum)errors.push('본문 '+chars+'자에 이미지가 최소 '+minimum+'장 필요합니다.');
  if(gaps[0]>limits.first_image)errors.push('첫 사진은 도입 '+limits.first_image+'자 안에 배치하세요.');
  if(gaps.slice(1,-1).includes(0)||gaps.some(n=>n>limits.image_gap))errors.push('이미지를 몰아넣지 말고 연속 본문 '+limits.image_gap+'자 안에 분산하세요.');
  return {chars,minimum};
}
function compile(){
  const s=draft.style,parts=[],errors=[],photos=new Map(draft.photos.map(p=>[p.id,p])),used=new Set();
  const notes=[],source=linkValue(draft.url),title=str(draft.title);
  const font='font-family:'+fonts[s.font]+';font-size:'+s.size+'px;line-height:'+s.leading+';color:'+s.ink+';text-align:'+s.align+';';
  const text=(html,plain)=>parts.push({html,plain});
  // 빈 줄을 실제 문단으로 넣어 서식 복사 시에도 간격을 유지한다.
  const paragraph=(html,plain)=>{
    const gap=parts.at(-1)?.paragraph?'<p style="'+font+'margin:0"><br></p>':'';
    parts.push({html:gap+html,plain,paragraph:true});
  };
  let videoPlaced=false;
  function videoBlock(){
    if(!videoActive())return;
    if(videoPlaced){errors.push('경기 영상은 한 곳에만 넣으세요.');return;}
    videoPlaced=true;
    const url=watchURL(draft.videoUrl),game=str(draft.fixture),club=str(draft.channel);
    if(!url)errors.push('구단의 개별 유튜브 동영상 주소를 입력하세요.');
    if(!game||!club)errors.push('경기 정보와 구단 채널명을 입력하세요.');
    if(!draft.verified)errors.push('경기 영상 탭에서 공식 채널과 해당 경기를 확인하세요.');
    const label='영상 출처 · '+(club||'구단명 확인 필요')+' 공식 유튜브';
    const embed=draft.videoMode==='embed';
    const html='<section class="videoBlock"><div class="videoBox"><i>▶</i><div><small>'+
      (embed?'네이버 동영상 첨부 위치':'공식 영상 링크')+'</small><b>'+esc(game||'경기 정보 입력')+'</b>'+
      (url?anchor(url,'유튜브에서 하이라이트 보기 ↗'):'영상 주소 입력')+'</div></div><p>'+esc(label)+'</p></section>';
    parts.push({video:{url,embed,game,label},plain:game+'\n'+url+'\n'+label,html});
  }
  const tags=tagList(draft.tags);
  if(!title)errors.push('제목을 입력하세요.');
  if(!tags.length)errors.push('기사와 관련된 해시태그를 입력하세요.');
  if(tags.length>limits.max_tags)errors.push('해시태그를 '+limits.max_tags+'개 이하로 줄여 주세요.');
  const original=draft.origin==='original',hasSource=!original||str(draft.media)||str(draft.url);
  if(hasSource&&!source)errors.push('원문 또는 참고 자료 링크를 확인하세요.');
  if(hasSource&&!str(draft.media))errors.push('매체명 또는 자료 제공 기관을 입력하세요.');
  const layout=imageLayout(draft.body,errors),seenImages=new Set();
  if(!draft.body.split('\n').some(x=>x.trim()&&!/^(?:## |> |! |※ |---$|\[사진\d+\]$)/.test(x.trim())))errors.push('본문을 입력하세요.');
  function inline(raw){
    const tokens=/\*\*([^*]+)\*\*|\[([^\]]+)\]\(([^)]*)\)/g;
    let h='',t='',start=0;
    for(const m of raw.matchAll(tokens)){
      const prefix=raw.slice(start,m.index);h+=esc(prefix);t+=prefix;
      if(m[1]){
        h+='<strong style="font-weight:700;color:'+s.accent+'">'+esc(m[1])+'</strong>';t+=m[1];
      }else{
        if(!linkValue(m[3]))errors.push('본문 링크 확인 필요 · '+m[2]);
        h+=anchor(m[3],m[2]);t+=m[2]+' ('+m[3]+')';
      }
      start=m.index+m[0].length;
    }
    return [h+esc(raw.slice(start)),t+raw.slice(start)];
  }
  for(const original of draft.body.split('\n')){
    const line=original.trim();if(!line)continue;
    if(line==='[경기영상]'){videoBlock();continue;}
    if(line.includes('[경기영상]'))errors.push('경기 영상 기호는 별도 줄에 놓으세요.');
    const photo=line.match(/^\[사진(\d+)\]$/);
    if(photo){
      const id=Number(photo[1]),p=photos.get(id);
      if(!p){errors.push('사진 '+id+'의 파일과 출처를 등록하세요.');text('<p class="warn">'+esc(line)+' 사진 없음</p>',line);continue;}
      if(used.has(id))errors.push('사진 '+id+'의 본문 위치가 중복됐습니다.');
      used.add(id);
      if((p.kind==='ai'&&limits.images==='AI 삽화 제외')||
         (['ai','source'].includes(p.kind)&&limits.images==='직접 촬영·제작한 도표만'))errors.push('이미지 설정 확인 · '+limits.images);
      if(!pictureSrc(p))errors.push('사진 '+id+'에 파일 또는 이미지 주소가 필요합니다.');
      if(p.src&&seenImages.has(p.src))errors.push('같은 이미지 파일을 반복하지 마세요.');
      seenImages.add(p.src);
      const missing=v=>!str(v)||/^(?:미확인|없음|출처 확인 필요|확인 필요|unknown|n\/a|-)$/i.test(str(v));
      if(['graphic','source'].includes(p.kind)&&missing(p.credit))errors.push('이미지 '+id+'의 제작자·제공처를 확인하세요.');
      if(p.kind==='source'&&!linkValue(p.page))errors.push('사진 '+id+'의 원출처 페이지 주소를 확인하세요.');
      if(p.kind==='source'&&missing(p.license))errors.push('사진 '+id+'의 이용 조건을 확인하세요.');
      const src=pictureSrc(p);
      parts.push({photo:p,plain:line+'\n'+caption(p),html:'<figure data-id="'+id+'">'+
        (src?'<img src="'+esc(src)+'" alt="'+esc(p.desc||'사진 '+id)+'">':'<div class="placeholder">사진 '+id+' 추가</div>')+
        (caption(p)?'<figcaption>'+esc(caption(p))+'</figcaption>':'')+'</figure>'});
      continue;
    }
    if(/\[사진\d+\]/.test(line))errors.push('사진 번호를 별도 줄에 놓으세요.');
    if(line==='---'){text('<hr style="border:0;border-top:1px solid #d3dcdc;margin:30px 0">','─');continue;}
    const mark=line.match(/^(##|>|!|※)\s+(.+)$/);
    const [html,plain]=inline(mark?mark[2]:line);
    switch(mark?.[1]){
      case '##':
        paragraph('<h2 style="'+font+'font-size:'+s.sub+'px;font-weight:700;line-height:1.6;color:#08243a;margin:0">'+html+'</h2>',plain);break;
      case '>':
        text('<div class="bubble" style="font:700 19px/1.8 NanumMyeongjo,나눔명조,serif;max-width:94%;width:fit-content;text-align:center;color:#444;border:1px solid #bbcacc;border-radius:14px;padding:10px 22px;margin:28px auto">'+html+'</div>',plain);break;
      case '!':
        text('<div style="'+font+'background:#f4f7fa;border-left:4px solid '+s.accent+';padding:12px 17px;margin:24px 0;font-weight:700;text-align:left">'+html+'</div>',plain);break;
      case '※':{
        const last=parts.at(-1);
        if(!last||last.photo||!last.html.endsWith('</p>'))errors.push('각주는 설명할 본문 문단 바로 다음 줄에 두세요.');
        const num=notes.push([html,plain]);
        if(last&&!last.photo&&last.html.endsWith('</p>')){
          last.html=last.html.slice(0,-4)+'<sup style="font-size:12px;color:'+s.accent+'">['+num+']</sup></p>';
          last.plain+='['+num+']';
        }
        break;
      }
      default:paragraph('<p style="'+font+'margin:0">'+html+'</p>',plain);
    }
  }
  for(const p of draft.photos)if(!used.has(p.id))errors.push('사진 '+p.id+'의 본문 위치를 지정하거나 삭제하세요.');
  if(!videoPlaced)videoBlock();
  if(notes.length){
    text('<div style="margin-top:28px;border-top:1px solid #dde3e6;padding-top:12px">'+notes.map(([h],i)=>
      '<p style="'+font+'margin:5px 0;color:#555;font-size:13px;line-height:1.7;text-align:left">['+(i+1)+'] '+h+'</p>').join('')+'</div>',
      notes.map(([,t],i)=>'['+(i+1)+'] '+t).join('\n'));
  }
  const sourceLabel=[original?'참고 자료':'원본 기사',str(draft.media),str(draft.date).replaceAll('-','.')].filter(Boolean).join(' · ');
  if(hasSource){
    const style=font+'font-size:16px;text-align:left;margin:0;';
    paragraph('<p style="'+style+'border-top:1px solid #dde3e6"><strong>'+esc(sourceLabel)+'</strong></p>',sourceLabel);
    const link=source?anchor(source,source):'<span class="warn">원문 링크를 입력하세요.</span>';
    paragraph('<p style="'+style+'">'+link+'</p>',source);
  }
  return {parts,errors:[...new Set(errors)],title,source,font,tags,layout};
}
function render(){
  model=compile();
  const s=draft.style;
  $('paper').style.fontFamily=fonts[s.font];
  $('paper').innerHTML='<div class="section">'+(draft.origin==='original'?'직접 작성':'외신 기사')+'　/　'+esc(draft.category)+'</div><h1>'+esc(model.title||'기사 제목을 입력하세요')+'</h1>'+
    '<div class="byline"><i>H</i><b>Huni</b><span>승훈&#39;s 놀이터</span><button class="jump" id="titleCopy">제목 복사</button></div>'+
    model.parts.map(p=>p.html).join('');
  $('titleCopy').onclick=()=>copy(model.title);
  list('#paper figure img').forEach(img=>{
    img.onerror=()=>{
      if(!img.isConnected)return;
      const msg=document.createElement('div');msg.className='placeholder';
      msg.textContent='사진을 표시할 수 없습니다. 파일을 직접 넣어 주세요.';img.replaceWith(msg);
      model.errors.push('사진 '+msg.closest('figure').dataset.id+'을 불러오지 못했습니다.');showChecks();
    };
  });
  $('titleCount').textContent=draft.title.trim().length+'자';
  $('tagCount').textContent=model.tags.length+' / '+limits.max_tags+'개 · 중복 제외';
  $('bodyCount').textContent=model.layout.chars.toLocaleString('ko-KR')+'자 · 이미지 '+draft.photos.length+'장 (최소 '+model.layout.minimum+'장)';
  $('nphotos').textContent=draft.photos.length;
  $('goSource').textContent=(draft.origin==='original'?'참고 자료':'원본 기사')+'　'+(str(draft.media)||'사진·출처 설정')+'　→';
  showChecks();
}
function showChecks(){
  $('check').textContent=model.errors.length?'확인할 항목 '+model.errors.length+'개 ›':'✓  출처·태그 입력 완료';
  $('check').className=model.errors.length?'warn':'';
}
function download(blob,name){
  const a=document.createElement('a');a.download=name;a.href=URL.createObjectURL(blob);document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(a.href),15000);
}
function fileName(){return (str(draft.title).replace(/[\\/:*?"<>|]/g,'').slice(0,46)||'새 기사')+'_'+new Date().toISOString().slice(0,10);}
async function copy(plain,html){
  if(!plain)return toast('복사할 내용이 없습니다.');
  try{
    if(html&&window.ClipboardItem){
      await navigator.clipboard.write([new ClipboardItem({'text/plain':new Blob([plain],{type:'text/plain'}),'text/html':new Blob([html],{type:'text/html'})})]);
    }else await navigator.clipboard.writeText(plain);
    toast('복사했습니다.');return;
  }catch{}
  const area=document.createElement('textarea');
  area.value=plain;area.setAttribute('aria-label','복사할 글');area.rows=4;
  ($('transfer').open?$('steps'):document.body).append(area);area.focus();area.select();
  if(document.execCommand('copy')){area.remove();toast('일반 텍스트로 복사했습니다.');}
  else toast('선택된 내용을 직접 복사하세요.');
}
function copyParts(parts){
  return copy(parts.map(p=>p.plain).join('\n\n'),parts.map(p=>p.html).join(''));
}
function openTransfer(){
  const steps=$('steps');steps.replaceChildren();
  if(model.errors.length){
    steps.innerHTML='<p>옮기기 전에 다음 항목을 확인하세요. 편집 중인 JSON 원고는 언제든 저장할 수 있습니다.</p><ul>'+model.errors.map(e=>'<li>'+esc(e)+'</li>').join('')+'</ul>';
    const fixes=document.createElement('div');fixes.className='actions';steps.append(fixes);
    for(const [label,tab] of [['원고 수정','edit'],['사진·출처 확인','sources'],['경기 영상','video']])fixes.append(button(label,()=>{$('transfer').close();showTab(tab);},tab==='sources'?'primary':''));
    $('transfer').showModal();return;
  }
  const s=draft.style;
  steps.innerHTML='<p>첫 이미지와 네이버 대표 사진은 가능하면 주인공이나 현장을 실제 촬영한 사진으로 지정하세요. 분석 도표는 본문에 배치하세요. 각 사진 설명란에는 출처만 붙여 넣습니다. AI 이미지는 AI 활용 설정을 켜고 설명란은 비웁니다. 편집기에서 문단 사이와 소제목 앞뒤가 한 줄씩 비었는지 확인하세요. 사진과 설명은 붙여 두세요.</p>'+
    '<p><b>'+esc(s.font)+' '+s.size+'px · '+Math.round(Number(s.leading)*100)+'% · '+$('align').selectedOptions[0].text+' · 소제목 '+s.sub+'px</b><br>본문 '+s.ink+'　강조 '+s.accent+'　사진 설명·각주 13px</p>';
  let seq=0;
  function step(label,hint){
    const el=document.createElement('section');el.innerHTML='<b>'+(++seq)+'. '+esc(label)+'</b><small>'+esc(hint)+'</small><div class="actions"></div>';
    steps.append(el);return el.lastElementChild;
  }
  step('제목',model.title).append(button('제목 복사',()=>copy(model.title)));
  let group=[];
  function flush(){
    const batch=group;group=[];
    if(!batch.length)return;
    const plain=batch.map(p=>p.plain).join('\n\n');
    const el=step(batch.at(-1)===model.parts.at(-1)&&model.source?'본문 끝 · 출처 링크 포함':'본문',plain.slice(0,68)+(plain.length>68?'…':''));
    el.append(button('서식 포함 복사',()=>copyParts(batch),'primary'),button('텍스트 복사',()=>copy(plain)));
  }
  for(const part of model.parts){
    if(part.video){
      flush();
      const {url,embed,game,label}=part.video;
      const el=step(embed?'경기 영상 · 네이버 링크 도구로 첨부':'공식 영상 바로가기',game+'\n'+
        (embed?'링크 → 영상 주소 붙여넣기 → 검색 → 동영상 미리보기 → 확인. 영상 아래에 출처를 넣고 재생을 확인하세요.':'외부 재생이 제한된 경우 아래 문구에 공식 영상 링크를 연결하세요.')+'\n'+label);
      if(embed)el.append(button('영상 주소 복사',()=>copy(url),'primary'));
      el.append(button('영상 출처 복사',()=>copy(label)),button('바로가기 복사',()=>copy(game+' 하이라이트 · '+url,anchor(url,game+' 하이라이트 보기'))));
      el.insertAdjacentHTML('beforeend',anchor(url,'공식 영상 ↗'));
      continue;
    }
    if(!part.photo){group.push(part);continue;}
    flush();
    const p=part.photo;
    const el=step('사진 '+p.id+(p.kind==='ai'?' 업로드 · AI 활용 설정':' 업로드 → 사진 설명란'),caption(p)||'사진 설명란을 비우세요.');
    if(validImage(p.src)){
      const a=document.createElement('a');a.href=pictureSrc(p);a.download='photo'+p.id+'.'+p.src.slice(11,p.src.indexOf(';')).replace('jpeg','jpg');a.textContent='사진 저장 ↓';el.append(a);
    }else el.insertAdjacentHTML('beforeend',anchor(p.src,'사진 보기 ↗')+' '+anchor(p.page||model.source,'게재 원문 ↗'));
    if(caption(p))el.append(button('사진 설명 복사',()=>copy(caption(p)),'primary'));
  }
  flush();
  const tags=step('발행 설정 → 태그 편집 · '+model.tags.length+'개','아래 태그를 하나씩 눌러 복사하고 네이버 태그 입력란에 붙여 넣은 뒤 Enter를 누르세요. 검색 허용과 태그 개수를 확인하세요.');
  for(const tag of model.tags)tags.append(button('#'+tag,()=>copy(tag)));
  const last=step('최종 확인','사진마다 출처를 확인하고 AI 이미지는 설명란을 비워 둡니다.'+(model.source?' 마지막 출처 링크가 열리는지 확인하세요.':''));
  if(model.source)last.append(button('출처 주소 복사',()=>copy(model.source)));
  last.append(button('전체 TXT 저장',()=>download(new Blob(['\ufeff',model.title+'\n\n'+model.parts.map(p=>p.plain).join('\n\n')],{type:'text/plain;charset=utf-8'}),fileName()+'.txt')),button('인쇄 / PDF',()=>{$('transfer').close();window.print();}));
  last.insertAdjacentHTML('beforeend',(model.source?anchor(model.source,'출처 열기 ↗'):'')+' '+anchor('https://blog.naver.com/s2h3556','내 블로그 ↗'));
  $('transfer').showModal();$('transfer').scrollTop=0;
}

for(const k of fields)$(k).oninput=()=>{
  if(k==='url'&&draft.url!==$(k).value&&(draft.originalTitle||draft.candidates.length)){
    draft.originalTitle='';draft.candidates=[];photoPanel();
  }
  draft[k]=$(k).value;
  if(k==='origin')photoPanel();
  if(['fixture','channel','videoUrl'].includes(k)){draft.verified=false;showVideo();}
  update();
};
for(const k of styleKeys)$(k).oninput=()=>{draft.style[k]=$(k).value;showStyle();update();};
list('[data-preset]').forEach(b=>b.onclick=()=>{draft.style={...presets[b.dataset.preset]};showStyle();update();});
list('[data-tab]').forEach(b=>b.onclick=()=>showTab(b.dataset.tab));
list('[data-type]').forEach(b=>b.onclick=()=>{
  const t=$('body'),selection=t.value.slice(t.selectionStart,t.selectionEnd).trim(),type=b.dataset.type;
  if(type==='photo')return addPhoto();
  if(type==='link'){
    const url=prompt('본문 링크 주소');
    if(!url)return;
    if(!linkValue(url))return toast('http 또는 https 주소를 입력하세요.');
    const label=selection||'관련 기사';
    return insertBlock('['+label+']('+linkValue(url).replaceAll(')','%29')+')',1,1+label.length,true);
  }
  const [prefix,placeholder,suffix]={
    heading:['## ','소제목',''],bubble:['> ','독자가 궁금해할 질문',''],bold:['**','강조할 말','**'],
    line:['! ','한 줄 요약',''],note:['※ ','용어 또는 원문 설명','']
  }[type];
  const v=selection||placeholder;
  insertBlock(prefix+v+suffix,prefix.length,prefix.length+v.length,type==='bold');
});
$('combine').onclick=()=>{
  const a=str(draft.hook),b=str(draft.event),c=str(draft.twist);
  if(!a||!b||!c)return toast('첫머리와 사건, 반전·숫자를 채워 주세요.');
  const emph=v=>/[.!?…]$/.test(v)?v:v+'!';
  draft.choices=[a+' '+emph(b)+' '+c,emph(c)+' '+a+' '+b,a+' '+b+'…'+c];
  showChoices();update();$('choices').scrollIntoView({block:'nearest'});
};
$('goSource').onclick=()=>{showTab('sources');$('url').focus();};
$('goVideo').onclick=()=>{
  if(draft.videoMode==='off'){draft.videoMode='embed';showVideo();update();}
  showTab('video');$('fixture').focus();
};
$('videoMode').onchange=()=>{
  draft.videoMode=$('videoMode').value;
  if(!videoActive())draft.body=$('body').value=draft.body.replaceAll('[경기영상]','');
  showVideo();update();
};
$('verified').onchange=()=>{draft.verified=$('verified').checked;update();};
$('videoPlace').onclick=()=>{
  const t=$('body'),token='[경기영상]',pos=t.value.slice(0,t.selectionEnd).replaceAll(token,'').length;
  t.value=t.value.replaceAll(token,'');t.setSelectionRange(pos,pos);
  showTab('edit');insertBlock(token);toast('해당 위치에 영상 첨부 단계를 넣었습니다.');
};
$('videoEnd').onclick=()=>{
  draft.body=$('body').value=draft.body.replaceAll('[경기영상]','');update();toast('각주와 원문 위에 영상을 배치했습니다.');
};
$('addPhoto').onclick=()=>addPhoto();
$('samples').onchange=()=>{
  const v=$('samples').value;
  if(v==='mine'){$('samples').value=$('samples').dataset.prev;toast('새 원고는 상단의 새 글로 시작하세요.');return;}
  switchDraft(bundled[Number(v)],v);
};
$('fresh').onclick=()=>{if(switchDraft({origin:'original'}))$('title').focus();};
$('open').onclick=()=>$('file').click();
$('file').onchange=async e=>{
  const f=e.target.files[0];if(!f)return;
  e.target.value='';
  try{
    const raw=JSON.parse((await f.text()).replace(/^\ufeff/,''));
    if(!raw||(!('body' in raw)&&!Array.isArray(raw.candidates)))throw Error();
    if(switchDraft(raw)&&!raw.body&&raw.candidates)showTab('sources');
  }catch{toast('원고 JSON 파일과 사진 번호를 확인하세요.');}
};
$('save').onclick=()=>{
  download(new Blob([JSON.stringify({...draft,tags:model.tags.join(', ')},null,2)],{type:'application/json;charset=utf-8'}),fileName()+'.json');
  changed=false;toast('원고 저장을 요청했습니다. 불러오기로 이어 쓸 수 있습니다.');
};
for(const key of ['pc','mobile'])$(key).onclick=()=>{
  $('paper').classList.toggle('phone',key==='mobile');
  for(const id of ['pc','mobile'])$(id).setAttribute('aria-pressed',String(id===key));
};
$('close').onclick=()=>$('transfer').close();
$('check').onclick=$('send').onclick=openTransfer;
window.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='s'){e.preventDefault();$('save').click();}});
window.addEventListener('beforeunload',e=>{if(changed&&$('saveState').textContent!=='이 기기에 저장됨'&&$('saveState').textContent!=='임시 원고 복원'){e.preventDefault();e.returnValue='';}});
boot();
