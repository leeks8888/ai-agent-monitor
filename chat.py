"""On-demand, read-only transcript projections. No message cache or raw tool data."""
import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime

PRIVATE = re.compile(r'-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)')
ASSIGN = re.compile(r'''(?ix)
 ((?<![\w])(?:[\w.-]{0,80}?(?:api[ _-]?key|password|passwd|secret|token|access[_-]?key|private[_-]?key|client[_-]?secret|app[_-]?id|ad[_-]?unit[_-]?id|partner[_-]?key|license[_-]?key)|pwd|authorization|cookie|비밀번호|암호|토큰|인증키|API\s*키)
 ["'`*]*\s*(?::|=|\bis\b|은|는)\s*(?:(?:Bearer|Basic)\s+)?)
 (?:"[^"\n]*"|'[^'\n]*'|`[^`\n]*`|[^\s,;&]+)''')
SECRET = re.compile(r'''(?ix)
 (?:Bearer|Basic)\s+[a-z0-9._~+/=-]{8,}
 |(?:sk-|gh[pousr]_|github_pat_|xox[baprs]-|AIza|AKIA|ASIA|glpat-|npm_|ya29\.|rk_live_|ca-app-pub-)[a-z0-9_./~-]{8,}
 |eyJ[\w-]+\.[\w-]+\.[\w-]+
 |(?<=://)[^/\s:@]+:[^/\s@]+@
 |(?<!\w)[a-z0-9_+/=-]{40,}(?!\w)''')
INTERNAL = re.compile(r'<(think|thinking|reasoning|system-reminder|environment_context|developer_message|system_instruction|internal_thoughts)\b[^>]*>.*?(?:</\1>|\Z)',re.S|re.I)

def clean(text):
    text = INTERNAL.sub('', text)
    text = re.sub(r'(?i)(--(?:token|password|api-key|secret)\s+)(?:"[^"\n]*"|\S+)',r'\1[마스킹]',text)
    text = PRIVATE.sub('[마스킹]',text)
    text = re.sub(r'(?im)^((?:set-)?cookie|authorization|proxy-authorization)\s*:.*',r'\1: [마스킹]',text)
    text = re.sub(r'(?im)^([ \t]*(?:export[ \t]+)?[\w.-]*(?:secret|token|password|api[_-]?key)[ \t]*=[ \t]*)(?=.+$).+$',r'\1[마스킹]',text)
    text = SECRET.sub('[마스킹]',ASSIGN.sub(r'\1[마스킹]',text))
    return text.strip()

def timestamp(value):
    if isinstance(value,(int,float)):return int(value/1000 if value>10**11 else value)
    return int(datetime.fromisoformat(value.replace('Z','+00:00')).timestamp()) if value else 0

def text_blocks(content):
    if isinstance(content,str):return content
    return '\n'.join(b['text'] for b in content or [] if isinstance(b,dict)
                     and b.get('type') in ('text','input_text','output_text') and isinstance(b.get('text'),str))

def project(kind,r,emit):
    t=r.get('timestamp') or r.get('_audit_timestamp')
    typ=r.get('type')
    if kind=='codex':
        if typ!='response_item':return
        p=r['payload']
        if p['type']=='agent_message':
            emit(t,'agent',text_blocks(p.get('content')))
            return
        if p['type'] in ('function_call','custom_tool_call'):emit(t,'tool',p.get('name'))
        if p['type']!='message' or p.get('channel') in ('analysis','internal'):return
        role=p.get('role')
        if role not in ('assistant','user'):return
        text=text_blocks(p.get('content'))
        if text.lstrip().startswith(('# AGENTS.md','<environment_context','<permissions instructions','<subagent_notification','<collaboration_mode','<turn_aborted')):return
        emit(t,role,text)
    elif kind=='ag':
        t=r.get('created_at')
        content=text_blocks(r.get('content'))
        if typ=='USER_INPUT':
            if '<USER_REQUEST>' in content:
                content=content.split('<USER_REQUEST>',1)[1].split('</USER_REQUEST>',1)[0]
            emit(t,'user',content.split('<ADDITIONAL_METADATA>',1)[0])
        elif typ=='PLANNER_RESPONSE':
            emit(t,'assistant',content)
            for call in r.get('tool_calls') or []:emit(t,'tool',call.get('name'))
    elif typ in ('user','assistant') and not (r.get('isMeta') or r.get('queueTranscriptOnly')):
        m=r.get('message') or {}
        if m.get('model')=='<synthetic>':return
        blocks=m.get('content')
        text=text_blocks(blocks)
        if typ=='user' and text.lstrip().startswith(('<local-command-','<command-name>','<task-notification>','<system-reminder>')):return
        emit(t,typ,text)
        if typ=='assistant' and isinstance(blocks,list):
            for b in blocks:
                if isinstance(b,dict) and b.get('type')=='tool_use':
                    emit(t,'tool',b.get('name'))
                    if r.get('isSidechain') and b.get('name')=='SubagentHandback':
                        reply=(b.get('input') or {}).get('message')
                        if reply!=text:emit(t,'assistant',reply)

def hermes(path,sid,emit):
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=.3)) as db:
        for t,role,content,calls in db.execute("""
          SELECT timestamp,role,content,tool_calls FROM messages
          WHERE session_id=? AND role IN ('user','assistant') ORDER BY timestamp,id
        """,(sid,)):
            if content and content.startswith('['):
                try:
                    parts=json.loads(content)
                    if isinstance(parts,list) and parts and isinstance(parts[0],dict):
                        content=text_blocks(parts)
                except ValueError:pass
            emit(t,role,content)
            if role=='assistant' and calls:
                try:
                    for c in json.loads(calls):emit(t,'tool',c.get('function',{}).get('name'))
                except (ValueError,TypeError,AttributeError):pass

def transcript(ref,previous=None):
    if not ref or not ref[1]:
        return dict(rows=[],notice='로컬 대화 본문이 없습니다. 요약 또는 연결 기록만 제공되는 세션입니다.')
    kind,path,sid,root=ref
    if not path.resolve().is_relative_to(root.resolve()) or path.is_symlink() or not path.is_file():
        raise ValueError()
    def version(p):
        try:
            st=p.stat()
            return (st.st_ino,st.st_mtime_ns,st.st_size)
        except FileNotFoundError:return ()
    rev=str((version(path),version(path.with_name(path.name+'-wal')) if kind=='hm' else ()))
    if rev==previous:return None
    rows=[]
    def emit(t,role,text):
        if not isinstance(text,str) or not text.strip():return
        if role=='tool' and not re.fullmatch(r'[\w.:-]{1,100}',text):text='도구 호출'
        text=clean(text)
        if text:rows.append(dict(time=timestamp(t),role=role,text=text))
    if kind=='hm':hermes(path,sid,emit)
    else:
        with path.open('rb') as f:
            start=0
            for i,line in enumerate(f):
                if i<start:continue
                try:
                    r=json.loads(line)
                    if kind=='codex' and i==0:
                        meta=r['payload']
                        if meta['id']!=sid:raise OSError()
                        start=int(meta.get('subagent_history_start_ordinal') or 1)
                    elif kind=='cc' and r.get('sessionId') and r['sessionId']!=sid:continue
                    else:project(kind,r,emit)
                except (TypeError,ValueError,KeyError,AttributeError,OverflowError):continue
    notice='' if any(r['role']!='tool' for r in rows) else '이 세션에 표시할 메시지 본문이 없습니다.'
    return dict(rows=rows,revision=rev,notice=notice)
