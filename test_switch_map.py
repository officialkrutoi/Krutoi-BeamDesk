"""Isolated test of the actual switch button, rollback, and Lua rejoin."""
import ctypes as C, os, sys, tempfile, time, tkinter as tk, zipfile, json
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from contextlib import ExitStack
def test_case(tmp, mode):
    import engine, session as net
    s=tmp/'server';s.mkdir();f=s/'ServerConfig.toml';folder=s/'Resources/Client';folder.mkdir(parents=True)
    old=b'[General]\nMap="/levels/old/info.json"\nMaxPlayers=8\nMaxCars=1\nPort=32089\n'
    f.write_bytes(old);exe=s/'BeamMP-Server.exe';exe.touch()
    kept=folder/'first.zip';kept.write_bytes(b'old mod')
    new=tmp/'second.zip';new.write_bytes(b'new mod')
    seen=[];model=[12];procs={}
    def listener(port):
        assert port==32089
        if mode=='foreign':return 66,tmp/'other.exe'
        return (model[0],exe) if model[0] else None
    def stop(pid,ex,port):
        assert listener(port)==(pid,ex)
        seen.append(('stop',pid));model[0]=None
        if pid in procs:procs[pid].ended=True
    def start(ex):
        seen.append('start');model[0]=13+len(procs)
        p=SimpleNamespace(pid=model[0],ended=False)
        p.poll=lambda:5 if p.ended else None
        procs[p.pid]=p;return p
    def wait(ex,port,p,*,probe):
        assert listener(port)==(p.pid,ex);seen.append('ready')
        if mode=='rollback' and p.pid==13:raise ValueError('fixture readiness timeout')
    def validate():
        seen.append('validate')
        if mode=='invalid':raise ValueError('fixture bad zip')
    def apply():
        seen.append('apply')
        f.write_bytes(old.replace(b'/old/',b'/new/'))
    def mods():
        seen.append('mods');keep=folder/'retired.zip';kept.rename(keep)
        dst=folder/'second.zip';dst.write_bytes(new.read_bytes())
        return [(keep,kept),(dst,None)]
    try:
        p=hs.switch(s,32089,f,folder,validate=validate,preflight=lambda:seen.append('preflight') or True,
            update_mods=mods,apply=apply,start=start,stop=stop,listener=listener,wait=wait,
            running=lambda _:s,log=lambda m:None,recover=lambda p:seen.append('recover'))
        assert mode=='pass' and p.pid==13
    except ValueError:
        assert mode!='pass'
    if mode=='pass':
        assert seen==['validate','preflight',('stop',12),'validate','mods','apply','start','ready']
        assert b'/new/' in f.read_bytes()
    if mode=='invalid':assert seen==['validate']
    if mode=='foreign':assert seen==[]
    if mode=='rollback':
        assert seen[-4:]==[('stop',13),'start','ready','recover']
        assert f.read_bytes()==old and kept.read_bytes()==b'old mod'
        assert not (folder/'second.zip').exists()

with tempfile.TemporaryDirectory() as sandbox:
    t=Path(sandbox);os.environ['APPDATA']=str(t);os.environ['LOCALAPPDATA']=str(t)
    import hostswitch as hs
    import engine
    assert engine.APP.resolve()==t.resolve()
    for mode in ('pass','invalid','foreign','rollback'):
        f=t/mode;f.mkdir();test_case(f,mode)
    import session as net
    s=t/'server';s.mkdir();f=s/'ServerConfig.toml';mods=s/'Resources/Client';mods.mkdir(parents=True)
    f.write_text('[General]\nMap="/levels/old/info.json"\nMaxPlayers=8\nMaxCars=1\nPort=32101\n')
    l=t/'launcher';l.mkdir();(l/'Launcher.cfg').write_text('{"CachingDirectory":"cache"}')
    u=t/'profile';(u/'settings').mkdir(parents=True)
    g=t/'game';(g/'content/vehicles').mkdir(parents=True)
    (g/'content/levels').mkdir()
    z=g/'content/levels/fixture.zip'
    with zipfile.ZipFile(z,'w') as archive:
        archive.writestr('levels/old/info.json','{"title":"Old map"}')
        archive.writestr('levels/new/info.json','{"title":"New map"}')
    with zipfile.ZipFile(g/'content/vehicles/pickup.zip','w') as archive:
        archive.writestr('vehicles/pickup/info.json','{"Name":"Pickup"}')
    init=tk.Tk.__init__
    def hide(self,*args,**kwargs):init(self,*args,**kwargs);self.withdraw()
    with ExitStack() as st:
        st.enter_context(patch.object(tk.Tk,'__init__',hide));st.enter_context(patch.object(tk.Tk,'mainloop',lambda _:None))
        st.enter_context(patch('windows.install'));st.enter_context(patch('discovery.discover',return_value=dict(server=str(s),launcher=str(l),profile=str(u),game=str(g))))
        import BeamDesk as b
        assert b.prefs.parent==t/'BeamDesk' and b.choices.vehicle.parent==t/'BeamDesk'
        b.share.set(False)
        errors=[]
        b.root.report_callback_exception=lambda t,v,tb:errors.append(str(v))
        st.enter_context(patch.object(b,'announce'));st.enter_context(patch.object(b,'watch_storage'))
        st.enter_context(patch.object(b,'running',return_value=None))
        st.enter_context(patch.object(b.mb,'askyesno',return_value=True))
        st.enter_context(patch.object(b.net,'client_ready_to_launch',return_value=(l/'BeamMP-Launcher.exe',l)))
        st.enter_context(patch.object(b.net,'running',return_value=g))
        spawn_process=st.enter_context(patch.object(b.net.subprocess,'Popen'))
        seen=[]
        def fake_switch(s,port,f,m,*,validate,preflight,update_mods,apply,**kwargs):
            validate();assert port==32101;seen.append('validated')
            assert preflight();seen.append('exited game session')
            update_mods();apply();seen.append('applied')
            return None
        st.enter_context(patch.object(hs,'switch',side_effect=fake_switch))
        def pump(until,seconds=8):
            end=time.monotonic()+seconds
            while time.monotonic()<end:
                b.root.update()
                if errors:raise AssertionError(errors)
                if until():return
                time.sleep(.025)
            raise AssertionError(b.journal.get('1.0','end'))
        pump(lambda:not b.startup_pending)
        b.catalogue['level']=next(x for x in b.catalogue['maps'] if x.key=='/levels/new/info.json')
        b.switch_btn.invoke()
        folder=u/'settings/krutoiBeamDesk'
        def simulate_bridge():
            try:r=json.loads((folder/'request.json').read_text('utf8'))
            except (OSError,ValueError):return False
            (folder/'status.json').write_text(json.dumps({'id':r['id'],'status':'switchLeft' if r.get('kind') else 'spawned'}))
            return not r.get('kind')
        pump(simulate_bridge)
        pump(lambda:not b.quick_pending)
        assert seen==['validated','exited game session','applied'] and '/levels/new/info.json' in f.read_text()
        assert 'машина появилась' in b.journal.get('1.0','end')
        assert spawn_process.call_count==0 # existing BeamNG / launcher reused
        b.root.destroy()
print('PASS: real switch button, correct port, guard and rollback, existing game not launched again.')

dll=C.CDLL(r'C:\Program Files\obs-studio\bin\64bit\lua51.dll')
dll.luaL_newstate.restype=C.c_void_p
L=C.c_void_p(dll.luaL_newstate());dll.luaL_openlibs(L);dll.lua_tolstring.restype=C.c_char_p
script="""local req,status,server,spawned,connects,leaves=nil,nil,{ip='localhost',port=32101},false,0,0
FS={fileExists=function() return true end}
jsonReadFile=function(path) if path:find('request') then return req else return status end end
jsonWriteFile=function(path,v) status=v end
MPCoreNetwork={isLauncherConnected=function() return true end,isLoggedIn=function() return true end,
isMPSession=function() return server~=nil and server.connected~=false end,isGoingMPSession=function() return false end,
leaveServer=function(flag) assert(not flag) leaves=leaves+1 server=nil end,
getCurrentServer=function() return server end,
connectToServer=function(ip,p,_,own) assert(own) connects=connects+1 server={ip=ip,port=p} end}
be={getPlayerVehicle=function() if spawned then return {getJBeamFilename=function()return 'pickup' end} end end}
core_vehicles={spawnNewVehicle=function(model) assert(model=='pickup');spawned=true end}
local M=(function()
"""+net.BRIDGE+"""
end)()
req={id='foreign',host='127.0.0.1',port=32109,ownServer=true,expires=os.time()+100,kind='prepareSwitch'}
M.onUpdate(1.1);assert(status.status=='otherSession' and leaves==0)
req={id='same',host='127.0.0.1',port=32101,ownServer=true,expires=os.time()+100,kind='prepareSwitch'}
M.onUpdate(1.1);M.onUpdate(1.1);assert(status.status=='switchLeft' and leaves==1)
req={id='new',host='127.0.0.1',port=32101,ownServer=true,expires=os.time()+100,model='',quick=true}
M.onUpdate(1.1);assert(status.status=='connecting' and connects==1)
M.onWorldReadyState(2);M.onUpdate(2.1);M.onUpdate(1.1)
assert(status.status=='spawned' and spawned and leaves==1 and connects==1)
"""
if dll.luaL_loadstring(L,script.encode()) or dll.lua_pcall(L,0,0,0):
    raise RuntimeError(dll.lua_tolstring(L,-1,None))
dll.lua_close(L)
print('PASS: actual Lua 5.1 bridge leaves only same loopback session, rejoins and observes spawned car.')
