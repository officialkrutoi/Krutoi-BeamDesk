"""Download the latest stable asset from the private development repository."""
import hashlib, json, os, re, shutil, subprocess, tempfile
from pathlib import Path
from urllib.request import Request, urlopen, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
from version import VERSION

API = 'https://api.github.com/repos/officialkrutoi/Krutoi-BeamDesk-dev/releases'
ACCESS = 'Для рабочих сборок нужен доступ к Krutoi-BeamDesk-dev и вход в GitHub через Git Credential Manager.'

class PrivateRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith('https://'):
            raise ValueError('Небезопасный адрес загрузки')
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def credential():
    git = next((str(Path(p)/'git.exe') for p in os.get_exec_path() if Path(p).is_absolute() and (Path(p)/'git.exe').is_file()),None)
    if not git:
        raise ValueError(ACCESS)
    proc = subprocess.run([git,'credential','fill'],input=b'protocol=https\nhost=github.com\n\n',
        capture_output=True,timeout=10,creationflags=subprocess.CREATE_NO_WINDOW,
        cwd=Path(git).parent,env=dict(os.environ,GIT_TERMINAL_PROMPT='0',GCM_INTERACTIVE='never'))
    for line in proc.stdout.splitlines():
        if line.startswith(b'password=') and not proc.returncode:
            return line.split(b'=',1)[1].decode()
    raise ValueError(ACCESS)

def asset(data):
    tag=data['tag_name']
    if not re.fullmatch(r'v\d+\.\d+\.[1-9]\d*',tag) or data['draft'] or data['prerelease']:
        raise ValueError('Неверная версия сборки')
    if tuple(map(int,tag[1:].split('.'))) <= tuple(map(int,VERSION.split('.'))):
        return None
    name='Krutoi BeamDesk '+tag[1:]+'.exe'
    for a in data['assets']:
        if a['name'] in (name,name.replace(' ','.')) and re.fullmatch('sha256:[0-9a-f]{64}',a.get('digest') or '') and 0<a['size']<=200_000_000:
            return dict(a,name=name)
    raise ValueError('В сборке нет EXE с контрольной суммой')

def store(stream,a,folder):
    folder.mkdir(parents=True,exist_ok=True)
    target=folder/a['name']
    digest=hashlib.sha256()
    size=0
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        path=Path(temp)/target.name
        with path.open('wb') as out:
            while chunk:=stream.read(1024*1024):
                size+=len(chunk)
                if size>a['size']:raise ValueError('Неверный размер обновления')
                digest.update(chunk)
                out.write(chunk)
        if size!=a['size'] or 'sha256:'+digest.hexdigest()!=a['digest']:
            raise ValueError('Обновление повреждено')
        path.replace(target)
    return target

def download():
    token=credential()
    def fetch(path,accept):
        req=Request(API+path,headers={'Accept':accept,'User-Agent':'Krutoi-BeamDesk'})
        req.add_unredirected_header('Authorization','Bearer '+token)
        return build_opener(PrivateRedirect).open(req,timeout=15)
    try:
        try:
            with fetch('/latest','application/vnd.github+json') as r:
                a=asset(json.load(r))
        except HTTPError as e:
            if e.code!=404:raise
            with fetch('?per_page=1','application/vnd.github+json') as r:
                if not json.load(r):return None
            raise ValueError('Пока нет готовых рабочих сборок')
        if not a:return None
        with fetch('/assets/'+str(int(a['id'])),'application/octet-stream') as r:
            return store(r,a,Path(os.environ['LOCALAPPDATA'])/'BeamDesk'/'Updates')
    except HTTPError as e:
        if e.code in (401,403,404):raise ValueError(ACCESS) from None
        raise
