const providers=['Codex','Claude Code','Desktop Code','Cowork'],hues=['#52acff','#ff9963','#bc91ff','#2edbb2']
let source='',group='source',period='day'
const hue=s=>hues[providers.indexOf(s)]
function switchSource(value){
 source=value;filter='';hour=-1;minute=-1;pageSize=60;fold.clear();$('board').scrollTop=0;render()
}
function drawSources(){
 $('providers').innerHTML=['',...providers].map((s,i)=>{
 let set=data.filter(n=>!s||n.source===s),run=set.filter(n=>n.state==='running').length
 return '<button class="'+(source===s?'on':'')+'" onclick="switchSource(this.value)" value="'+s+'">'+(s?'<i class=dot style="color:'+hue(s)+'"></i>':'')+(s||'전체')+' <small>'+set.length+'</small>'+(run?'<b>▶ '+run+'</b>':'')+'</button>'
 }).join('')
}
function jumpDay(d){view=4;pickDay(d);$('board').scrollTop=0}
function insight(){
 let dates=new Map(),tools=new Map(),models=new Map(),projects=new Map(),sources=new Map()
 const add=(m,k,v)=>m.set(k,(m.get(k)||0)+v)
 let cache=0,calls=0,tokens=0,running=0,events=0
 for(let n of shown){
  if(n.state==='running')running++
  cache+=n.cacheRead||0;tokens+=n.tokens;calls+=n.calls
  for(let [k,v] of Object.entries(n.days)){add(dates,k,v);events+=v;add(projects,n.project||'미확인',v);add(sources,n.source,v)}
  for(let [k,v] of Object.entries(n.tools))add(tools,k,v)
  for(let [k,v] of Object.entries(n.models||{[n.model||'미확인']:n.tokens}))if(v)add(models,k,v)
 }
 const shift=(d,i)=>{let t=new Date(d+'T12:00');t.setDate(t.getDate()+i);return localDay(t)}
 let today=localDay(new Date()),delta=(new Date().getDay()+6)%7,first=shift(today,-357-delta),max=Math.max(1,...dates.values())
 let bucket=d=>period==='month'?d.slice(0,7):period==='week'?shift(d,-((new Date(d+'T12:00').getDay()+6)%7)):d
 let series=new Map()
 for(let i=0;i<12;i++){
 let d=period==='month'?localDay(new Date(new Date().getFullYear(),new Date().getMonth()-i,1)):shift(today,-i*(period==='week'?7:1))
 series.set(bucket(d),0)
 }
 for(let [d,v] of dates)if(series.has(bucket(d)))add(series,bucket(d),v)
 function bars(title,entries,c,unit,range=false){
 let peak=Math.max(1,...entries.map(a=>a[1]))
 return '<div class="panel stat"><h4>'+title+'</h4>'+(entries.length?entries.map(([k,v])=>'<div class="rank" title="'+esc(k)+'"><span class=cut>'+esc(k)+'</span><div><i style="background:'+(hue(k)||c)+';width:'+100*v/peak+'%"></i></div><b>'+num(v)+unit+'</b></div>').join(''):'<p>기록 없음</p>')+'</div>'
 }
 let top=m=>[...m].sort((a,b)=>b[1]-a[1]).slice(0,6)
 let cells=''
 for(let i=0;i<=357+delta;i++){
 let d=shift(first,i),v=dates.get(d)||0
 cells+='<button aria-label="'+d+' '+v+'건" title="'+d+' · '+v+'건" value="'+d+'" onclick="jumpDay(this.value)" style="background:'+(v?'rgba(36,220,175,'+(.22+.78*Math.sqrt(v/max))+')':'#192b43')+'"></button>'
 }
 return '<div class=stats><div class="row eventhead"><h3 class=grow>사용 통계</h3><small>선택 범위 · 전체 보관 기록</small></div><div class=metrics>'+[['동시 실행',running],['활동 일수',dates.size],['전체 이벤트',events],['도구 호출',calls],['기록된 토큰',tokens],['캐시 읽기 토큰',cache]].map(([k,v])=>'<div><small>'+k+'</small><h2>'+num(v)+'</h2></div>').join('')+'</div><div class="panel stat"><div class=row><h4 class=grow>52주 활동 히트맵</h4><small>날짜 선택 → 시간별 기록</small></div><div class=heat>'+cells+'</div><div class=row><small class=grow>'+first+'</small><small>'+today+'</small></div></div><div class="row periods"><h4 class=grow>최근 12개 기간 · 이벤트</h4>'+['day','week','month'].map((p,i)=>'<button class="'+(period===p?'on':'')+'" value="'+p+'" onclick="period=this.value;render()">'+['일','주','월'][i]+'</button>').join('')+'</div><div class=panels>'+bars(period==='week'?'월요일 시작':period==='day'?'일별':'월별',[...series],'#51acff','건')+'<div>'+bars('제품별 활동',top(sources),'#59a6ff','건')+bars('도구 호출 상위 6개',top(tools),'#26cea7','회')+'</div>'+bars('프로젝트별 활동 상위 6개',top(projects),'#bd96ff','건')+bars('모델별 토큰 상위 6개',top(models),'#ff9963','')+'</div><p>이벤트 수는 제품별 로그 형식에 따라 달라집니다. 토큰은 캐시 읽기를 포함하며 Codex는 세션의 마지막 모델 기준입니다. 청구량과 다를 수 있습니다.</p></div>'
}
