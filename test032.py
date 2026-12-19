from pathlib import Path
import tempfile,time,tkinter as tk
from unittest.mock import patch
tk.Tk.mainloop=lambda self:self.withdraw()
import BeamDesk as b
from preferences import Preferences
from gallery import Item
def wait():
    start=time.monotonic()
    while time.monotonic()-start<.4 or b.busy:
        b.root.update();time.sleep(.01)
    b.catalogue['history'].path=tmp/'history.json'
def open_view(mode):
    w=b.browse(mode);w.withdraw();w.draw()
    return w
def reload():
    b.choices=Preferences(tmp)
    b.catalogue.clear()
    b.scan();wait()
with tempfile.TemporaryDirectory(dir='.') as folder:
    tmp=Path(folder)
    b.save=lambda:None
    b.share.set(False)
    b.choices=Preferences(tmp)
    wait()
    d=b.catalogue
    initial=d['car']
    if initial:print('migrated',initial.model.key,initial.key)
    before=set(d['wanted'])
    car=next(x for x in d['cars'] if x.enabled and x.configs and (not initial or x.key!=initial.model.key))
    win=open_view('cars');win.select(car);win.back();win.back()
    reload()
    assert d['car'].model.key==car.key and not d['car'].key
    cfg=next(x for x in d['mine'] if x.enabled)
    win=open_view('cars');win.go('mine');win.select(cfg)
    reload()
    assert d['car'].key==cfg.key and d['car'].personal
    b.clear_car();reload();assert d['car'] is None
    print('vehicle PASS')
    m=next(x for x in d['maps'] if not x.needs)
    win=open_view('maps');win.select(m);reload()
    assert d['level'].key==m.key
    win=open_view('repo')
    with patch('browser.simpledialog.askstring',return_value='Модпак 1'):win.save_pack()
    toggle=next(i for i in d['repo'] if i.enabled and not i.active)
    win.select(toggle)
    second=before|{toggle.key}
    assert b.choices.read_draft(d['s'])['mods']==sorted(second)
    with patch('browser.simpledialog.askstring',return_value='Модпак 2'):win.save_pack()
    win.back()
    reload();assert d['wanted']==second
    win=open_view('repo');win.pack_box.set('Модпак 1');win.load_pack()
    assert win.wanted==before
    win.tk.call(win.protocol('WM_DELETE_WINDOW'))
    reload();assert d['wanted']==before
    win=open_view('repo');win.pack_box.set('Модпак 2');win.load_pack();win.back()
    reload();assert d['wanted']==second
    win=open_view('repo')
    with patch('browser.mb.askyesno',return_value=True):
        win.delete_pack()
    assert list(b.choices.packs())==['Модпак 1']
    win.back()
    b.choices.applied(d['s']);reload()
    assert d['wanted']==before
    print('modpacks + draft PASS')
    b.root.destroy()
