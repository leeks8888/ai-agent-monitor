"""Read-only Google Antigravity summary and transcript adapter."""
from collections import Counter
from contextlib import closing
from datetime import datetime
import json
from agent_registry import folder_path
from pathlib import Path
import sqlite3
import time

ROOT = Path.home()/".gemini"
CLIENTS = {"antigravity":"desktop", "antigravity-ide":"ide", "antigravity-cli":"cli"}
_cache = {}


def timestamp(value):
    if not value:
        return 0
    return max(0, int(datetime.fromisoformat(value.replace("Z","+00:00")).timestamp()))


def summaries():
    result = {}
    errors = 0
    for folder,env in CLIENTS.items():
        path = ROOT/folder/"conversation_summaries.db"
        if not path.is_file() or path.is_symlink():
            continue
        try:
            with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True, timeout=.15)) as db:
                db.row_factory = sqlite3.Row
                for row in db.execute("""
                    SELECT conversation_id,substr(title,1,90) title,last_modified_time,
                      workspace_uris,status,agent_name,parent_conversation_id,not_fully_idle,
                      killed,last_user_input_time,app_data_dir,source
                    FROM conversation_summaries
                """):
                    meta = dict(row)
                    origin = Path(row["app_data_dir"] or "").name
                    meta["env"] = CLIENTS.get(origin,env)
                    if row["source"] == "CORTEX_TRAJECTORY_SOURCE_CLI":
                        meta["env"] = "cli"
                    result[row["conversation_id"]] = meta
        except sqlite3.Error:
            errors += 1
    return result,errors


def transcript(path):
    st = path.stat()
    stamp = (st.st_ino,st.st_size,st.st_mtime_ns)
    if path in _cache and stamp == _cache[path][0]:
        return _cache[path][1]
    # Antigravity may rewrite an existing step in place, including its token counts.
    steps = {}
    with path.open("rb") as stream:
        for i,line in enumerate(stream):
            try:
                r = json.loads(line)
            except ValueError:
                if not line.endswith(b"\n"):
                    break
                raise
            ts = timestamp(r.get("created_at"))
            if not ts:
                continue
            calls = [str(tool["name"])[:90] for tool in r.get("tool_calls") or []
                     if isinstance(tool,dict) and tool.get("name")]
            steps[r.get("step_index",i)] = (ts,r.get("type"),r.get("status"),calls,
                r.get("model") or "",int(r.get("input_tokens") or 0),
                int(r.get("output_tokens") or 0),int(r.get("cache_read_tokens") or 0))
    result = sorted(steps.values(),key=lambda item:item[0])
    _cache[path] = stamp,result
    return result


def session(sid,meta,env,steps):
    parent = meta.get("parent_conversation_id")
    role = meta.get("agent_name") or ""
    project = ""
    roots = []
    try:
        paths = json.loads(meta.get("workspace_uris") or "[]")
        roots=[p for uri in paths if isinstance(uri,str) and (p:=folder_path(uri))]
        if roots:project=roots[0].name
    except (ValueError,TypeError,KeyError,IndexError):
        pass
    modified = timestamp(meta.get("last_modified_time"))
    last = max(modified,steps[-1][0] if steps else 0)
    start = timestamp(meta.get("last_user_input_time")) or (steps[0][0] if steps else last)
    title = meta.get("title") or project or "Antigravity"
    if parent:
        title = (role or "Subagent")+" · "+sid[-6:]
    n = dict(id="ag:"+sid,parent="ag:"+parent if parent else None,source="Antigravity",
        _workspaces=roots,environment=env,kind="작업" if parent else "메인",role=role,name=None,title=title,
        project=project or "Antigravity",branch="",model="",start=start,last=last,end=0,
        state="unknown",log=[],history={},files=[],tokens=0,cacheRead=0,models=Counter(),
        stepCount=len(steps),reported=0)
    def record(t,label):
        n["history"].setdefault(datetime.fromtimestamp(t).date().isoformat(),[]).append([t,label])
        n["log"].append([t,label])

    for t,kind,status,tools,model,inp,out,cache in steps:
        if model:
            n["model"]=model
        if inp or out or cache:
            n["reported"]+=1
            n["cacheRead"]+=cache
            n["tokens"]+=inp+out+cache
            n["models"][model or "미확인"]+=inp+out+cache
        if kind=="USER_INPUT":
            n["start"]=t
            record(t,"사용자 요청")
        elif kind=="ERROR_MESSAGE" or status=="ERROR":
            record(t,"오류 기록")
        elif kind=="PLANNER_RESPONSE" and not tools:
            record(t,"응답 작성")
        elif not tools:
            record(t,{"GENERIC":"도구 응답","SYSTEM_MESSAGE":"시스템 이벤트",
                      "RUN_COMMAND":"명령 실행","CODE_ACTION":"코드 작업",
                      "VIEW_FILE":"파일 조회"}.get(kind,kind or "기타 활동"))
        for tool in tools:
            record(t,"도구 호출 · "+tool)

    n["log"]=n["log"][-40:][::-1]
    status=(meta.get("status") or "").removeprefix("CASCADE_RUN_STATUS_")
    tail=steps[-1] if steps else None
    newer=tail and tail[0]>modified
    if meta.get("killed"):
        state="stop"
    elif status=="RUNNING" or meta.get("not_fully_idle"):
        state="running"
    elif tail and (tail[1]=="ERROR_MESSAGE" or tail[2]=="ERROR"):
        state="error"
    elif status=="IDLE" and not newer:
        state="done"
    elif tail:
        state="done" if tail[1]=="PLANNER_RESPONSE" and tail[2]=="DONE" and not tail[3] else "running"
    else:
        state="unknown"
    if state=="running" and time.time()-last>180:
        state="stale"
    n["state"]=state
    if state in ("stop","done","error"):
        n["end"]=last
    return n


def collect():
    meta,errors=summaries()
    logs={}
    for folder,env in CLIENTS.items():
        for f in (ROOT/folder/"brain").glob("*/.system_generated/logs/transcript.jsonl"):
            if not f.is_symlink():
                logs[f.parents[2].name]=(env,f)
    for f in _cache.keys()-{p for _,p in logs.values()}:
        del _cache[f]
    nodes={}
    for sid in sorted(meta.keys()|logs.keys()):
        item=meta.get(sid,{})
        env,path=logs.get(sid,(item.get("env","desktop"),None))
        try:
            n=session(sid,item,env,transcript(path) if path else [])
            n["_chat"]=("ag",path,sid,ROOT)
            nodes[n["id"]]=n
        except (OSError,ValueError,TypeError,AttributeError,OverflowError):
            errors+=1
    return nodes,errors
