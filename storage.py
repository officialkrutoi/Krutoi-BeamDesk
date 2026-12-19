"""Disk budgeting and deduplication for BeamMP's two disposable ZIP directories."""
from pathlib import Path
import os,shutil,hashlib,uuid,json,time
from collections import defaultdict

GIB=1024**3
def space(*requests):
    by_disk=defaultdict(int)
    roots={}
    for path,amount in requests:
        p=Path(path).resolve()
        while not p.exists() and p!=p.parent:p=p.parent
        disk=p.stat().st_dev
        by_disk[disk]+=amount
        roots[disk]=p
    for disk,total in by_disk.items():
        p=roots[disk]
        free=shutil.disk_usage(p).free
        reserve=GIB if p.drive.lower()==os.getenv('SystemDrive','C:').lower() else GIB//2
        if free<total+reserve:
            raise OSError(f'Мало места на {p.drive} свободно {free/GIB:.2f} ГиБ. Освободите ещё {(total+reserve-free)/GIB+.005:.2f} ГиБ с учётом временных копий.')

def budget(rows,data,sizes,target,mp,log):
    import session as net
    required=0;temporary=0;unknown=0
    for n,state,src in rows:
        dest=target/net.cached_name(n,data[n])
        size=dest.stat().st_size if state=='Готово' else src.stat().st_size if src else sizes.get(n)
        if size is None:
            unknown+=1
            continue
        temporary+=size
        if state!='Готово':
            required+=size
            if dest.exists():required+=dest.stat().st_size
    space((target,required),(mp,temporary))
    if unknown:log(f'Нет данных о размере {unknown} модов. Проверено только известное место.')
    return required,temporary

def signature(p):
    st=p.stat(follow_symlinks=False)
    if getattr(st,'st_file_attributes',0)&1024 or not p.is_file():raise ValueError('Ожидался обычный файл')
    return st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns

def compact(target,mp,data,log):
    import session as net
    target=target.resolve();mp=mp.resolve()
    if not mp.is_dir() or not target.is_dir() or target==mp or mp.stat().st_dev!=target.stat().st_dev:return 0
    total=0;count=0;skipped=0
    for name,h in net.check_manifest(data).items():
        if name.lower()=='beammp.zip':continue
        game=mp/name
        cache=target/net.cached_name(name,h)
        try:
            if not game.exists() or not cache.exists() or cache.samefile(game):continue
            a,b=signature(game),signature(cache)
            if a[2]!=b[2] or net.checksum(game)!=h or net.checksum(cache)!=h:continue
            # Keep the mounted file untouched. Atomically replace only the launcher cache entry.
            link=target/('.krutoi-'+uuid.uuid4().hex+'.part')
            os.link(game,link)
            try:
                if signature(link)!=a or signature(game)!=a or signature(cache)!=b:continue
                os.replace(link,cache)
                total+=a[2];count+=1
            finally:link.unlink(missing_ok=True)
        except (OSError,ValueError):skipped+=1
    if count:log(f'Объединено ZIP • {count}  |  Экономия {total/GIB:.2f} ГиБ')
    if skipped:log(f'Заняты или недоступны • {skipped}. Оригиналы оставлены.')
    return total

def launcher_state(launcher,since):
    import session as net
    f=launcher/'Launcher.log'
    if not f.exists() or f.stat().st_mtime<since-1:return None,None
    with f.open('rb') as stream:
        stream.seek(max(0,f.stat().st_size-2000000))
        lines=stream.read().decode('utf8','replace').splitlines()
    info=None;status=None
    for line in lines:
        if 'Connecting to server' in line:info=status=None
        if 'Mod info: [' in line:
            try:
                arr=json.loads(line.split('Mod info: ',1)[1])
                info=net.check_manifest({x['file_name']:x['hash'] for x in arr})
            except (KeyError,ValueError,TypeError):pass
        if '[INFO] Done!' in line:status='done'
        if '[ERROR]' in line and ('not enough space' in line.lower() or 'недостаточно места' in line.lower()):status='space'
        elif '[ERROR] Failed copy' in line:status='copy'
    return status,info
