import session as net,threading,ctypes
from engine import *
from unittest.mock import patch
from types import SimpleNamespace
with tempfile.TemporaryDirectory(dir='.') as tmp:
    t=Path(tmp);src=t/'host';src.mkdir()
    with zipfile.ZipFile(src/'мой мод.zip','w') as z:z.writestr('abc','def')
    stop=threading.Event()
    thread=threading.Thread(target=net.advertise,args=(stop,'Мой сервер',31001,src,print,lambda:True,39982,'127.0.0.1'),daemon=True)
    thread.start();time.sleep(.12)
    assert net.discover(['127.0.0.1'],39982)=={'127.0.0.1:31001':'Мой сервер'}
    m=net.remote('127.0.0.1:31001',39982)
    assert m==net.manifest(src)
    assert net.remote('127.0.0.1:31001',39982,True)==(m,{'мой мод.zip':(src/'мой мод.zip').stat().st_size})
    net.prepare(m,t/'cache',[src],print)
    assert list(net.inspect_mods(m,t/'cache',[]))[0][1]=='Готово'
    stop.set();thread.join(2)
    assert not thread.is_alive()
    print('network PASS')
    (t/'BeamMP-Launcher.exe').touch()
    with patch('session.running',return_value=None),patch('session.subprocess.Popen'):
        for i,model in enumerate(['pickup','bx','']):
            u=t/str(i);(u/'settings').mkdir(parents=True)
            folder,data=net.request(u,t,'127.0.0.1:31001',SimpleNamespace(model=SimpleNamespace(key=model),key='/vehicles/'+model+'/mine.pc') if model else None,print)
            assert json.loads((folder/'request.json').read_text())['model']==model
            assert not net.install(u)
    print('players PASS')
l=ctypes.CDLL(r'C:\Program Files\obs-studio\bin\64bit\lua51.dll')
l.luaL_newstate.restype=ctypes.c_void_p
L=ctypes.c_void_p(l.luaL_newstate());l.luaL_openlibs(L)
l.lua_tolstring.restype=ctypes.c_char_p
script="""
local req, status, connected, joined, count, last
count=0
local logged=false
local logins=0
local clock=100
os.time=function() return clock end
FS={fileExists=function() return true end}
jsonReadFile=function(path) if path:find('request') then return req else return status end end
jsonWriteFile=function(path,v) status=v end
MPCoreNetwork={isLauncherConnected=function() return true end,isLoggedIn=function() return logged end,login=function(...) assert(select('#',...)==0) logins=logins+1 end,isMPSession=function() return joined end,isGoingMPSession=function() return false end,
connectToServer=function(ip,p,name,skip) assert(not skip) connected={ip=ip,port=p} end,getCurrentServer=function() return connected end}
be={getPlayerVehicle=function() return nil end}
core_vehicles={spawnNewVehicle=function(m,opt) count=count+1 last={m,opt.config} end}
local M=(function()
"""+net.BRIDGE+"""
end)()
for i,model in ipairs({'bx','pickup',''}) do
 req={host='127.0.0.1',port=31001,id=tostring(i),expires=os.time()+100,model=model,pc='/vehicles/'..model..'/mine.pc'}
 M.onUpdate(1.1)
 if i==1 then
  assert(status.status=='login' and not connected)
  clock=clock+2
  M.onUpdate(1.1)
  M.onUpdate(1.1)
  assert(logins==1 and not connected)
  logged=true
  M.onUpdate(1.1)
 end
 assert(status.status=='connecting' and connected.port==31001)
 joined=true
 M.onWorldReadyState(2)
 M.onUpdate(2.1)
 M.onUpdate(2.1)
 if i<3 then assert(last[1]==model and last[2]==req.pc and count==i) else assert(count==2) end
 joined=false
 M.onClientEndMission()
end
"""
if l.luaL_loadstring(L,script.encode()) or l.lua_pcall(L,0,0,0):raise RuntimeError(l.lua_tolstring(L,-1,None))
l.lua_close(L)
print('Lua PASS')
