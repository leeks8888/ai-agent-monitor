'use strict';
(()=>{
 const dlg=document.createElement('dialog')
 dlg.id='reader'
 dlg.setAttribute('aria-labelledby','chatTitle')
 dlg.innerHTML=`<div class="chatHeader"><div class="chatMain"><strong id="chatTitle">채팅 내용</strong><small id="chatSource"></small></div>
 <button id="chatSize" title="전체 화면" aria-label="전체 화면">⛶</button><button id="chatExit" aria-label="닫기" title="닫기 (Esc)">×</button></div>
 <div class="chatBar"><button id="chatUp">↑ 부모</button><select id="chatFamily" aria-label="하위 세션"></select><input id="chatFind" type="search" autocomplete="off" placeholder="메시지 검색" aria-label="메시지 검색"><button id="chatCopy">전체 복사</button></div>
 <div class="chatStatus"><span id="chatLive"></span><span id="chatCount"></span><button id="chatEnd">최신으로 ↓</button></div>
 <div id="chatBody" tabindex="0"></div>
 <div class="chatFoot"><span>로컬 전용 · 민감정보 자동 마스킹</span><span id="chatHint" role="status">복사 전 내용을 확인하세요</span></div>`
 document.body.append(dlg)
 const body=$('chatBody'),search=$('chatFind'),family=$('chatFamily')
 const md=window.markdownit({html:false,linkify:false,breaks:true,maxNesting:15})
 // No external images, links, embedded HTML or syntax services.
 md.disable(['image','link','autolink','reference'])
 let current='',rows=[],notice='',rev='',controller,timer,serial=0,relKey=''
 const status=s=>$('chatHint').textContent=s
 const button=(text,fn)=>{let b=document.createElement('button');b.textContent=text;b.onclick=fn;return b}
 const who={user:'사용자',assistant:'AI',agent:'에이전트 메시지',tool:'도구 호출'}
 const stamp=t=>t?new Date(t*1000).toLocaleString('ko-KR',{dateStyle:'short',timeStyle:'medium'}):'시각 미기록'
 async function copy(text){
  try{await navigator.clipboard.writeText(text);status('복사 완료')}catch{status('복사 권한을 확인하세요')}
 }
 function paint(reset=false){
  const near=body.scrollHeight-body.scrollTop-body.clientHeight<65
  const top=body.scrollTop
  const expanded=new Set([...body.querySelectorAll('details[open]')].map(el=>el.dataset.pos))
  const q=search.value.trim().toLowerCase()
  const frag=document.createDocumentFragment()
  let count=0,tools=null
  rows.forEach(({role,time,text},i)=>{
   if(q&&!text.toLowerCase().includes(q))return
   count++
   if(role==='tool'){
    if(!tools){
     tools=document.createElement('details')
     tools.dataset.pos=i
     tools.open=!!q||expanded.has(String(i))
     tools.append(document.createElement('summary'))
     frag.append(tools)
    }
    const item=document.createElement('div')
    item.textContent=stamp(time)+'  ·  '+text
    tools.append(item)
    tools.firstChild.textContent='도구 호출 '+(tools.children.length-1)+'건 · '+tools.children[1].textContent.split('  ·  ')[1]
    return
   }
   tools=null
   let el=document.createElement('section')
   el.className='bubble '+role
   const head=document.createElement('div')
   head.className='chatBy'
   head.textContent=who[role]+'   ·   '+stamp(time)
   head.append(button('복사',()=>copy(text)))
   let msg=document.createElement('div')
   msg.className='chatText'
   if(text.length>100000){msg.style.whiteSpace='pre-wrap';msg.textContent=text}
   else msg.innerHTML=md.render(text)
   for(const pre of msg.querySelectorAll('pre')){
    const code=pre.textContent
    pre.before(button('코드 복사',()=>copy(code)))
   }
   el.append(head,msg);frag.append(el)
  })
  if(notice||!count){
   let empty=document.createElement('p')
   empty.className='chatEmpty'
   empty.textContent=notice||(q?'검색 결과가 없습니다.':'표시할 메시지가 없습니다.')
   frag.prepend(empty)
  }
  body.replaceChildren(frag)
  $('chatCount').textContent=q?count+'건 검색됨':rows.filter(r=>r.role!=='tool').length+'개 메시지'
  $('chatCopy').disabled=!rows.length
  body.scrollTop=reset?(q?0:body.scrollHeight):(near&&!q?body.scrollHeight:top)
 }
 function links(n){
  const children=kids[current]||[]
  const key=JSON.stringify([n.parent,children.map(k=>k.id)])
  if(key===relKey)return
  relKey=key
  $('chatUp').disabled=!map[n.parent]
  family.replaceChildren(new Option('하위 세션 '+children.length,''))
  for(const child of children)family.add(new Option((child.kind==='검토'?'자동 검토':'Subagent')+' · '+short(child),child.id))
  family.disabled=!children.length
 }
 async function refresh(seq){
  if(!dlg.open||seq!==serial)return
  const n=map[current]
  if(n)links(n)
  try{
   controller=new AbortController()
   const r=await fetch('/chat',{method:'POST',headers:{'Content-Type':'application/json','X-Local-Chat':'1'},body:JSON.stringify({id:current,revision:rev}),cache:'no-store',signal:controller.signal})
   if(!r.ok)throw Error()
   const payload=r.status===204?null:await r.json()
   if(seq!==serial||!dlg.open)return
   if(payload&&(!rev||payload.revision!==rev)){
    const first=!rev
    rows=payload.rows;notice=payload.notice;rev=payload.revision||'empty'
    paint(first)
   }
   $('chatLive').textContent='● 자동 갱신 · '+(n?states[n.state][0]:'기록 없음')
  }catch{
   if(seq!==serial||!dlg.open)return
   $('chatLive').textContent='갱신 실패 · 재시도 중'
   if(!rev){notice='이 세션의 로컬 기록을 읽을 수 없습니다.';paint()}
  }
  if(seq===serial&&dlg.open)timer=setTimeout(()=>refresh(seq),1800)
 }
 function clear(){
  serial++;clearTimeout(timer);controller?.abort()
  current=rev=notice=relKey=search.value=''
  rows=[];body.replaceChildren();family.replaceChildren()
  $('chatSource').textContent=$('chatCount').textContent=''
  $('chatUp').disabled=family.disabled=$('chatCopy').disabled=true
 }
 window.openChat=id=>{
  const n=map[id]
  if(!n)return
  clear();current=id
  $('chatSource').textContent=label(n)+' · '+short(n)
  $('chatLive').textContent='로컬 기록 읽는 중…'
  status('복사 전 내용을 확인하세요')
  if(!dlg.open)dlg.showModal()
  links(n);refresh(serial)
 }
 dlg.onclose=()=>{if(!dlg.open)clear()}
 $('chatExit').onclick=()=>dlg.close()
 $('chatUp').onclick=()=>openChat(map[current]?.parent)
 family.onchange=()=>openChat(family.value)
 $('chatEnd').onclick=()=>body.scrollTop=body.scrollHeight
 $('chatSize').onclick=e=>{
  const full=dlg.classList.toggle('maximized')
  e.target.title=full?'창 크기 복원':'전체 화면'
  e.target.setAttribute('aria-label',e.target.title)
 }
 $('chatCopy').onclick=()=>copy(rows.map(r=>who[r.role]+' · '+stamp(r.time)+'\n'+r.text).join('\n\n'))
 search.oninput=()=>paint(true)
 dlg.addEventListener('keydown',e=>{if((e.metaKey||e.ctrlKey)&&e.key==='f'){e.preventDefault();search.focus()} e.stopPropagation()})
 window.addEventListener('pagehide',()=>dlg.close())
})()
