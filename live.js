let runningOnly=false,priority=true,compact=false
const isLive=n=>n?.state==='running'
function liveRank(n){
 if(isLive(n))return 0
 if(n.state==='error')return 2
 return 1
}
function orderLive(a,b){return (priority?liveRank(a)-liveRank(b):0)||b.last-a.last}
function toggleLive(){
 runningOnly=!runningOnly
 if(runningOnly){fold.clear();filter='';$('q').value=''}
 render()
}
function openLive(id){
 selected=id;tab=0;filter='';hide=false;fold.clear();scale=0
 $('q').value='';view=0;filter=root(map[id]).id
 history.replaceState(null,'','/')
 render()
 document.querySelector('article').scrollTop=0
 let target=$('stage')?.querySelector('.sel')
 if(target)target.scrollIntoView({block:'nearest',inline:'nearest'})
 if(innerWidth<=900)document.querySelector('article').scrollIntoView({behavior:'smooth'})
}
function timer(s){
 s=Math.max(0,s)
 return (s>=3600?pad(Math.floor(s/3600))+':':'')+pad(Math.floor(s/60)%60)+':'+pad(s%60)
}
function updatePulse(){
 const now=Math.floor(Date.now()/1000)
 for(let el of document.querySelectorAll('[data-pulse]')){
  let n=map[el.dataset.pulse];if(!n)continue
  let bars=Array(30).fill(0)
  for(let [t,c] of Object.entries(n.recent||{})){
   let age=now-Number(t)
   if(age>=0&&age<60)bars[29-Math.floor(age/2)]+=c
  }
  let peak=Math.max(2,...bars),total=bars.reduce((a,b)=>a+b,0)
  el.title='최근 60초 · '+total+'건 · 막대당 2초'
  el.innerHTML=bars.map((v,i)=>'<i title="'+(60-2*i)+'~'+(59-2*i)+'초 전 · '+v+'건" style="height:'+(v?Math.max(18,100*v/peak):7)+'%;opacity:'+(v?1:.25)+'"></i>').join('')
  let wrap=el.closest('.agentLive')
  if(wrap){
   wrap.querySelector('.elapsed').textContent=timer(now-n.start)
   wrap.querySelector('.ago').textContent='최근 '+Math.max(0,now-n.last)+'초 전'
   wrap.querySelector('.total60').textContent='60초 · '+total+'건'
  }
 }
}
function drawLive(){
 const all=data.filter(isLive),runs=all.filter(n=>matchProvider(n)&&(!filter||root(n).id===filter)&&(!hide||n.kind!=='검토')).sort((a,b)=>a.start-b.start||a.id.localeCompare(b.id))
 document.title=(all.length?'🟢 ('+all.length+') ':'')+'AI Monitor'
 const strip=$('strip'),pos=strip.scrollLeft
 $('liveCount').textContent=runs.length+(runs.length!==all.length?' / '+all.length:'')
 $('liveCount').title='표시 중 / 전체 실행 수'
 $('only').classList.toggle('on',runningOnly)
 $('only').setAttribute('aria-pressed',String(runningOnly))
 $('first').classList.toggle('on',priority)
 $('first').setAttribute('aria-pressed',String(priority))
 $('first').disabled=view>=4
 $('collapseLive').textContent=compact?'펼치기':'접기'
 strip.hidden=compact||!runs.length
 $('noRun').textContent=runs.length?'':'현재 범위에 실행 중인 세션 없음'
 strip.innerHTML=runs.map(n=>'<button class="agentLive '+(n.id===selected?'picked':'')+'" data-open="'+esc(n.id)+'" title="'+name(n)+'"><span class=row><i class=dot></i><strong class="cut grow">'+name(n)+'</strong><time class=elapsed></time></span><span class="cut origin">'+(supportsEnv(n.source)?label(n)+(n.parent?'':' · 메인'):esc(n.source)+(n.parent?' · '+label(n):' · 메인'))+'</span><span class="cut recent">'+esc(n.log[0]?.[1]||'작업 시작')+'</span><span class=pulse data-pulse="'+esc(n.id)+'"></span><span class="row subline"><span class=total60></span><span class=grow></span><span class=ago></span></span></button>').join('')
 strip.scrollLeft=pos
 updatePulse()
}
function enhanceTree(){
 let s=$('stage')
 document.querySelectorAll('#board .list [data-id],#board .card[data-id]').forEach(el=>{
  let n=map[el.dataset.id];if(!n)return
  el.classList.add('status-'+n.state)
  if(isLive(n)&&el.classList.contains('card')){
   let p=document.createElement('span');p.className='pulse';p.dataset.pulse=n.id;el.appendChild(p)
  }
 })
 if(!s)return
 for(let el of s.querySelectorAll('.status-running')){
  let tree=el.parentElement
  while(tree&&tree!==s){
   if(tree.matches('.limb,.stack,.tree'))tree.classList.add('lit')
   tree=tree.parentElement
  }
 }
}
setInterval(updatePulse,1000)
