from engine import *
from dataclasses import dataclass,field
from functools import lru_cache
from io import BytesIO
from PIL import Image,ImageOps

USER=Path(os.environ['LOCALAPPDATA'])/'BeamNG/BeamNG.drive/current'
@dataclass
class Item:
    name:str
    key:str
    group:str
    pic:tuple=None
    needs:set=field(default_factory=set)
    configs:list=field(default_factory=list)
    note:str=''
    personal:Path=None
    source:Path=None
    active:bool=False
    enabled:bool=True

def meta(z,n):
    if not n or z.getinfo(n).file_size>3000000:return {}
    raw=z.read(n).decode('utf-8-sig','replace')
    try:
        d=json.loads(raw)
        return d if isinstance(d,dict) else {}
    except ValueError:return dict(re.findall(r'"([^"]+)"\s*:\s*"([^"]*)"',raw))

@lru_cache(10)
def archive(f,mtime):
    # Store only central directory metadata, without locking ZIPs between reads.
    with zipfile.ZipFile(f) as z:return z.NameToInfo

def thumbnail(pic,size):
    f,n=pic
    if n:
        info=archive(f,f.stat().st_mtime_ns)[n]
        if info.file_size>32000000:raise ValueError()
        with f.open('rb') as stream:
            stream.seek(info.header_offset)
            header=stream.read(30)
            stream.seek(int.from_bytes(header[26:28],'little')+int.from_bytes(header[28:30],'little'),1)
            with zipfile.ZipExtFile(stream,'r',info) as entry:data=entry.read(32000001)
    else:data=f.read_bytes()
    with Image.open(BytesIO(data)) as im:
        if im.width*im.height>40000000:raise ValueError()
        im.draft('RGB',size)
        return ImageOps.fit(im.convert('RGB'),size,Image.Resampling.LANCZOS)
    
def library(game,folder,user,log,extra=(),client=None):
    labels={}
    for lang in ['en-US','ru_RU']:
        for f in (game/'locales/translations'/lang).glob('*.json'):
            try: labels.update(json.loads(f.read_text('utf-8-sig')))
            except ValueError: pass
    def tr(val,alt):
        t=str(val or '')
        return labels.get(t,alt if not t or t.startswith(('levels.','vehiclesData.','ui.')) else t)
    local=user/'mods'
    try:db={v['filename'].lower():v.get('active') for v in json.loads((local/'db.json').read_text('utf-8-sig'))['mods'].values() if 'filename' in v}
    except (OSError,ValueError,KeyError):db={}
    parked=folder.parent/'BeamDesk-disabled'
    sources={}
    for directory in [local,local/'repo',parked,folder]:
        if directory.is_dir():
            for f in mods(directory):
                if f.name.lower() not in ('beammp.zip',CAR.lower()):
                    sources.setdefault(f.name.lower(),{})[directory]=f
    for f in extra:
        sources.setdefault(f.name.lower(),{f.parent:f})
    if client:
        for name,f in client.items():
            sources[name.lower()]={folder:f}
    repo=[]; maps=[]; vehicles={}; configs=[]
    packs=[(f,None) for k in ('levels','vehicles') for f in mods(game/'content'/k)]
    for key,paths in sources.items():
        f=list(paths.values())[-1]
        on=folder in paths
        loc=local in paths or local/'repo' in paths
        note=('Репозиторий' if local/'repo' in paths else 'Локально')+(' • включён' if db.get(key) else ' • выключен') if loc else 'Только сервер'
        if loc and on and list(paths.values())[0].stat().st_size!=f.stat().st_size:note+=' • другая версия на сервере'
        mod=Item(f.stem,key,'На сервере' if on else ('Отключены на сервере' if parked in paths else ('Из BeamNG.drive' if loc else 'С диска')),source=f,active=on,note=note)
        repo.append(mod)
        packs.append((f,mod))
    for f,mod in packs:
        need={mod.key} if mod else set()
        group='Игра' if not mod else ('На сервере' if mod.active else 'Локальные моды')
        try:
            with zipfile.ZipFile(f) as z:
                names={n.lower():n for n in z.namelist() if n.count('/')<=3}
                def picture(*keys):
                    return next(((f,names[k.lower()]) for k in keys if k.lower() in names),None)
                if mod:
                    mi=next((v for k,v in names.items() if k.startswith('mod_info/') and k.endswith('/info.json')),None)
                    info=meta(z,mi)
                    mod.name=str(info.get('title') or f.stem)
                    mod.pic=next(((f,v) for k,v in names.items() if re.match(r'mod_info/[^/]+/icon\.(png|jpg|jpeg|webp)$',k)),None)
                    mod.note+='  ·  '+str(round(f.stat().st_size/1048576,1))+' МБ'
                    mod.desc=str(info.get('tag_line') or f.name)
                for k,n in names.items():
                    m=re.fullmatch(r'(vehicles|levels)/([^/]+)/info.json',n,re.I)
                    if not m or m[2].lower()=='common':continue
                    kind,id=m.groups(); base=k[:-9]; info=meta(z,n)
                    if kind.lower()=='levels':
                        previews=info.get('previews') or []
                        keys=[base+str(p).lstrip('/') for p in previews] if isinstance(previews,list) else []
                        keys+=sorted([v for v in names if v.startswith(base) and 'preview' in v and v.endswith(('.jpg','.png','.webp'))],key=lambda v:'spawn' in v)
                        keys+=[v for v in names if v.startswith(base+'quickrace/') and v.endswith('.jpg')]
                        item=Item(tr(info.get('title'),id.replace('_',' ').title()),'/'+n,group,picture(*keys),need)
                        item.source=f
                        maps.append(item)
                        if mod:mod.is_map=True
                    else:
                        title=(tr(info.get('Brand'),'')+' '+tr(info.get('Name'),id)).strip()
                        pc=str(info.get('default_pc') or '').removesuffix('.pc')
                        keys=[base+x+ext for x in ('default',pc,id) for ext in ('.jpg','.png','.webp')]
                        keys+=[v for v in names if v.startswith(base) and v.endswith('.jpg') and v.count('/')==2]
                        item=Item(title,id,group,picture(*keys),need,note=str(info.get('Type','')))
                        item.source=f
                        vehicles[id.lower()]=item
                    if mod and not mod.pic:mod.pic=item.pic
                for k,n in names.items():
                    if not re.fullmatch('vehicles/[^/]+/[^/]+[.]pc',k):continue
                    _,id,file=n.split('/')
                    stem=n[:-3]
                    d=meta(z,names.get(k.rsplit('/',1)[0]+'/info_'+file[:-3].lower()+'.json'))
                    configs.append((id,Item(tr(d.get('Configuration'),file[:-3]),'/'+n,group,picture(stem+'.jpg',stem+'.png',stem+'.webp'),need,source=f)))
        except Exception as e:
            log(f'{f.name}  ·  {e}')
            if mod:mod.enabled=False
    for p in (user/'vehicles').glob('*/*.pc'):
        image=next(((v,None) for v in [p.with_suffix('.jpg'),p.with_suffix('.png'),p.with_suffix('.webp')] if v.exists()),None)
        configs.append((p.parent.name,Item(p.stem,'/'+p.relative_to(user).as_posix(),'Мои конфиги',image,personal=p)))
    for id,c in configs:
        v=vehicles.get(id.lower())
        if not v:
            if not c.personal:continue
            v=vehicles[id.lower()]=Item(id,id,'Нет модели',c.pic,enabled=False)
        c.needs=c.needs|v.needs
        c.enabled=v.enabled
        c.pic=c.pic or v.pic
        c.model=v
        v.configs.append(c)
    return dict(maps=maps,cars=list(vehicles.values()),repo=repo,mine=[c for _,c in configs if c.personal])

def plan_changes(folder,repo,wanted):
    parked=folder.parent/'BeamDesk-disabled'
    ops=[]
    for item in repo:
        if item.active==(item.key in wanted):continue
        src=item.source
        dst=(parked if item.active else folder)/validate(src.name)
        if dst.exists() or not src.exists() or not item.enabled:raise ValueError('Конфликт файлов. Обновите каталог • '+src.name)
        if not item.active and not zipfile.is_zipfile(src):raise ValueError(src.name)
        ops.append((src,dst))
    from storage import space
    space((folder,sum(src.stat().st_size for src,dst in ops if src.parent not in (folder,parked))))
    return ops

def changes(folder,repo,wanted,log):
    stopped()
    ops=plan_changes(folder,repo,wanted)
    parked=folder.parent/'BeamDesk-disabled'
    parked.mkdir(exist_ok=True)
    done=[]
    try:
        for src,dst in ops:
            log('Сервер  ·  '+src.name)
            if src.parent in (folder,parked):
                src.rename(dst)
                done.append((dst,src))
            else:
                with stage(dst) as tmp:shutil.copyfile(src,tmp)
                done.append((dst,None))
    except Exception:
        for dst,src in reversed(done):
            if src:dst.rename(src)
            else:dst.unlink()
        raise
    return done
