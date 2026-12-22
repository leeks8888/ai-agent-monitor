"""Read only local Claude event envelopes. Never retain message text or arguments."""
from pathlib import Path
from datetime import datetime
import os,json,time

config=Path(os.environ.get('CLAUDE_CONFIG_DIR') or Path.home()/'.claude')
desktop=Path(os.environ.get('MONITOR_CLAUDE_DESKTOP') or Path.home()/'Library/Application Support/Claude')
cache={}
metadata={}

def timestamp(value):
    if isinstance(value,(int,float)):return int(value/1000 if value>1e11 else value)
    try:return int(datetime.fromisoformat(value.replace('Z','+00:00')).timestamp())
    except Exception:return 0

def load_meta(f):
    stamp=f.stat().st_mtime_ns
    if f not in metadata or metadata[f][0]!=stamp:
        raw=json.loads(f.read_bytes())
        metadata[f]=(stamp,{k:raw.get(k) for k in ('cliSessionId','model','createdAt','lastActivityAt','title','cwd')})
    return metadata[f][1]

def initial():
    return dict(start=0,last=0,end=0,state='unknown',log=[],history={},calls=0,files=[],model='',branch='',project='',tokens=0,cacheRead=0,usage={},models={},seen=set(),desktop=False)

def event(n,x,cow):
    t=timestamp(x.get('timestamp')) or timestamp(x.get('_audit_timestamp'))
    if not t:return
    typ=x.get('type')
    m=x.get('message') or {}
    if not isinstance(m,dict):return
    if x.get('entrypoint')=='claude-desktop':n['desktop']=True
    if x.get('cwd'):n['project']=Path(x['cwd']).name
    if x.get('gitBranch'):n['branch']=x['gitBranch']
    def add(label,key=None,state=None):
        if key:
            if key in n['seen']:return
            n['seen'].add(key)
        if state:
            if state=='running' and n['state']!='running':n['start']=t
            n['state']=state
            n['end']=0 if state=='running' else t
        n['last']=max(n['last'],t)
        n['history'].setdefault(datetime.fromtimestamp(t).date().isoformat(),[]).append([t,label])
        n['log']=([[t,label]]+n['log'])[:40]
        if label.startswith('도구 호출'):n['calls']+=1
    if typ=='assistant' and (x.get('isApiErrorMessage') or x.get('apiError')):
        add('인증 실패' if x.get('error')=='authentication_failed' else 'API 오류',x.get('uuid'),'error')
    elif typ=='result':
        failed=x.get('is_error') or str(x.get('subtype')).startswith('error')
        add('작업 실패' if failed else '작업 완료',x.get('uuid'),'error' if failed else 'done')
    elif typ=='system' and x.get('subtype')=='init':add('작업 시작',x.get('uuid'),'running')
    elif typ=='system' and x.get('subtype') in ('stop_hook_summary','turn_duration') and n['state']=='running' and not cow:
        add('턴 종료',x.get('uuid'),'done')
    elif typ in ('assistant','user'):
        content=m.get('content')
        if typ=='user' and not cow:
            if x.get('queueTranscriptOnly'):return
            if isinstance(content,str) and content.startswith(('<local-command-','<command-name>')):return
        blocks=[v for v in content if isinstance(v,dict)] if isinstance(content,list) else []
        if typ=='assistant':
            mid=m.get('id') or x.get('requestId') or x.get('uuid')
            model=m.get('model')
            if model and model!='<synthetic>':n['model']=model
            u=m.get('usage') or {}
            if mid and u and model!='<synthetic>':
                fields=('input_tokens','output_tokens','cache_read_input_tokens','cache_creation_input_tokens')
                old=n['usage'].get(mid,(0,)*4)
                new=tuple(max(prev,u.get(k) or 0) for k,prev in zip(fields,old))
                n['tokens']+=sum(new)-sum(old)
                key=model or n['model'] or '미확인'
                n['models'][key]=n['models'].get(key,0)+sum(new)-sum(old)
                n['cacheRead']+=new[2]-old[2]
                n['usage'][mid]=new
            if any(v.get('type')=='text' for v in blocks) or isinstance(content,str):
                add('응답 작성','msg:'+str(mid),None if 'end:'+str(mid) in n['seen'] else 'running')
            for v in blocks:
                if v.get('type')=='tool_use':
                    if not cow and x.get('isSidechain') and v.get('name')=='SubagentHandback' and v.get('id'):
                        n['seen'].add('handback:'+v['id'])
                    add('도구 호출 · '+str(v.get('name',''))[:80],v.get('id'),'running')
            if not cow and m.get('stop_reason') in ('end_turn','stop_sequence'):
                add('턴 종료','end:'+str(mid),'done')
        elif any(v.get('type')=='tool_result' for v in blocks):
            for v in blocks:
                if v.get('type')=='tool_result':
                    tool_id=str(v.get('tool_use_id'))
                    if 'handback:'+tool_id in n['seen'] and not v.get('is_error'):
                        add('Subagent 결과 반환','out:'+tool_id,'done')
                    else:
                        add('도구 오류' if v.get('is_error') else '도구 응답 수신','out:'+tool_id,'running')
        elif not x.get('isMeta'):add('사용자 요청',x.get('uuid'),'running')

def read(f,cow,sid):
    st=f.stat()
    pos,ino,n=cache.get(f,(0,0,None))
    if not n or pos>st.st_size or ino!=st.st_ino:pos,n=0,initial()
    if pos!=st.st_size:
        with f.open('rb') as h:
            h.seek(pos)
            while line:=h.readline():
                if not line.endswith(b'\n'):break
                pos=h.tell()
                try:
                    x=json.loads(line)
                    if not cow and not f.name.startswith("agent-") and x.get('sessionId') and x['sessionId']!=sid:continue
                    event(n,x,cow)
                except (ValueError,TypeError,AttributeError,OverflowError):continue
        cache[f]=(pos,st.st_ino,n)
    return n

def registered_agents():
    """Read only name and description from user agent Markdown front matter."""
    for file in sorted((config/'agents').glob('*.md')):
        if file.is_symlink() or not file.is_file():continue
        try:
            with file.open(encoding='utf-8-sig') as stream:
                header=stream.read(65536).splitlines()
            if not header or header[0].strip()!='---':raise ValueError()
            fields={}
            key=''
            for line in header[1:]:
                if line.rstrip()=='---':break
                if not line.strip() or line.lstrip().startswith('#'):continue
                if line[0].isspace():
                    if key=='description':fields[key]+=' '+line.strip()
                    continue
                key,_,value=line.partition(':')
                if key in ('name','description'):
                    value=value.strip()
                    fields[key]='' if value in ('|','>','|-','>-','|+','>+') else value
            else:raise ValueError()
            name=fields.get('name','').strip().strip(chr(34)+chr(39))
            desc=fields.get('description','').strip().strip(chr(34)+chr(39))
            yield dict(source='Claude',name=name or file.stem,file=file.name,
                       description=desc[:240],valid=bool(name and desc))
        except (OSError,ValueError):
            yield dict(source='Claude',name=file.stem,file=file.name,
                       description='설정 헤더를 읽을 수 없습니다.',valid=False)


def agent_role(path):
    meta=path.with_suffix('.meta.json')
    if meta.is_symlink() or not meta.is_file():return None
    try:
        with meta.open(encoding='utf8') as f:record=json.load(f)
        role=record.get('agentType')
        if isinstance(role,str) and not record.get('isBuiltIn'):return role
    except (OSError,ValueError,AttributeError):pass
    return None


def collect():
    nodes={};errors=0;paths=set();meta={};cowfiles={}
    for folder,cow in [('claude-code-sessions',False),('local-agent-mode-sessions',True)]:
        for f in (desktop/folder).glob('*/*/local_*.json'):
            try:
                m=load_meta(f)
                if cow:cowfiles[f.with_suffix('')/'audit.jsonl']=m
                elif m['cliSessionId']:meta[m['cliSessionId']]=m
            except (OSError,ValueError,AttributeError):errors+=1
    base=config/'projects'
    def install(f,sid,parent,m,cow=False):
        nonlocal errors
        try:
            if f and f.is_file() and not f.is_symlink():
                paths.add(f);n=read(f,cow,parent or sid)
            else:n=initial()
            if not n['last'] and not m:return
            source='Cowork' if cow else 'Desktop Code' if m or n['desktop'] else 'Claude Code'
            key=('cow:' if cow else 'cc:')+sid
            x={k:v for k,v in n.items() if k not in ('usage','seen','desktop')}
            x['_chat']=('cow' if cow else 'cc',f,parent or sid,desktop/'local-agent-mode-sessions' if cow else base)
            x['last']=x['last'] or timestamp(m.get('lastActivityAt'))
            x['start']=x['start'] or timestamp(m.get('createdAt')) or x['last']
            project=x['project'] or Path(m.get('cwd') or '').name
            if cow and (not project or project.startswith('local_')):project='Cowork'
            role=agent_role(f) if parent else None
            title=((role or 'Subagent')+' · '+sid[-6:]) if parent else str(m.get('title') or project or source)[:90]
            x.update(id=key,parent='cc:'+parent if parent else None,kind='작업' if parent else '메인',source=source,
                     title=title,name=None,role=role,model=x['model'] or m.get('model') or '',project=project)
            if x['state']=='running' and time.time()-x['last']>180:x['state']='stale'
            if key not in nodes or nodes[key]['last']<x['last']:nodes[key]=x
        except (OSError,ValueError,TypeError):errors+=1
    for f in base.glob('*/*.jsonl'):install(f,f.stem,None,meta.get(f.stem,{}))
    for sid,m in meta.items():
        if 'cc:'+sid not in nodes:install(None,sid,None,m)
    for f in base.glob('*/*/subagents/agent-*.jsonl'):
        parent=f.parent.parent.name
        install(f,parent+'/'+f.stem,parent,meta.get(parent,{}))
    for f,m in cowfiles.items():install(f,f.parent.name,None,m,True)
    for f in cache.keys()-paths:del cache[f]
    try:nodes.update(bridge_sessions())
    except OSError:errors+=1
    return nodes,errors

# Unified Claude sessions only expose the host-side tool bridge locally.
import re
bridge={}
bridge_pos=0
bridge_ino=None
def bridge_sessions():
    global bridge_pos,bridge_ino
    path=desktop.parents[1]/'Logs/Claude/main.log'
    if not path.is_file() or path.is_symlink():return {}
    st=path.stat()
    if bridge_ino!=st.st_ino or bridge_pos>st.st_size:
        bridge.clear()
        bridge_pos=0
        bridge_ino=st.st_ino
    with path.open('rb') as f:
        f.seek(bridge_pos)
        while line:=f.readline():
            if not line.endswith(b'\n'):break
            bridge_pos=f.tell()
            if b'[remote-bash] vmUser=rcw-' not in line and b'LocalAgentModeSessions.reattachRemoteSessionFolders: cse_' not in line:continue
            m=re.match(rb'^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) \[info\] (?:\[remote-bash\] vmUser=rcw-([a-zA-Z0-9]{16,40}) |LocalAgentModeSessions\.reattachRemoteSessionFolders: cse_([a-zA-Z0-9]{16,40}) )',line)
            if not m:continue
            t=timestamp(m[1].decode())
            if not t:continue
            key='cow:remote-'+(m[2] or m[3]).decode().lower()
            n=bridge.setdefault(key,dict(id=key,source='Cowork',parent=None,kind='메인',title='Cowork · 로컬 연결 '+key[-6:],name=None,role=None,model='',branch='',project='Claude 통합 모드',start=t,last=t,end=0,state='bridge',log=[],history={},files=[],tokens=0,calls=0))
            label='도구 호출 · 로컬 셸' if m[2] else '폴더 연결'
            n['history'].setdefault(m[1][:10].decode(),[]).append([t,label])
            n['last']=t
            n['log']=([[t,label]]+n['log'])[:40]
    return {k:v.copy() for k,v in bridge.items()}
