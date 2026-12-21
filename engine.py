from pathlib import Path
import os, json, zipfile, re, hashlib, shutil, tempfile, tomllib, subprocess, time, ctypes
from contextlib import contextmanager, ExitStack, nullcontext
from modpack import PART, PART_LIMIT, publish, open_archive

CAR = 'BeamDesk_Start.zip'
MAN = 'beamdesk.json'
APP = Path(os.environ['APPDATA'])
LAUNCH = APP/'BeamMP-Launcher'
def running(name):
    k=ctypes.WinDLL('kernel32')
    k.OpenProcess.restype=ctypes.c_void_p
    ids=(ctypes.c_ulong*8192)()
    size=ctypes.c_ulong()
    ctypes.WinDLL('psapi').EnumProcesses(ids,ctypes.sizeof(ids),ctypes.byref(size))
    for pid in ids[:size.value//4]:
        h=ctypes.c_void_p(k.OpenProcess(4096,False,pid))
        if h:
            try:
                buf=ctypes.create_unicode_buffer(32768)
                if k.QueryFullProcessImageNameW(h,0,buf,ctypes.byref(ctypes.c_ulong(len(buf)))) and buf.value.lower().endswith('\\'+name.lower()):
                    return Path(buf.value).parent
            finally: k.CloseHandle(h)

def cache(launcher):
    cfg=launcher/'Launcher.cfg'
    if not cfg.is_file(): raise ValueError('Укажите папку с Launcher.cfg')
    return (launcher/json.loads(cfg.read_text('utf-8-sig'))['CachingDirectory']).resolve()

def config(s):
    f=s/'ServerConfig.toml'
    data=tomllib.loads(f.read_text('utf-8-sig'))['General']
    return f,data,s/data.get('ResourceFolder','Resources')/'Client'

def mods(folder):
    if not folder.is_dir(): raise ValueError('Нет папки '+str(folder))
    return sorted(p for p in folder.glob('*.zip') if p.is_file())

def digest(f):
    with f.open('rb') as src: return hashlib.file_digest(src,'sha256').hexdigest()

@contextmanager
def stage(dest,replace=False):
    with tempfile.NamedTemporaryFile(dir=dest.parent,delete=False,suffix='.part') as f: tmp=Path(f.name)
    try:
        yield tmp
        if replace: tmp.replace(dest)
        else: tmp.rename(dest)
    finally: tmp.unlink(missing_ok=True)

def validate(name):
    if not isinstance(name,str) or not re.fullmatch(r'[^<>:"/\\|?*\x00-\x1f]+\.[zZ][iI][pP]',name) or Path(name).is_reserved():
        raise ValueError('Недопустимое имя ZIP')
    return name


def export(folder,out,log,_cap=PART_LIMIT):
    files=mods(folder)
    if not files or out.parent.resolve()==folder.resolve(): raise ValueError('Выберите папку вне Client и проверьте наличие модов')
    if not 1 <= _cap <= PART_LIMIT: raise ValueError('Неверный размер части')
    if PART.fullmatch(out.name): raise ValueError('Выберите имя без суффикса части архива')
    from storage import space
    space((out.parent,sum(f.stat().st_size+2048 for f in files)))
    manifest={}
    with tempfile.TemporaryDirectory(dir=out.parent,prefix='beamdesk-export-') as tmp:
        tmp=Path(tmp)/'bundle.zip'
        with zipfile.ZipFile(tmp,'x') as z:
            seen=set()
            for f in files:
                name=validate(f.name)
                if name.casefold() in seen: raise ValueError('Повторяющееся имя мода '+name)
                seen.add(name.casefold())
                log('Упаковка  ·  '+name)
                h=hashlib.sha256()
                with f.open('rb') as src,z.open(name,'w',force_zip64=True) as dst:
                    while chunk:=src.read(2**20):
                        h.update(chunk)
                        dst.write(chunk)
                manifest[name]=h.hexdigest()
            z.writestr(MAN,json.dumps(manifest))
        outputs=publish(tmp,out,_cap,log)
    log(f'Готово  ·  {len(files)} модов  ·  {len(outputs)} ZIP  ·  {outputs[0].parent}')
    if len(outputs)>1: log('Перешлите все части. Для установки достаточно выбрать любую из них.')
    return outputs

def archive_items(source,target,log,stack):
    is_dir=source.is_dir()
    if is_dir:
        paths=mods(source)
        manifest=source/MAN
        if manifest.exists() and manifest.stat().st_size>2000000: raise ValueError('Слишком большой список')
        items=json.loads(manifest.read_text('utf-8-sig')) if manifest.exists() else {p.name:None for p in paths}
        def read(n): return (source/n).open('rb')
    else:
        archive=stack.enter_context(open_archive(source,target,log))
        z=stack.enter_context(zipfile.ZipFile(archive))
        members=z.namelist()
        if MAN not in members:
            if PART.fullmatch(source.name) or not members or all(n.lower().endswith('.zip') for n in members):
                raise ValueError('Ожидался мод или комплект BeamDesk: '+source.name)
            if z.testzip() is not None: raise ValueError('Повреждён ZIP: '+source.name)
            yield validate(source.name),digest(source),source.stat().st_size,lambda:source.open("rb")
            return
        if len(set(s.casefold() for s in members))!=len(members): raise ValueError('Повторяющиеся имена в архиве')
        if z.getinfo(MAN).file_size>2000000: raise ValueError('Слишком большой список')
        items=json.loads(z.read(MAN))
        read=z.open
    if not isinstance(items,dict) or not items: raise ValueError('Нет модов ZIP')
    if not is_dir and set(members)!=set(items)|{MAN}: raise ValueError('Содержимое архива не совпадает со списком модов')
    for name,h in items.items():
        validate(name)
        if is_dir:
            file=source/name
            if file.resolve().parent!=source.resolve(): raise ValueError('Файл находится вне папки модов: '+name)
            if h is None: h=digest(file)
        if not isinstance(h,str) or not re.fullmatch('[a-f0-9]{64}',h): raise ValueError('Некорректный SHA-256')
        size=file.stat().st_size if is_dir else z.getinfo(name).file_size
        yield name,h,size,lambda n=name:read(n)


def unique_sources(paths):
    result={}
    for path in paths:
        path=Path(path).resolve()
        match=PART.fullmatch(path.name)
        key=(path.parent,match['base'].casefold(),match['fingerprint'].lower(),match['n']) if match else path
        result.setdefault(key,path)
    return list(result.values())


def sync(source,target,install,log,*,on_ready=None):
    from storage import space
    sources=unique_sources(source if isinstance(source,(list,tuple)) else [source])
    if not sources:raise ValueError('Выберите ZIP')
    with ExitStack() as stack:
        ok=missing=0
        pending=[]
        damaged={}
        seen={}
        manifest={}
        for path in sources:
            log('Проверка  ·  '+path.name)
            for name,h,size,read in archive_items(path,target,log,stack):
                key=name.casefold()
                if key in seen and seen[key]!=(name,h):
                    raise ValueError('В наборе разные версии одного мода: '+name)
                duplicate=key in seen
                seen[key]=(name,h)
                manifest[name]=h
                if len(manifest)>1500 or len(name)>240:raise ValueError('Слишком много модов или длинное имя: '+name)
                dest=target/(Path(name).stem+'-'+h[:8]+Path(name).suffix)
                if dest.resolve().parent!=target.resolve(): raise ValueError('Недопустимый путь назначения: '+name)
                existing=None if duplicate or not dest.is_file() else digest(dest)
                current=duplicate or existing==h
                if current and not duplicate:ok+=1
                if not current:
                    if not install:
                        missing+=1
                        log('Требуется  ·  '+dest.name)
                    elif dest.exists():
                        if dest.is_symlink() or existing is None or existing[:8]==h[:8]:
                            raise ValueError('Этот файл занят другим содержимым: '+dest.name)
                        damaged[dest]=existing
                pending.append((name,h,dest,size,current,read,duplicate))
        added=0
        if install:
            space((target,sum(size for _,_,_,size,current,read,duplicate in pending if not current)))
            target.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryDirectory(dir=target,prefix='beamdesk-install-') as tmp:
                ready=[]
                for name,h,dest,size,current,read,duplicate in pending:
                    raw=Path(tmp)/dest.name
                    verify=hashlib.sha256()
                    with read() as src:
                        remain=size
                        with (raw.open('xb') if not current else nullcontext(None)) as dst:
                            while chunk:=src.read(2**20):
                                remain-=len(chunk)
                                if remain<0: raise ValueError('Размер мода изменился: '+name)
                                verify.update(chunk)
                                if dst: dst.write(chunk)
                    if remain or verify.hexdigest()!=h or (not duplicate and not zipfile.is_zipfile(dest if current else raw)):
                        raise ValueError('Повреждён мод '+name)
                    if not current: ready.append((raw,dest))
                published=[]
                backups={}
                try:
                    for raw,dest in ready:
                        if dest in damaged:
                            # Never overwrite the bytes of a ZIP hard-linked to a running game.
                            if digest(dest)!=damaged[dest]:
                                raise ValueError('Кэш изменился во время установки: '+dest.name)
                            backup=target/('damaged-'+str(time.time_ns())+'-'+damaged[dest][:16]+'.bak')
                            dest.rename(backup)
                            backups[dest]=backup
                        raw.rename(dest)
                        published.append(dest)
                    if on_ready:on_ready(manifest)
                except Exception:
                    for dest in reversed(published):dest.unlink(missing_ok=True)
                    for dest,backup in backups.items():backup.rename(dest)
                    raise
                for dest,backup in backups.items():
                    log(f'Восстановлен {dest.name}  ·  Старая копия: {backup.name}')
                added=len(published)
        log(f'Совпало {ok}  ·  Установлено {added}  ·  Требуется {missing}')
        return ok,added,missing

def catalog(game,folder,log):
    labels={}
    for f in (game/'locales/translations/en-US').glob('*.json'):
        try: labels.update(json.loads(f.read_text('utf-8-sig')))
        except ValueError: pass
    result={'levels':{},'vehicles':{}}
    for kind in ['levels','vehicles','mods']:
        files=mods(folder if kind=='mods' else game/'content'/kind)
        for f in files:
            try:
                with zipfile.ZipFile(f) as z:
                    for n in z.namelist():
                        m=re.fullmatch(r'(vehicles|levels)/([^/]+)/info.json',n,re.I)
                        if not m or z.getinfo(n).file_size>2000000: continue
                        k,id=m[1].lower(),m[2]
                        if id.lower()=='common': continue
                        raw=z.read(n).decode('utf-8-sig','replace')
                        def field(key):
                            match=re.search('"'+key+r'"\s*:\s*"([^"]+)"',raw)
                            val=match[1] if match else ''
                            return labels.get(val,val)
                        title=field('title') if k=='levels' else (field('Brand')+' '+field('Name')).strip()
                        if not title or title.startswith(('levels.','ui.')): title=id.replace('_',' ').title()
                        key=('Мод' if kind=='mods' else 'Игра')+'   /   '+title+'   ·   '+id
                        result[k][key]=('/'+n if k=='levels' else id)
            except (OSError,zipfile.BadZipFile,RuntimeError) as e: log(f'{f.name}  ·  {e}')
    return result

LUA="""local M = {}
local delay
function M.onWorldReadyState(state)
  if state == 2 and MPCoreNetwork and MPCoreNetwork.isMPSession() then delay = 2 end
end
function M.onClientEndMission()
  delay = nil
  extensions.unload('beamdesk')
end
function M.onUpdate(dt)
  if not delay then return end
  delay = delay - dt
  if delay > 0 then return end
  delay = nil
  if MPCoreNetwork and MPCoreNetwork.isMPSession() and not be:getPlayerVehicle(0) then
    core_vehicles.spawnNewVehicle(MODEL, {})
  end
end
return M
"""
def stopped():
    if running('BeamMP-Server.exe'): raise ValueError('Сначала остановите сервер командой exit в его консоли.')

def config_update(s,level,players,cars):
    f,data,folder=config(s)
    if not 1<=players<=255 or not 1<=cars<=255: raise ValueError('Допустимые значения от 1 до 255')
    raw=f.read_bytes()
    txt=raw.decode('utf-8-sig')
    a=re.search(r'(?m)^\[General\][^\n]*\n',txt).end()
    b=txt.find('\n[',a)
    if b<0:b=len(txt)
    section=txt[a:b]
    changes=dict(Map=level,MaxPlayers=players,MaxCars=cars)
    for k,v in changes.items():
        section,count=re.subn(r'(?m)^([ \t]*'+k+r'[ \t]*=[ \t]*)(?:"[^"\r\n]*"|\d+)',lambda m:m[1]+json.dumps(v,ensure_ascii=False),section)
        if count!=1: raise ValueError('Проверьте параметр '+k)
    txt=txt[:a]+section+txt[b:]
    if tomllib.loads(txt)['General']!=dict(data,**changes): raise ValueError('Проверка TOML не пройдена')
    mod=folder/CAR
    if mod.exists():
        with zipfile.ZipFile(mod) as z:
            if z.comment!=b'BeamDesk': raise ValueError('Имя '+CAR+' занято')
    return f,raw,txt,mod

def apply(s,level,car,players,cars,pc="",personal=None):
    stopped()
    f,raw,txt,mod=config_update(s,level,players,cars)
    if car and not re.fullmatch(r'[\w .-]+',car): raise ValueError('Недопустимый ID машины')
    if car in ('.','..'):raise ValueError('Недопустимый ID')
    if pc and (not pc.lower().startswith('/vehicles/'+car.lower()+'/') or not pc.lower().endswith('.pc') or '..' in pc.split('/')):
        raise ValueError('Некорректный конфиг')
    if personal is not None:
        pc='/vehicles/'+car+'/beamdesk_start.pc'
    options='{config='+json.dumps(pc,ensure_ascii=False)+'}' if pc else '{}'
    backup=s/'BeamDesk-backups'/str(time.time_ns())
    backup.mkdir(parents=True)
    shutil.copy2(f,backup/f.name)
    if mod.exists(): shutil.copy2(mod,backup/CAR)
    with stage(f,True) as tmp:
        tmp.write_bytes((b'\xef\xbb\xbf' if raw.startswith(b'\xef\xbb\xbf') else b'')+txt.encode())
        if car:
            with stage(mod,True) as dest,zipfile.ZipFile(dest,'w') as z:
                z.comment=b'BeamDesk'
                z.writestr('scripts/beamdesk/modScript.lua',"extensions.load('beamdesk')\nsetExtensionUnloadMode('beamdesk', 'manual')")
                z.writestr('lua/ge/extensions/beamdesk.lua',LUA.replace('MODEL, {}',json.dumps(car,ensure_ascii=False)+', '+options))
                z.writestr('model.txt',car)
                z.writestr('choice.json',json.dumps(dict(pc=pc,personal=personal[0] if personal else None)))
                if personal:z.writestr(pc[1:],personal[1])
        elif mod.exists(): mod.unlink()
    return backup
