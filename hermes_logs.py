"""Read local Hermes session metadata and event envelopes, never message content."""
import os
import sqlite3
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path

HOME = Path(os.environ.get("HERMES_HOME") or Path.home()/".hermes")
_cache = {}


def read_database(path, profile):
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True, timeout=.15)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        sessions = {r["id"]:r for r in db.execute("""
            SELECT id,source,model,parent_session_id,started_at,ended_at,end_reason,
                   input_tokens,output_tokens,cache_read_tokens,cache_write_tokens,
                   reasoning_tokens,estimated_cost_usd,actual_cost_usd,api_call_count,
                   cwd,git_branch,substr(title,1,90) title
              FROM sessions WHERE coalesce(hidden,0)=0
        """)}
        nodes = {}
        prefix = "hm:"+profile+":"
        for sid,r in sessions.items():
            child = r["source"]=="subagent"
            parent = r["parent_session_id"] if child else None
            seen = {sid}
            ancestor = r
            while ancestor["source"]=="subagent" and ancestor["parent_session_id"] in sessions:
                pid = ancestor["parent_session_id"]
                if pid in seen:
                    parent = None
                    break
                seen.add(pid)
                ancestor = sessions[pid]
            start = int(r["started_at"] or 0)
            env = ancestor["source"] or "unknown"
            project = Path(r["cwd"] or "").name or "Hermes"
            tokens = sum(r[k] or 0 for k in ("input_tokens","output_tokens","cache_read_tokens","cache_write_tokens"))
            nodes[sid] = dict(id=prefix+sid, source="Hermes", environment=env,
                parent=prefix+parent if parent else None, profile=profile,kind="작업" if child else "메인",
                title=r["title"] or (("Subagent" if child else project)+" · "+sid[-6:]),
                role=None,name=None,project=project,branch=r["git_branch"],model=r["model"] or "",
                start=start,last=start,end=int(r["ended_at"] or 0),state="unknown",files=[],
                tokens=tokens,cacheRead=r["cache_read_tokens"] or 0,cacheWrite=r["cache_write_tokens"] or 0,
                reasoning=r["reasoning_tokens"] or 0,apiCalls=r["api_call_count"] or 0,
                estimate=r["estimated_cost_usd"],actual=r["actual_cost_usd"],history={},log=[])
        def add(n,t,label):
            if t<=0:return
            n["last"]=max(n["last"],t)
            n["history"].setdefault(datetime.fromtimestamp(t).date().isoformat(),[]).append([t,label])
            n["log"]=([[t,label]]+n["log"])[:40]

        # Only project tool names and identifiers out of JSON. Keep arguments out of the API.
        seen_calls=set()
        for row in db.execute("""
            SELECT m.id,m.session_id,m.timestamp,m.role,m.finish_reason,
                   json_extract(j.value,'$.id'),json_extract(j.value,'$.function.name'),
                   CASE WHEN m.role='tool' AND m.tool_name='delegate_task' AND json_valid(m.content)
                        THEN json_type(m.content,'$.error')='text' ELSE 0 END
              FROM messages m LEFT JOIN json_each(CASE WHEN json_valid(m.tool_calls)
                     THEN m.tool_calls ELSE '[]' END) j ON m.role='assistant'
             WHERE m.role IN ('user','assistant','tool') AND m.timestamp>0
             ORDER BY m.timestamp,m.id,j.key
        """):
            mid,sid,ts,role,finish,uid,tool,rejected=row
            if sid not in nodes:continue
            n=nodes[sid]
            t=int(ts)
            if role=="user":
                n.update(state="running",start=t)
                add(n,t,"사용자 요청")
            elif role=="tool":
                add(n,t,"위임 오류" if rejected else "도구 응답 수신")
                n["state"]="running"
            elif tool:
                key=(sid,uid) if uid else (sid,mid,tool)
                if key in seen_calls:continue
                seen_calls.add(key)
                add(n,t,"도구 호출 · "+str(tool)[:80])
                n["state"]="running"
            else:
                add(n,t,"응답 작성")
                n["state"]="error" if finish=="error" else "running" if finish=="tool_calls" else "done"
        for sid,n in nodes.items():
            if n["end"]:
                reason=sessions[sid]["end_reason"] or ""
                if any(w in reason for w in ("error","fail","timeout")):n["state"]="error"
                elif any(w in reason for w in ("abort","cancel","orphan","interrupt")):n["state"]="stop"
                elif n["state"]!="error":n["state"]="done"
                add(n,n["end"],{"error":"세션 실패","stop":"세션 중단","done":"세션 종료"}[n["state"]])
            elif n["state"]=="done":n["end"]=n["last"]
        return {n["id"]:n for n in nodes.values()}


def collect():
    paths=[HOME/"state.db",*(HOME/"profiles").glob("*/state.db")]
    result={}
    errors=0
    for path in paths:
        if not path.is_file() or path.is_symlink():continue
        try:
            profile="default" if path.parent==HOME else path.parent.name
            files=[path,Path(str(path)+"-wal")]
            stamp=[]
            for f in files:
                if f.exists():
                    stat=f.stat()
                    stamp.append((stat.st_ino,stat.st_size,stat.st_mtime_ns))
            if path not in _cache or _cache[path][0]!=stamp:
                _cache[path]=(stamp,read_database(path,profile))
        except (OSError,ValueError,TypeError,sqlite3.Error):
            errors+=1
        for key,raw in _cache.get(path,(None,{}))[1].items():
            n=raw.copy()
            n["_chat"]=("hm",path,key[len("hm:"+profile+":"):],HOME)
            if n["state"]=="running" and time.time()-n["last"]>180:n["state"]="stale"
            result[key]=n
    return result,errors
