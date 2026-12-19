"""Download a verified Windows artifact from a successful main push."""
import zipfile
import hashlib, json, os, re, shutil, subprocess, tempfile
from pathlib import Path
from urllib.request import Request, urlopen, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
from version import VERSION

API = 'https://api.github.com/repos/officialkrutoi/Krutoi-BeamDesk/actions'
ACCESS = 'Для рабочих сборок нужен вход в GitHub через Git Credential Manager.'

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
    match=re.fullmatch(r'BeamDesk-(\d+\.\d+\.[1-9]\d*)',data['name'])
    if not match or data['expired']:return None
    version=match[1]
    if tuple(map(int,version.split('.'))) <= tuple(map(int,VERSION.split('.'))):return None
    if not re.fullmatch('sha256:[0-9a-f]{64}',data.get('digest') or '') or not 0<data['size_in_bytes']<=200_000_000:
        raise ValueError('Не удалось проверить сборку')
    return dict(name='update.zip',size=data['size_in_bytes'],digest=data['digest'],version=version,id=int(data['id']))

def unpack(stream,a,folder):
    folder.mkdir(parents=True,exist_ok=True)
    target=folder/('Krutoi BeamDesk '+a['version']+'.exe')
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        path=Path(temp)/target.name
        with zipfile.ZipFile(store(stream,a,Path(temp))) as z:
            if z.namelist()!=['BeamDesk.exe'] or not 0<z.infolist()[0].file_size<=200_000_000:
                raise ValueError('Неверный архив обновления')
            with z.open('BeamDesk.exe') as src,path.open('wb') as out:
                shutil.copyfileobj(src,out)
        path.replace(target)
    return target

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
        accept='application/vnd.github+json'
        with fetch('/workflows/windows.yml/runs?branch=main&event=push&status=success&per_page=1',accept) as r:
            runs=json.load(r)['workflow_runs']
        if not runs:return None
        with fetch('/runs/'+str(int(runs[0]['id']))+'/artifacts',accept) as r:
            artifacts=json.load(r)['artifacts']
        for item in artifacts:
            a=asset(item)
            if a:
                with fetch('/artifacts/'+str(a['id'])+'/zip',accept) as r:
                    return unpack(r,a,Path(os.environ['LOCALAPPDATA'])/'BeamDesk'/'Updates')
        return None
    except HTTPError as e:
        if e.code in (401,403,404):raise ValueError(ACCESS) from None
        raise
