"""Validate and stage ordinary BeamNG mods without touching live server resources."""
from pathlib import Path, PureWindowsPath
import os, re, shutil, tempfile, zipfile
from engine import CAR, MAN, PART, digest, validate

KIND_ROOTS={'vehicles','levels','art','lua','scripts','ui','mod_info','settings','core','gameplay',
            'audio','locales','inputmaps','flowgraph','shaders','gameengine','campaigns'}

def route(files):
    """Classify a whole drag, preserving the existing BeamDesk package importer."""
    kinds=set()
    for f in files:
        p=Path(f)
        validate(p.name)
        if not p.is_file():raise ValueError('ZIP не найден: '+p.name)
        if PART.fullmatch(p.name):kinds.add('pack');continue
        try:
            with zipfile.ZipFile(p) as z:
                kinds.add('pack' if any(n.replace('\\','/').lower()==MAN.lower() for n in z.namelist()) else 'mod')
        except zipfile.BadZipFile:raise ValueError('Повреждён ZIP: '+p.name) from None
    if len(kinds)!=1:raise ValueError('Перетащите обычные моды и готовый модпак отдельно.')
    return kinds.pop()

def check_mod(path,name):
    if name.lower() in ('beammp.zip',CAR.lower()):raise ValueError('Служебное имя: '+name)
    if path.stat().st_size>8*1024**3:raise ValueError('Архив слишком большой: '+name)
    try:
        with zipfile.ZipFile(path) as z:
            entries=z.infolist()
            if len(entries)>150_000 or sum(i.file_size for i in entries)>16*1024**3:
                raise ValueError('Слишком много данных внутри: '+name)
            has_mod=False
            for i in entries:
                raw=i.orig_filename.replace('\\','/')
                p=PureWindowsPath(raw)
                parts=raw.rstrip('/').split('/')
                if p.drive or raw.startswith('/') or any(k in ('','.','..') or k[-1:] in (' ','.') or re.search(r'[<>:"|?*\x00-\x1f]',k) or PureWindowsPath(k).is_reserved() for k in parts):
                    raise ValueError('Небезопасный путь внутри архива: '+name)
                if (i.external_attr>>16)&0xf000==0xa000 or i.flag_bits&1:
                    raise ValueError('В ZIP есть ссылки или зашифрованные файлы: '+name)
                if not i.is_dir() and len(parts)>1 and parts[0].lower() in KIND_ROOTS:has_mod=True
                if raw.lower()==MAN.lower():raise ValueError('Готовый модпак нужно импортировать отдельно: '+name)
            if not has_mod:raise ValueError('В корне ZIP нет файлов BeamNG (например levels/ или vehicles/): '+name)
            if z.testzip() is not None:raise ValueError('Повреждены данные ZIP: '+name)
    except (zipfile.BadZipFile,RuntimeError,NotImplementedError,EOFError) as e:
        raise ValueError('Не удаётся прочитать данные ZIP: '+name) from None

def catalog_names(sources):
    result={}
    for path in sources:
        if path.is_file():result.setdefault(path.name.lower(),[]).append(path)
    return result

def equal(first,second):
    try:
        return first.samefile(second) or (first.stat().st_size==second.stat().st_size and digest(first)==digest(second))
    except FileNotFoundError:return False

def stage_mods(files,parked,known,finish):
    """Plan all sources, copy to same filesystem, publish no-clobber, commit draft last."""
    plan={}; enable=set()
    for f in files:
        p=Path(f).resolve()
        name=validate(p.name);key=name.lower()
        check_mod(p,name)
        if key in plan:
            if not equal(p,plan[key]):raise ValueError('Два разных ZIP с одинаковым именем: '+name)
            continue
        present=known.get(key,[])
        if present:
            if any(not equal(x,p) for x in present):raise ValueError('Другой ZIP уже использует это имя: '+name)
        else:plan[key]=p
        enable.add(key)
    made=[]
    if not plan:return finish(enable)
    parked.mkdir(parents=True,exist_ok=True)
    from storage import space
    space((parked,sum(x.stat().st_size for x in plan.values())))
    with tempfile.TemporaryDirectory(prefix='.BeamDesk-mod-import-',dir=parked) as d:
        for key,p in plan.items():
            copy=Path(d)/p.name
            shutil.copyfile(p,copy)
            if not equal(copy,p):raise ValueError('ZIP изменился во время копирования: '+p.name)
            check_mod(copy,p.name)
        try:
            for p in plan.values():
                dst=parked/p.name
                if any(x.name.lower()==p.name.lower() for x in parked.iterdir()):raise ValueError('Имя ZIP занято: '+p.name)
                # Same-volume atomic no-clobber; unlike Path.replace this cannot overwrite.
                if os.name=='nt':(Path(d)/p.name).rename(dst)
                else:os.link(Path(d)/p.name,dst)
                made.append(dst)
            return finish(enable)
        except Exception:
            for p in reversed(made):p.unlink(missing_ok=True)
            raise

def needs_apply(saved_level,selected_level,wanted,items):
    return (saved_level or '').casefold()!=selected_level.casefold() or set(wanted)!={i.key for i in items if i.active}
