import workspaces
import agent_registry as registry
import chat
import antigravity_logs
import claude_logs,tomllib,hermes_logs
from collections import Counter
import os, json, time, sqlite3, threading, sys
from pathlib import Path
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOME=Path(os.getenv('CODEX_HOME') or Path.home()/'.codex')
BASE=Path(__file__).resolve().parent
PORT=int(os.getenv('MONITOR_PORT','8765'))
cache={}
chat_refs={}
snapshot=b''
activity={}
def stamp(s):
    try:return int(datetime.fromisoformat(s.replace('Z','+00:00')).timestamp())
    except Exception:return 0

def codex_environment(meta):
    origin=str(meta.get('originator') or '').lower().replace('_',' ').replace('-',' ')
    src=meta.get('source')
    if 'desktop' in origin or origin=='codex app':return 'desktop'
    if src in ('cli','exec') or origin.startswith('codex cli'):return 'cli'
    if src in ('vscode','ide') or any(k in origin for k in ('vscode','vs code','jetbrains','codex ide')):return 'ide'
    return 'unknown'

def assign_codex_environments(nodes):
    for n in nodes.values():
        n['source']='Codex'
        root=n
        seen=set()
        while root['parent'] in nodes and root['parent'] not in seen:
            seen.add(root['id'])
            root=nodes[root['parent']]
        if root['environment']!='unknown':
            n['environment']=root['environment']

def read(path):
    stat=path.stat()
    pos,n,ino=cache.get(path,(0,None,None))
    if stat.st_ino!=ino or pos>stat.st_size:pos,n=0,None
    if pos==stat.st_size:return n
    with path.open('rb') as f:
        f.seek(pos)
        while line:=f.readline():
            if not line.endswith(b'\n'):break
            pos=f.tell()
            if n and n['skip']:
                n['skip']-=1
                continue
            try:r=json.loads(line)
            except ValueError:continue
            p=r.get('payload')
            if not isinstance(p,dict):continue
            t=stamp(r.get('timestamp')); k=p.get('type'); kind=r.get('type')
            if kind=='session_meta':
                if n is not None:continue  # Ignore inherited parent metadata
                src=p.get('source')
                sub=(src.get('subagent') or {}) if isinstance(src,dict) else {}
                spawn=sub.get('thread_spawn',{}) if isinstance(sub,dict) else {}
                parent=p.get('parent_thread_id') or spawn.get('parent_thread_id')
                guardian=p.get('thread_source')=='guardian_review' or sub=={'other':'guardian'}
                n=dict(id=p['id'],parent=parent,environment=codex_environment(p),kind='검토' if guardian else '작업' if parent or sub else '메인',
                    name=spawn.get('agent_nickname') or p.get('agent_nickname'),role=spawn.get('agent_role') or p.get('agent_role'),
                    project=Path(p.get('cwd') or '').name,branch=(p.get('git') or {}).get('branch'),model='',start=t,last=t,end=0,state='unknown',log=[],history={},files=[],tokens=0,calls=0)
                n['skip']=max(0,(p.get('subagent_history_start_ordinal') or 1)-1)
                continue
            if not n or t<n['start']:continue
            title=''
            if kind=='event_msg':
                if k=='task_started':
                    n.update(start=t,state='running',end=0);title='작업 시작'
                elif k in ('task_complete','turn_aborted','task_failed'):
                    n.update(state={'task_complete':'done','turn_aborted':'stop','task_failed':'error'}[k],end=t)
                    title={'task_complete':'작업 완료','turn_aborted':'작업 중단','task_failed':'작업 실패'}[k]
                elif k=='token_count':
                    n['tokens']=((p.get('info') or {}).get('total_token_usage') or {}).get('total_tokens') or n['tokens']
                elif k=='patch_apply_end' and p.get('success'):
                    for file in (p.get('changes') or {}):
                        if file not in n['files']:n['files'].append(file)
                    title='파일 변경 적용'
            elif kind=='token_usage_record':
                n['cacheRead']=(p.get('thread_token_usage') or {}).get('cached_input_tokens') or 0
                n['tokens']=(p.get('thread_token_usage') or {}).get('total_tokens') or n['tokens']
                n['model']=p.get('model') or n['model']
            elif kind=='turn_context':n['model']=p.get('model','')
            elif kind=='response_item':
                if k in ('custom_tool_call','function_call'):
                    title='도구 호출 · '+str(p.get('name',''))[:70];n['calls']+=1
                elif k in ('custom_tool_call_output','function_call_output'):title='도구 응답 수신'
                elif k=='message' and p.get('role')=='assistant':title='응답 작성'
            if title:
                day=datetime.fromtimestamp(t).date().isoformat()
                n['history'].setdefault(day,[]).append([t,title])
                n['log']=([[t,title]]+n['log'])[:40]
            n['last']=max(n['last'],t)
    cache[path]=(pos,n,stat.st_ino)
    return n

def antigravity_definitions():
    return registry.antigravity_agents(antigravity_logs.ROOT/'config')


def registered_agents(nodes=None):
    agents=[]
    for file in sorted((HOME/'agents').glob('*.toml')):
        if file.is_symlink():continue
        try:
            a=tomllib.loads(file.read_text(encoding='utf8'))
            agents.append(dict(name=str(a.get('name') or file.stem),description=str(a.get('description') or '')[:240],file=file.name,valid=True))
        except (OSError,ValueError):
            agents.append(dict(name=file.stem,description='TOML 파일을 읽을 수 없습니다.',file=file.name,valid=False))
    for agent in agents:agent.update(source="Codex",file=registry.display_path(HOME/"agents"/agent["file"]))
    for file in sorted((claude_logs.config/'agents').glob('*.md')):
        if file.is_file() and not file.is_symlink():
            agents.append(dict(registry.markdown_agent(file),source='Claude',file=registry.display_path(file)))
    agents.extend(registry.hermes_profiles(hermes_logs.HOME))
    agents.extend(antigravity_definitions())
    registry.bind_agents(agents,nodes or {})
    return agents

def scan():
    global snapshot,activity,chat_refs
    titles={};edges={}
    try:
        db=sqlite3.connect((HOME/'state_5.sqlite').as_uri()+'?mode=ro',uri=True,timeout=.2)
        try:
            titles=dict(db.execute('select id,substr(title,1,90) from threads'))
            edges=dict(db.execute('select child_thread_id,parent_thread_id from thread_spawn_edges'))
        finally:db.close()
    except sqlite3.Error:pass
    nodes={};errors=0
    paths=set((HOME/'sessions').rglob('*.jsonl'))
    for old in cache.keys()-paths:del cache[old]
    for path in paths:
        try:
            n=read(path)
            if not n:continue
            x=n.copy()
            x['_chat']=('codex',path,n['id'],HOME/'sessions')
            if not x['parent'] and x['id'] in edges:x.update(parent=edges[x['id']],kind='작업')
            x['title']=x['name'] or ('자동 검토' if x['kind']=='검토' else titles.get(x['id'])) or x['role'] or x['project'] or 'Codex'
            if x['state']=='running' and time.time()-x['last']>180:x['state']='stale'
            previous=nodes.get(x['id'])
            if previous:
                if previous['last']>x['last']:x,previous=previous,x
                combined=dict(previous['history'])
                for day,rows in x['history'].items():
                    if day in combined:
                        counts=Counter(map(tuple,combined[day])) | Counter(map(tuple,rows))
                        combined[day]=sorted(counts.elements())
                    else:combined[day]=rows
                x['history']=combined
            nodes[x['id']]=x
        except Exception:errors+=1
    assign_codex_environments(nodes)
    try:
        extra,failed=claude_logs.collect()
        nodes.update(extra)
        errors+=failed
    except Exception as exc:
        print('Claude:',type(exc).__name__,flush=True)
        errors+=1
    try:
        ag,failed=antigravity_logs.collect()
        nodes.update(ag)
        errors+=failed
    except Exception as exc:
        print('Antigravity:',type(exc).__name__,flush=True)
        errors+=1
    hermes,failed=hermes_logs.collect()
    nodes.update(hermes)
    errors+=failed
    for n in nodes.values():
        if n['state']=='running':
            cutoff=int(time.time())-60
            n['recent']=Counter(t for day,rows in n['history'].items() if day>=datetime.fromtimestamp(cutoff).date().isoformat() for t,_ in rows if t>cutoff)
        n['days']={day:len(rows) for day,rows in n['history'].items()}
        n['tools']=Counter(label.split(' · ',1)[1] for rows in n['history'].values() for _,label in rows if label.startswith('도구 호출 · '))
        n['calls']=sum(n['tools'].values())
    chat_refs={key:n.pop('_chat',None) for key,n in nodes.items()}
    activity={key:n.pop('history') for key,n in nodes.items()}
    snapshot=json.dumps(dict(agents=registered_agents(nodes),nodes=sorted(nodes.values(),key=lambda n:-n['last']),errors=errors,at=int(time.time())),ensure_ascii=False).encode()

def loop():
    while True:
        try:scan()
        except Exception as e:print(type(e).__name__,flush=True)
        time.sleep(1)

manager = None

def start_manager():
    global manager
    manager = workspaces.Manager(lambda: (snapshot,activity))

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_POST(self):
        host=self.headers.get('Host')
        if (self.path not in ('/chat','/workspaces') or host not in (f'127.0.0.1:{PORT}',f'localhost:{PORT}')
            or self.headers.get('Origin')!='http://'+host
            or self.headers.get('Sec-Fetch-Site')!='same-origin'
            or self.headers.get('Content-Type')!='application/json'
            or self.headers.get('X-Local-Chat')!='1'):
            return self.send_error(403)
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=4096:return self.send_error(400)
            req=json.loads(self.rfile.read(size))
            if self.path=='/workspaces':
                try:
                    manager.update(req)
                except (ValueError,TypeError,KeyError,AttributeError,StopIteration,OSError):
                    return self.send_error(400)
                self.send_response(204)
                self.end_headers()
                return
            if manager and manager.mode=='collector':return self.send_error(403)
            ref=chat_refs[req['id']]
        except (ValueError,KeyError,TypeError):return self.send_error(404)
        try:
            result=chat.transcript(ref,req.get('revision'))
        except (OSError,ValueError,sqlite3.Error):return self.send_error(503)
        body=b'' if result is None else json.dumps(result,ensure_ascii=False).encode()
        self.send_response(204 if result is None else 200)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Cache-Control','private, no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get('Host') not in [f'127.0.0.1:{PORT}',f'localhost:{PORT}'] or (self.path != '/' and self.headers.get('Sec-Fetch-Site')=='cross-site'):
            return self.send_error(403)
        if self.path.startswith('/activity?day='):
            day=self.path.split('=',1)[1]
            if len(day)!=10:return self.send_error(400)
            body=json.dumps(manager.activity(day),ensure_ascii=False).encode()
            mime='application/json'
        elif self.path=='/agents':
            body,mime=json.dumps(manager.data()['agents']).encode(),'application/json'
        elif self.path=='/data':
            if not snapshot:return self.send_error(503)
            body,mime=json.dumps(manager.data()).encode(),'application/json'
        elif self.path in ('/','/lucide.min.js','/chat.js','/chat.css','/markdown-it.min.js','/stats.js','/stats.css','/live.js','/live.css','/workspaces.js','/workspaces.css'):
            body=(BASE/('index.html' if self.path=='/' else self.path[1:])).read_bytes()
            mime='text/html' if self.path=='/' else 'text/css' if self.path.endswith('.css') else 'application/javascript'
        else:return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
        self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
if __name__=='__main__':
    server=ThreadingHTTPServer(('127.0.0.1',PORT),Handler)
    scan()
    start_manager()
    threading.Thread(target=loop,daemon=True).start()
    server.serve_forever()
