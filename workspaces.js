let wsKey='local', wsList=[], wsMode='', wsClients=0
const wsModes={dashboard:'Dashboard',collector:'Collector',both:'Dashboard + Collector'}
const wsStatus={online:'연결됨',offline:'오프라인',connecting:'연결 중'}
const wsMatch=n=>wsKey==='all'||(n.workspace||'local')===wsKey
const wsName=n=>wsList.find(w=>w.id===(n.workspace||'local'))?.name||'로컬'
function selectWorkspace(key){
 wsKey=key;wsChange({action:'select',id:key})
 filter=selected=source=environment=profile=customRole=customFile=customSource=last=chartHash=historyDay=''
 historyRows={};requestNo++;runningOnly=false;fold.clear();$('q').value=''
 if(group==='environment')group='source'
 if(wsSnapshot)applySnapshot(wsSnapshot)
 refreshChart()
}
function workspaceStats(){
 const rows=wsList.filter(w=>wsKey==='all'||w.id===wsKey).map(w=>{
  const ns=shown.filter(n=>(n.workspace||'local')===w.id)
  const values=[...['메인','작업','검토'].map(k=>ns.filter(n=>n.kind===k).length),
   ns.filter(isLive).length,ns.reduce((s,n)=>s+Object.values(n.days).reduce((a,b)=>a+b,0),0),
   ...['calls','tokens'].map(k=>ns.reduce((s,n)=>s+(n[k]||0),0))]
  return '<tr><th>'+esc(w.name)+' · '+wsStatus[w.status]+'</th>'+values.map((v,i)=>'<td>'+(w.status!=='online'&&(i===3||!w.last)?'—':num(v))+'</td>').join('')+'</tr>'
 })
 return '<div class="panel stat envTable"><h4>워크스페이스별 사용량</h4><table><thead><tr>'+['워크스페이스','메인','Subagent','검토','실행 중','활동','도구 호출','토큰'].map(k=>'<th>'+k+'</th>').join('')+'</tr></thead><tbody>'+rows.join('')+'</tbody></table></div>'
}
function wsPaint(r){
 if(!wsMode)wsKey=r.selection||'local'
 wsList=[{id:'local',name:'로컬',status:'online',last:r.at},...r.workspaces]
 if(r.mode!=='collector'&&wsKey!=='all'&&!wsList.some(w=>w.id===wsKey))wsKey='local'
 if(wsMode!==r.mode){
  wsMode=r.mode
  $('wsMode').value=wsMode
  document.body.classList.toggle('collecting',wsMode==='collector')
  $('wsModeLabel').textContent=wsModes[wsMode]
 }
 wsClients=r.clients
 $('wsWarning').textContent=r.warning
 $('wsFeed').textContent=wsMode==='dashboard'?'수집 공유 꺼짐':'수집 공유 중 · 연결 '+r.clients+'대'
 $('wsCount').textContent='연결된 대시보드 '+r.clients+'대 · '+fmt(r.at)+' 갱신'
 const html='<option value="all">전체 워크스페이스</option>'+wsList.map(w=>'<option value="'+w.id+'">'+(w.id==='local'?'로컬 워크스페이스':esc(w.name))+'</option>').join('')
 if($('wsSelect').innerHTML!==html)$('wsSelect').innerHTML=html
 $('wsSelect').value=wsKey
 const chips=wsList.map(w=>{
  const ns=r.nodes.filter(n=>(n.workspace||'local')===w.id)
  const status=w.status==='online'?'메인 '+ns.filter(n=>n.kind==='메인').length+' · Sub '+ns.filter(n=>n.kind==='작업').length+' · ▶ '+ns.filter(isLive).length:wsStatus[w.status]+(w.last?' · '+fmt(w.last):'')
  return '<button class="'+w.status+'" value="'+w.id+'" aria-pressed="'+(wsKey===w.id)+'"><i></i>'+esc(w.name)+' <small>'+status+'</small></button>'
 }).join('')
 $('wsStrip').hidden=wsList.length===1
 if($('wsStrip').innerHTML!==chips)$('wsStrip').innerHTML=chips
 const list=wsList.slice(1).map(w=>'<div class="row '+w.status+'"><div class=grow><b>'+esc(w.name)+'</b> · '+esc(w.host)+(w.port?':'+w.port:'')+'<br><small>'+wsStatus[w.status]+(w.last?' · 마지막 수신 '+new Date(w.last*1000).toLocaleString('ko-KR'):'')+(w.status==='offline'?' · SSH 인증 및 Collector 확인 · 자동 재시도 중':'')+'</small></div><button data-op="retry" value="'+w.id+'">재연결</button><button data-op="edit" value="'+w.id+'">수정</button><button data-op="delete" value="'+w.id+'">삭제</button></div>').join('')
 if($('wsList').innerHTML!==list)$('wsList').innerHTML=list
}
function resetWorkspaceForm(){
 $('wsForm').reset();$('wsForm').dataset.id='';$('wsSave').textContent='추가 및 연결'
}
async function wsChange(req){
 if(req.action!=='select')$('wsResult').textContent='적용 중…'
 try{
  const res=await fetch('/workspaces',{method:'POST',headers:{'Content-Type':'application/json','X-Local-Chat':'1'},body:JSON.stringify(req)})
  if(!res.ok)throw Error()
  if(req.action==='select')return
  if(req.action!=='retry')resetWorkspaceForm()
  $('wsResult').textContent=req.action==='save'?'저장했습니다. 아래에서 연결 상태를 확인하세요.':'적용했습니다.'
  last=''
 }catch{$('wsResult').textContent='적용 실패 · 중복 이름, SSH 대상, Collector 중복 실행을 확인하세요.'}
}
$('wsSelect').onchange=e=>selectWorkspace(e.target.value)
$('wsStrip').onclick=e=>{const b=e.target.closest('button');if(b)selectWorkspace(b.value)}
$('wsManage').onclick=()=>{$('wsMode').value=wsMode;$('wsResult').textContent='';$('wsDialog').showModal()}
$('wsApply').onclick=()=>wsChange({action:'mode',mode:$('wsMode').value})
$('wsForm').onsubmit=e=>{
 e.preventDefault()
 wsChange({action:'save',id:e.target.dataset.id,...Object.fromEntries(new FormData(e.target))})
}
$('wsList').onclick=e=>{
 const b=e.target.closest('button')
 if(!b)return
 const w=wsList.find(x=>x.id===b.value)
 if(b.dataset.op==='edit'){
  $('wsForm').dataset.id=w.id
  for(const k of ['name','host','port'])$('wsForm').elements[k].value=w[k]||''
  $('wsSave').textContent='수정 및 연결'
 }else if(b.dataset.op==='delete'){
  $('wsRemoveName').textContent=w.name+' 연결을 목록에서 삭제할까요? 원격 기록은 유지됩니다.'
  $('wsRemoveConfirm').value=w.id
  $('wsRemove').showModal()
 }else wsChange({action:b.dataset.op,id:w.id})
}
$('wsRemoveConfirm').onclick=e=>{wsChange({action:'delete',id:e.target.value});$('wsRemove').close()}
