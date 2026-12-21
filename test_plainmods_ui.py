"""Exercise native file drop and the Play button in a hidden, isolated window."""
import ctypes as C, os, struct, tempfile, time, tkinter as tk, zipfile
from pathlib import Path
from unittest.mock import patch, Mock
from ctypes import wintypes as W
from types import SimpleNamespace
with tempfile.TemporaryDirectory() as name:
    t=Path(name).resolve()
    os.environ['APPDATA']=os.environ['LOCALAPPDATA']=str(t)
    import engine
    assert engine.APP.resolve()==t
    g=t/'game';(g/'content/vehicles').mkdir(parents=True)
    (g/'content/levels').mkdir()
    with zipfile.ZipFile(g/'content/vehicles/stock.zip','w') as z:
        z.writestr('vehicles/stock/info.json','{"Name":"Stock"}')
    with zipfile.ZipFile(g/'content/levels/akagi.zip','w') as z:
        z.writestr('levels/akagi/info.json','{"title":"Akagi"}')
    u=t/'profile';(u/'settings').mkdir(parents=True)
    l=t/'launcher';l.mkdir();(l/'Launcher.cfg').write_text('{"CachingDirectory":"cache"}')
    s=t/'server';folder=s/'Resources/Client';folder.mkdir(parents=True)
    (s/'ServerConfig.toml').write_text('[General]\nPort=32091\nMap="/levels/akagi/info.json"\nMaxPlayers=8\nMaxCars=1\n')
    config=(s/'ServerConfig.toml').read_bytes()
    with zipfile.ZipFile(folder/'existing.zip','w') as z:z.writestr('vehicles/existing/info.json','{}')
    p=t/'Новая карта.zip'
    with zipfile.ZipFile(p,'w') as z:z.writestr('levels/midgeline/info.json','{"title":"Midgeline"}')
    p2=t/'Ещё машина.zip'
    with zipfile.ZipFile(p2,'w') as z:z.writestr('vehicles/newcar/info.json','{}')
    original=tk.Tk.__init__
    def hide(self,*args,**kw):
        original(self,*args,**kw)
        self.withdraw()
    with patch('discovery.discover',return_value=dict(server=str(s),game=str(g),profile=str(u),launcher=str(l))),patch.object(tk.Tk,'__init__',hide),patch.object(tk.Tk,'mainloop',lambda _:None):
        import BeamDesk as b
    assert b.prefs.parent==t/'BeamDesk' and b.choices.vehicle.parent==t/'BeamDesk'
    r=b.root
    b.share.set(False)
    b.running=Mock(return_value=None)
    b.announce=Mock(side_effect=AssertionError('unexpected announcement'))
    b.net.boot_client=Mock(side_effect=AssertionError('unexpected game boot'))
    b.hostswitch.switch=Mock(side_effect=AssertionError('unexpected real server'))
    errors=[]
    r.report_callback_exception=lambda t,v,tb:errors.append(str(v))
    def pump(until,seconds=12):
        start=time.monotonic()
        while time.monotonic()-start<seconds:
            r.update()
            assert not errors,errors
            if until():return
            time.sleep(.015)
        raise AssertionError(r.state()+' '+b.journal.get('1.0','end'))
    pump(lambda:not b.startup_pending)
    assert 'existing.zip' in b.catalogue['wanted']
    assert b.catalogue['level'].key=='/levels/akagi/info.json'
    assert r.state()=='withdrawn'
    # Native Windows drop targets only this private Tk window, not real input.
    data=struct.pack('<IiiII',20,0,0,0,1)+('\0'.join(map(str,(p,p2)))+'\0\0').encode('utf-16le')
    kernel=C.WinDLL('kernel32');kernel.GlobalAlloc.restype=W.HANDLE;kernel.GlobalLock.restype=C.c_void_p
    block=W.HANDLE(kernel.GlobalAlloc(0x42,len(data)))
    C.memmove(kernel.GlobalLock(block),data,len(data));kernel.GlobalUnlock(block)
    assert b.windows.user.PostMessageW(b.windows.handle(r),0x233,block.value,0)
    pump(lambda:not b.busy and p.name.lower() in b.catalogue['wanted'])
    assert b.catalogue['wanted']=={'existing.zip',p.name.lower(),p2.name.lower()}
    assert (s/'ServerConfig.toml').read_bytes()==config
    assert sorted(x.name for x in folder.glob('*.zip'))==['existing.zip']
    assert (folder.parent/'BeamDesk-disabled'/p.name).read_bytes()==p.read_bytes()
    assert any(i.key=='newcar' for i in b.catalogue['cars'])
    assert b.catalogue['level'].key=='/levels/akagi/info.json'
    # Select a newly dropped map, then use the real Play button with a gated switch fixture.
    chosen=next(x for x in b.catalogue['maps'] if x.key=='/levels/midgeline/info.json')
    b.catalogue['level']=chosen
    b.choices.draft(b.catalogue,b.catalogue['wanted'],chosen)
    b.mb.askyesno=Mock(return_value=True)
    def switched(s,port,f,m,*,validate,preflight,update_mods,apply,**kwargs):
        validate();assert port==32091
        update_mods();apply();return None
    b.hostswitch.switch=Mock(side_effect=switched)
    b.net.manifest=Mock(side_effect=ValueError('fixture ends before launching real client'))
    b.play_btn.invoke()
    pump(lambda:not b.busy and b.hostswitch.switch.called)
    assert b.config(s)[1]['Map']=='/levels/midgeline/info.json'
    assert set(x.name.lower() for x in folder.glob('*.zip'))=={'existing.zip',p.name.lower(),p2.name.lower()}
    assert not b.net.boot_client.called
    r.destroy()
print('PASS: native hidden WM_DROPFILES, mixed Unicode map and car, additive draft without reboot; actual Play applied Midgeline rather than saved Akagi.')
