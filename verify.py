import tkinter as tk
tk.Tk.mainloop=lambda self:self.withdraw()
import BeamDesk as b
from unittest.mock import patch
from gallery import *
sandbox=tempfile.TemporaryDirectory(dir='.')
b.choices=b.Preferences(Path(sandbox.name))
b.save=lambda:None
b.share.set(False)
r=b.root
def wait(ms):
    end=time.time()+ms/1000
    while time.time()<end:r.update();time.sleep(.01)
wait(400)
while b.busy:wait(100)
d=b.catalogue
d['history'].path=Path('test-history.json')
for panel in (b.host,b.guest,b.settings):
    b.tab(panel);r.update();print('layout',panel.winfo_reqwidth(),panel.winfo_reqheight(),r.winfo_reqheight())
before=set(d['wanted'])
for mode in ('maps','cars','repo'):
    win=b.browse(mode)
    win.withdraw()
    win.draw();wait(800)
    print(mode,len(win.images))
    assert win.images
    def sections():
        return [win.c.itemcget(k,'text').split('   (')[0] for k in win.c.find_all() if win.c.type(k)=='text' and '   (' in win.c.itemcget(k,'text')]
    before_groups=sections()
    win.toggle();wait(150)
    if mode=='maps':
        print('maps',sections())
        assert before_groups==sections() and len(sections())>=2
    if mode=='repo':
        print('mods',sections())
        assert sections()==before_groups and sections()[0].startswith('Выбрано') and sections()[-1].startswith('Не выбрано')
    assert win.recent==d['history'].sort[mode]
    if mode=='cars':
        win.go('mine');wait(350)
        assert win.images
        cfg=next(i for i in d['mine'] if i.enabled and i.needs)
        win.select(cfg)
        assert d['car']==cfg and d['wanted']==before
    else:
        if mode=='repo':
            mod=next(i for i in d['repo'] if i.enabled and i.key not in d['wanted'])
            win.select(mod);win.submit()
            assert mod.key in d['wanted']
        else:win.finish()
with tempfile.TemporaryDirectory(dir='.') as tmp,patch('engine.running',return_value=None):
    s=Path(tmp);folder=s/'Resources/Client';folder.mkdir(parents=True)
    (s/'ServerConfig.toml').write_text('[General]\nMap = "/levels/test/info.json"\nMaxPlayers = 4\nMaxCars = 1\n')
    src=s/'local.zip'
    with zipfile.ZipFile(src,'w') as z:z.writestr('test','test')
    i=Item('test',src.name,'',source=src)
    changes(folder,[i],{i.key},print)
    i.source=folder/src.name;i.active=True
    assert digest(src)==digest(i.source)
    changes(folder,[i],set(),print)
    assert src.exists() and not i.source.exists()
    i.source=folder.parent/'BeamDesk-disabled'/src.name;i.active=False
    changes(folder,[i],{i.key},print)
    apply(s,d['level'].key,cfg.model.key,4,1,cfg.key,(cfg.name,cfg.personal.read_bytes()))
    with zipfile.ZipFile(folder/CAR) as z:
        assert z.read('vehicles/'+cfg.model.key+'/beamdesk_start.pc')==cfg.personal.read_bytes()
        assert b'beamdesk_start.pc' in z.read('lua/ge/extensions/beamdesk.lua')
print('PASS')
r.destroy()
