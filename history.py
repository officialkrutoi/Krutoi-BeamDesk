from engine import *
class History:
    def __init__(self,user,path=None):
        self.path=path or APP/'BeamDesk/history.json'
        try:self.data=json.loads(self.path.read_text('utf8'))
        except (ValueError,OSError):self.data={}
        self.sort=self.data.setdefault('sort',{})
        self.times=self.data.setdefault('times',{})
        for name,kind in [('vehicle','cars'),('freeroam','maps')]:
            f=user/'settings'/(name+'SelectorData.json')
            try:
                for idx,s in enumerate(json.loads(f.read_text('utf-8-sig'))['recentItems']):
                    stamp=f.stat().st_mtime-idx
                    for k in ([s,s.split('/')[0]] if kind=='cars' else [s]):
                        key=kind+':'+k.lower()
                        self.times[key]=max(stamp,self.times.get(key,0))
            except (OSError,ValueError,KeyError,TypeError):pass
    def write(self):
        self.path.parent.mkdir(exist_ok=True,parents=True)
        with stage(self.path,True) as t:t.write_text(json.dumps(self.data),'utf8')
    def key(self,kind,i):
        k=i.key.lower()
        if kind=='cars' and hasattr(i,'model'):
            k=k.removeprefix('/vehicles/').removesuffix('.pc') or i.model.key.lower()+'/@default'
        return kind+':'+k
    def mark(self,kind,i):
        if not i:return
        self.times[self.key(kind,i)]=time.time()
        if kind=='cars' and hasattr(i,'model'):self.times[self.key(kind,i.model)]=time.time()
        self.write()
    def rank(self,kind,i):
        value=self.times.get(self.key(kind,i),0)
        if kind=='maps':
            x=i.key.lower().split('/')
            if len(x)>2:value=max([value]+[v for k,v in self.times.items() if k.startswith('maps:spawnpoint_'+x[2]+'_')])
        if kind=='repo' and i.source and i.source.exists():value=max(value,i.source.stat().st_mtime)
        if i.personal and i.personal.exists():value=max(value,i.personal.stat().st_mtime)
        return -value,i.name.casefold()
