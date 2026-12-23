"""Read-only workspace streams over authenticated OpenSSH sessions."""
import datetime
import json
import os
from pathlib import Path
import re
import secrets
import select
import socket
import subprocess
import tempfile
import threading
import time
import zlib

ROOT = Path.home() / 'Library/Application Support/AI Agent Monitor'
FEED = 'feed.sock'
REMOTE = 'cd "$HOME/Library/Application Support/AI Agent Monitor" && exec /usr/bin/nc -U feed.sock'
LIMIT = 32 * 1024 * 1024
MODES = ('dashboard', 'collector', 'both')
FIELDS = ('id parent source kind role environment profile model state start last end '
          'tokens calls cacheRead cacheWrite reasoning apiCalls estimate reported stepCount').split()


def settings(raw):
    name = raw['name'].strip()
    host = raw['host'].strip()
    port = int(raw.get('port') or 0)
    if not 0 <= port <= 65535 or not 1 <= len(name) <= 40:
        raise ValueError
    if not re.fullmatch(r'(?:[a-zA-Z0-9_][\w.-]*@)?[a-zA-Z0-9][a-zA-Z0-9_.-]{0,252}', host, re.ASCII):
        raise ValueError
    return dict(name=name, host=host, port=port)


def command(cfg):
    args = ['/usr/bin/ssh', '-T', '-a', '-x', '-oBatchMode=yes', '-oStrictHostKeyChecking=yes',
            '-oClearAllForwardings=yes', '-oConnectTimeout=12', '-oServerAliveInterval=5',
            '-oServerAliveCountMax=2', '-oPermitLocalCommand=no', '-oRemoteCommand=none']
    if cfg['port']:
        args.extend(['-p', str(cfg['port'])])
    return args + ['--', cfg['host'], REMOTE]


def export(snapshot, history):
    # Never serialize titles, descriptions, paths, commands or transcript text.
    payload = json.loads(snapshot)
    agents, files = [], {}
    for index, a in enumerate(payload['agents']):
        files[a['file']] = str(index)
        agents.append(dict(source=a['source'], name=a['name'], file=str(index), valid=a['valid']))
    rows = []
    for n in payload['nodes']:
        record = {k:n[k] for k in FIELDS if k in n}
        record['definitionFile'] = files.get(n.get('definitionFile'))
        record['times'] = [int(t) for events in history.get(n['id'], {}).values() for t,_ in events]
        rows.append(record)
    return dict(nodes=rows, agents=agents, errors=payload['errors'])


def unpack(payload, key):
    history = {}
    now = time.time()
    for a in payload['agents']:
        a.update(file=key+'/'+a['file'], description='', workspace=key)
    for n in payload['nodes']:
        sid = n['id']
        if not re.fullmatch(r'[\w .:@/+~-]{1,512}', sid):
            raise ValueError
        n['id'] = key+':'+sid
        if n.get('parent'):
            n['parent'] = key+':'+n['parent']
        if n.get('definitionFile'):
            n['definitionFile'] = key+'/'+n['definitionFile']
        by_day = history[n['id']] = {}
        recent = {}
        for stamp in n.pop('times'):
            day = datetime.date.fromtimestamp(stamp).isoformat()
            by_day.setdefault(day, []).append((stamp, '원격 활동'))
            if stamp > now-60:
                recent[stamp] = recent.get(stamp,0)+1
        n.update(workspace=key, original=sid, project='', branch='', files=[], tools={},
                 days={d:len(events) for d,events in by_day.items()}, recent=recent,
                 title=(n.get('role') or n['source'])+' · '+sid[-6:],
                 log=sorted((row for rows in by_day.values() for row in rows),reverse=True)[:40])
    return payload, history


class Feed:
    def __init__(self, root, read):
        self.read = read
        self.path = root / FEED
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(1)
        # Darwin limits sockaddr_un.sun_path to 104 bytes. Resolve a private,
        # short-lived directory alias without changing the process working directory.
        with tempfile.TemporaryDirectory(dir='/tmp') as temp:
            alias = Path(temp)/'root'
            alias.symlink_to(root.resolve(), target_is_directory=True)
            addr = str(alias / FEED)
            if self.path.is_socket():
                try:
                    self.sock.connect(addr)
                except ConnectionRefusedError:
                    self.path.unlink()
                else:
                    self.sock.close()
                    raise ValueError('Collector already active')
            self.sock.bind(addr)
        self.path.chmod(0o600)
        self.sock.listen(6)
        self.closed = False
        self.clients = set()
        threading.Thread(target=self.run, daemon=True).start()

    def close(self):
        self.closed = True
        self.sock.close()
        self.path.unlink(missing_ok=True)
        for conn in self.clients.copy():
            conn.close()

    def run(self):
        while not self.closed:
            try:
                conn,_ = self.sock.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            if self.closed or len(self.clients)>=12:
                conn.close()
                continue
            self.clients.add(conn)
            threading.Thread(target=self.stream, args=(conn,), daemon=True).start()

    def stream(self, conn):
        last = None
        try:
            conn.settimeout(6)
            while not self.closed:
                snap, history = self.read()
                if snap:
                    if time.time()-json.loads(snap)['at'] > 15:
                        return
                    payload = export(snap, history)
                    block = b'' if last == payload else zlib.compress(json.dumps(payload).encode(), 3)
                    conn.sendall(len(block).to_bytes(4,'big') + block)
                    last = payload
                time.sleep(1)
        except (OSError, ValueError, KeyError):
            pass
        finally:
            self.clients.discard(conn)
            conn.close()


def receive(pipe, size, deadline):
    buf = bytearray()
    while len(buf)<size:
        if not select.select([pipe], [], [], max(0,deadline-time.monotonic()))[0]:
            raise TimeoutError
        chunk = os.read(pipe.fileno(), min(65536, size-len(buf)))
        if not chunk:
            raise EOFError
        buf.extend(chunk)
    return buf


class Link:
    def __init__(self, cfg):
        self.cfg = cfg
        self.stop = threading.Event()
        self.proc = None
        self.frame = None
        self.status = 'connecting'
        self.last = 0
        threading.Thread(target=self.run, daemon=True).start()

    def close(self):
        self.stop.set()
        if self.proc:
            self.proc.terminate()

    def run(self):
        retry = 2
        while not self.stop.is_set():
            try:
                with subprocess.Popen(command(self.cfg), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL) as proc:
                    self.proc = proc
                    try:
                        deadline = time.monotonic()+35
                        while not self.stop.is_set():
                            size = int.from_bytes(receive(proc.stdout,4,deadline),'big')
                            if size>LIMIT or not size and not self.frame:
                                raise ValueError
                            if size:
                                block = receive(proc.stdout,size,deadline)
                                decoder = zlib.decompressobj()
                                body = decoder.decompress(block,LIMIT)
                                if not decoder.eof:
                                    raise ValueError
                                self.frame = unpack(json.loads(body), self.cfg['id'])
                            self.last = int(time.time())
                            self.status = 'online'
                            retry = 2
                            deadline = time.monotonic()+10
                    finally:
                        proc.terminate()
                        try:
                            proc.wait(2)
                        except subprocess.TimeoutExpired:
                            proc.kill()
            except (OSError, EOFError, ValueError, KeyError, TypeError, OverflowError, zlib.error, AttributeError):
                self.status = 'offline'
            finally:
                self.proc = None
            self.stop.wait(retry)
            retry = min(30,retry*2)


class Manager:
    def __init__(self, read, root=ROOT):
        self.lock = threading.RLock()
        self.read = read
        self.root = root
        self.file = root/'workspaces.json'
        self.links = {}
        self.feed = None
        self.mode = 'dashboard'
        self.entries = []
        self.warning = ''
        self.selection = 'local'
        if self.file.exists():
            try:
                config = json.loads(self.file.read_text())
                self.entries = [dict(settings(c),id=c['id']) for c in config['entries']]
                if any(not re.fullmatch('[a-f0-9]{16}', c['id']) for c in self.entries):
                    self.entries = []
                    raise ValueError
                self.selection = config.get('selection','local')
                self.apply(config['mode'])
            except (KeyError, TypeError, ValueError, OSError, AttributeError):
                self.warning = '설정 또는 Collector 소켓 확인 필요'

    def apply(self, mode):
        if mode not in MODES:
            raise ValueError
        if mode!='dashboard' and not self.feed:
            self.feed = Feed(self.root,self.read)
        elif mode=='dashboard' and self.feed:
            self.feed.close()
            self.feed = None
        self.mode = mode
        desired = {c['id']:c for c in self.entries} if mode!='collector' else {}
        for key in list(self.links):
            if self.links[key].cfg != desired.get(key):
                self.links.pop(key).close()
        for key,c in desired.items():
            if key not in self.links:
                self.links[key] = Link(c)

    def update(self, req):
        with self.lock:
            action = req['action']
            key = req.get('id')
            entries = self.entries.copy()
            mode = self.mode
            selection = self.selection
            if action=='mode':
                mode = req['mode']
            elif action=='select':
                if key not in ['local','all'] and key not in self.links:
                    raise ValueError
                selection = key
            elif action=='retry':
                self.links.pop(key).close()
                self.apply(mode)
                return
            elif action in ('save','delete'):
                if key:
                    entries.remove(next(c for c in entries if c['id']==key))
                if action=='save':
                    cfg = settings(req)
                    if len(entries)>=24 or cfg['name'] in ('로컬','전체') or any(
                        e['name']==cfg['name'] or (e['host'],e['port'])==(cfg['host'],cfg['port']) for e in entries):
                        raise ValueError
                    entries.append(dict(cfg,id=key or secrets.token_hex(8)))
                elif not key:
                    raise ValueError
            else:
                raise ValueError
            if selection not in ['local','all'] and not any(c['id']==selection for c in entries):
                selection = 'local'
            self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
            tmp = self.file.with_suffix('.'+secrets.token_hex(6))
            with tmp.open('x') as f:
                tmp.chmod(0o600)
                json.dump(dict(mode=mode,entries=entries,selection=selection),f)
            old, old_mode = self.entries, self.mode
            try:
                self.entries = entries
                self.apply(mode)
                tmp.replace(self.file)
                self.selection = selection
                self.warning = ''
            except Exception:
                self.entries = old
                self.apply(old_mode)
                raise
            finally:
                tmp.unlink(missing_ok=True)

    def data(self):
        with self.lock:
            snap,_ = self.read()
            result = json.loads(snap)
            result.update(mode=self.mode,selection=self.selection,warning=self.warning,workspaces=[],clients=len(self.feed.clients) if self.feed else 0)
            if self.mode=='collector':
                result.update(nodes=[],agents=[])
            for link in self.links.values():
                result['workspaces'].append(dict(link.cfg,status=link.status,last=link.last))
                if not link.frame:
                    continue
                frame,_ = link.frame
                for node in frame['nodes']:
                    result['nodes'].append(node if link.status=='online' else dict(node,state='offline',recent={}))
                result['agents'].extend(frame['agents'])
            return result

    def activity(self,day):
        with self.lock:
            if self.mode=='collector':
                return {}
            rows = {k:v.get(day,[])[:] for k,v in self.read()[1].items()}
            for link in self.links.values():
                if link.frame:
                    rows.update({k:v.get(day,[]) for k,v in link.frame[1].items()})
            return rows
