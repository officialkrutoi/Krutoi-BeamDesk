"""Version-independent player choice and named selections. No server secrets or ZIP contents."""
from pathlib import Path
import json, zipfile, hashlib
from engine import APP, stage, validate, CAR
from gallery import Item

def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    with stage(path,True) as temp:
        temp.write_text(json.dumps(value,ensure_ascii=False,indent=2),'utf8')

class Preferences:
    def __init__(self,root=APP/'BeamDesk'):
        self.vehicle=root/'vehicle.json'
        self.sets=root/'modpacks.json'

    def choose(self,item):
        value=None
        if item:
            value=dict(model=item.model.key,pc=item.key,personal=bool(item.personal))
        write(self.vehicle,dict(vehicle=value))

    def restore(self,catalog,user):
        if self.vehicle.exists():
            v=json.loads(self.vehicle.read_text('utf8'))['vehicle']
        else:
            # Versions through 0.3.1 only recorded the last connection request.
            try:v=json.loads((user/'settings/krutoiBeamDesk/request.json').read_text('utf-8-sig'))
            except (OSError,ValueError):return None
        if not v or not v.get('model'):return None
        model,pc=v['model'],v.get('pc','')
        for car in catalog['cars']:
            if car.key.lower()!=model.lower() or not car.enabled:continue
            if not pc:
                item=Item('Заводская комплектация','','По умолчанию',car.pic,car.needs)
                item.model=car
                return item
            for item in car.configs:
                if item.key.lower()==pc.lower() and ('personal' not in v or v['personal']==bool(item.personal)):
                    return item
        raise LookupError('Сохранённая машина недоступна • '+(pc or model)+' • Выбор сохранён. Проверьте моды сервера.')

    def packs(self):
        if not self.sets.exists():return {}
        return json.loads(self.sets.read_text('utf8'))['packs']

    def save_pack(self,name,items,wanted,level):
        name=name.strip()
        if not name or len(name)>60 or not name.isprintable():raise ValueError('Введите название от 1 до 60 символов.')
        packs=self.packs()
        keys={i.key:i for i in items}
        files={}
        for key in sorted(wanted):
            i=keys[key]
            if not i.enabled or not i.source.is_file():raise ValueError('Недоступен мод • '+key)
            files[key]=str(i.source) if i.group=='С диска' else None
        packs[name]=dict(files=files,level=level.key if level and level.needs<=wanted else None)
        write(self.sets,dict(packs=packs))

    def delete_pack(self,name):
        packs=self.packs()
        del packs[name]
        write(self.sets,dict(packs=packs))

    def load_pack(self,name,items):
        pack=self.packs()[name]
        by_key={i.key:i for i in items}
        extra=[];missing=[]
        for key,path in pack['files'].items():
            validate(key)
            if key.lower() in ('beammp.zip',CAR.lower()):raise ValueError('Служебный архив • '+key)
            i=by_key.get(key)
            if i and i.enabled and i.source.is_file():continue
            if not i and path:
                p=Path(path)
                if p.name.lower()==key and p.is_file() and zipfile.is_zipfile(p):
                    new=Item(p.stem,key,'С диска',source=p,note='Только сервер')
                    with zipfile.ZipFile(p) as z:
                        new.is_map=any(n.lower().startswith('levels/') and n.lower().endswith('/info.json') for n in z.namelist())
                    extra.append(new)
                    continue
            missing.append(key)
        if missing:raise ValueError('Набор не применён. Не найдены или повреждены ZIP:\n'+'\n'.join(missing))
        return set(pack['files']),extra,pack.get('level')

    def draft_path(self,server):
        key=hashlib.sha256(str(server.resolve()).casefold().encode()).hexdigest()[:24]
        return self.sets.parent/'drafts'/(key+'.json')

    def draft(self,data,wanted,level):
        external=[str(i.source) for i in data['repo'] if i.group=='С диска' and i.key in wanted]
        write(self.draft_path(data['s']),dict(level=level.key,mods=sorted(wanted),extra=external))

    def read_draft(self,server):
        p=self.draft_path(server)
        return json.loads(p.read_text('utf8')) if p.exists() else None

    def applied(self,server):
        self.draft_path(server).unlink(missing_ok=True)
