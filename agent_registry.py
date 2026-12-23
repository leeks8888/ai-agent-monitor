"""Read local agent metadata without sending instructions or credentials to the UI."""
import json
import stat
from pathlib import Path
from urllib.parse import urlsplit, unquote


def markdown_agent(file, fallback=''):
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
        name=fields.get('name','').strip().strip(chr(34)+chr(39)) or fallback
        desc=fields.get('description','').strip().strip(chr(34)+chr(39))
        return dict(name=name or file.stem,file=file.name,
                   description=desc[:240],valid=bool(name and desc))
    except (OSError,ValueError):
        return dict(name=file.stem,file=file.name,
                   description='설정 헤더를 읽을 수 없습니다.',valid=False)


def display_path(path):
    try:return '~/'+str(path.relative_to(Path.home()))
    except ValueError:return str(path)


def hermes_profiles(home):
    for folder in [home,*sorted((home/'profiles').glob('*'))]:
        if not folder.is_dir() or folder.is_symlink() or (folder!=home and folder.name.startswith('.')):continue
        config=next((p for p in (folder/'profile.yaml',folder/'config.yaml',folder/'state.db')
                     if p.is_file() and not p.is_symlink()),None)
        if not config:continue
        default=folder==home
        yield dict(source='Hermes',name='default' if default else folder.name,
                   category='기본 프로필' if default else '프로필',file=display_path(config),
                   description='이 프로필의 메인 세션과 Subagent 실행 이력을 함께 표시합니다.',valid=True)


def folder_path(uri):
    parsed=urlsplit(uri)
    if parsed.scheme=='file' and not parsed.netloc and parsed.path.startswith('/'):
        return Path(unquote(parsed.path))


def workspaces(config):
    roots=set()
    for file in (config/'projects').glob('*.json'):
        if file.is_symlink() or not file.is_file():continue
        try:
            project=json.loads(file.read_text(encoding='utf8'))
            for item in project['projectResources']['resources']:
                root=folder_path(item.get('folderUri',''))
                if root:roots.add(root)
        except (OSError,ValueError,KeyError,TypeError,AttributeError):continue
    return sorted(roots)


def document_project(root):
    # Reject unrelated URLs before any filesystem lookup (including resolve).
    documents=Path.home()/'Documents'
    try:
        relative=root.relative_to(documents)
        if '..' in relative.parts:return False
        current=documents
        for part in ('',*relative.parts,'.agents','agents'):
            current=current/part
            if not stat.S_ISDIR(current.lstat().st_mode):return False
        return True
    except (ValueError,OSError):
        return False


def antigravity_agents(config):
    locations=[(config/'agents','사용자 정의',None)]
    for folder in sorted((config/'plugins').glob('*/agents')):
        if not folder.parent.is_symlink():locations.append((folder,'플러그인 · '+folder.parent.name,None))
    for root in workspaces(config):
        if document_project(root):
            locations.append((root/'.agents/agents','프로젝트 · '+root.name,root))
    for folder,category,root in locations:
        if folder.is_symlink():continue
        # Do not let a wildcard descend into a linked agent directory.
        children=sorted(folder.glob('*'))
        files=[f for f in children if f.suffix=='.md']
        files.extend(f/'agent.md' for f in children if not f.is_symlink() and f.is_dir())
        for file in sorted(files):
            if file.is_symlink() or file.parent.is_symlink() or not file.is_file():continue
            name=file.parent.name if file.parent!=folder else file.stem
            agent=markdown_agent(file,name)
            agent.update(source='Antigravity',category=category,file=display_path(file))
            if root:agent['_workspace']=root
            yield agent


def bind_agents(agents,nodes):
    # Match project-specific definitions before global ones. Never guess between duplicates.
    by_name={}
    for a in agents:
        if a['source']=='Antigravity' and a['valid']:
            by_name.setdefault(a['name'],[]).append(a)
    for n in nodes.values():
        if n['source']!='Antigravity':continue
        paths=n.pop('_workspaces',())
        if not n['role']:continue
        candidates=by_name.get(n['role'],[])
        matches=[a for a in candidates if '_workspace' in a and a['_workspace'] in paths]
        if not matches:matches=[a for a in candidates if '_workspace' not in a]
        if len(matches)==1:n['definitionFile']=matches[0]['file']
    for a in agents:a.pop('_workspace',None)
