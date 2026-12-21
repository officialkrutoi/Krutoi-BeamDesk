from engine import *
import socket,threading,ipaddress,uuid,select
from functools import lru_cache

PORT=39841
MAGIC=b'KrutoiBeamDesk/1'
def endpoint(text):
    host,_,port=text.strip().partition(':')
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}',host) or '..' in host:raise ValueError('Укажите IP или домен, например 127.0.0.1:30814')
    port=int(port or 30814)
    if not 1<=port<=65535:raise ValueError('Порт от 1 до 65535')
    return host,port

def local(ip):
    a=ipaddress.ip_address(ip)
    return a.is_private or a.is_loopback or ip.startswith('26.') or a in ipaddress.ip_network('100.64.0.0/10')

@lru_cache(1024)
def hashed(p,stamp,size):return digest(p)
def checksum(p):
    stat=p.stat()
    return hashed(p,(stat.st_mtime_ns,stat.st_dev,stat.st_ino),stat.st_size)
def manifest(folder):
    return {f.name:checksum(f) for f in mods(folder)}

def check_manifest(data):
    if not isinstance(data,dict) or len(data)>1500:raise ValueError('Неверный список модов')
    for n,h in data.items():
        validate(n)
        if len(n)>240 or not isinstance(h,str) or not re.fullmatch('[a-f0-9]{64}',h):raise ValueError('Неверный список модов')
    return data

def cached_name(n,h):
    return Path(n).stem+'-'+h[:8]+Path(n).suffix
def inspect_mods(data,target,folders):
    for n,h in check_manifest(data).items():
        dest=target/cached_name(n,h)
        if dest.is_file() and checksum(dest)==h:
            yield n,'Готово',None
            continue
        src=next((p/n for p in folders if (p/n).is_file() and checksum(p/n)==h),None)
        yield n,('Есть локально' if src else 'Другая версия' if dest.exists() else 'Скачает BeamMP'),src
def prepare(data,target,folders,log):
    for n,state,src in inspect_mods(data,target,folders):
        if not src:continue
        dest=target/cached_name(n,data[n])
        target.mkdir(exist_ok=True,parents=True)
        log('Копирую в кэш • '+n)
        with stage(dest,True) as temp:
            shutil.copyfile(src,temp)
            if digest(temp)!=data[n]:raise ValueError('Файл изменился • '+n)
            if dest.exists():shutil.copyfile(dest,dest.with_name(dest.name+str(time.time_ns())+'.bak'))

def networks():
    yield '127.0.0.1'
    yield '255.255.255.255'
    try:
        cmd='Get-NetIPAddress -AddressFamily IPv4 | ForEach-Object { "$($_.IPAddress)/$($_.PrefixLength)" }'
        out=subprocess.check_output(['powershell.exe','-NoProfile','-NonInteractive','-Command',cmd],creationflags=subprocess.CREATE_NO_WINDOW,timeout=4)
        for line in out.decode('ascii','ignore').splitlines():
            a=ipaddress.ip_interface(line.strip())
            if local(str(a.ip)) and not a.ip.is_loopback and a.network.prefixlen<31:yield str(a.network.broadcast_address)
    except Exception:pass

def discover(targets=None,port=PORT):
    found={}
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_BROADCAST,1)
        for ip in targets or networks():
            try:sock.sendto(MAGIC,(ip,port))
            except OSError:pass
        end=time.monotonic()+1.3
        sock.settimeout(.18)
        while time.monotonic()<end:
            try:
                raw,(ip,p)=sock.recvfrom(600)
                if p!=port or not local(ip) or not raw.startswith(MAGIC):continue
                name,num=json.loads(raw[len(MAGIC):])
                _,num=endpoint(f'{ip}:{num}')
                found[f'{ip}:{num}']=str(name)[:80]
            except (ValueError,OSError,TypeError):pass
    return found

def advertise(stop,name,number,folder,log,alive,port=PORT,bind=''):
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as udp,socket.socket() as tcp:
            udp.bind((bind,port));tcp.bind((bind,port));tcp.listen(5)
            response=MAGIC+json.dumps([name[:60],number],ensure_ascii=False).encode()
            data=details=None
            def load():
                nonlocal data,details
                try:
                    files=manifest(folder)
                    data=json.dumps(files,ensure_ascii=False).encode()
                    details=json.dumps([files,{n:(folder/n).stat().st_size for n in files}],ensure_ascii=False).encode()
                except Exception as e:log(str(e))
            threading.Thread(target=load,daemon=True).start()
            while not stop.is_set() and alive():
                for s in select.select([udp,tcp],[],[],.45)[0]:
                    try:
                        if s is udp:
                            msg,addr=udp.recvfrom(128)
                            if msg==MAGIC and local(addr[0]):udp.sendto(response,addr)
                        else:
                            conn,addr=tcp.accept()
                            with conn:
                                conn.settimeout(1)
                                if not local(addr[0]):continue
                                line=conn.makefile('rb').readline(80)
                                key=MAGIC+str(number).encode()
                                if line==key+b'\n':conn.sendall(data or b'null')
                                elif line==key+b' sizes\n':conn.sendall(details or b'null')
                    except OSError:pass
    except OSError as e:log('Поиск по сети недоступен • '+str(e))

def remote(address,port=PORT,sizes=False):
    host,num=endpoint(address)
    ip=socket.gethostbyname(host)
    if not local(ip):return None
    with socket.create_connection((ip,port),2) as sock:
        sock.sendall(MAGIC+str(num).encode()+(b' sizes\n' if sizes else b'\n'))
        raw=sock.makefile('rb').read(800001)
        if sizes and not raw:return remote(address,port),{}
        if len(raw)>800000 or not raw:return None
        data=json.loads(raw)
        if sizes and data is not None:
            files,lengths=data
            if not isinstance(lengths,dict) or any(type(v)!=int or not 0<=v<=10**12 for v in lengths.values()):raise ValueError('Размеры модов недоступны')
            return check_manifest(files),lengths
        return check_manifest(data) if data is not None else None

ENTRY="""-- Krutoi BeamDesk
extensions.load('krutoiBeamDesk')
setExtensionUnloadMode('krutoiBeamDesk','manual')
"""
BRIDGE="""-- Krutoi BeamDesk
local M = {}
local path = '/settings/krutoiBeamDesk/'
local current, timer, wait, last = nil, 0, nil, nil
local verifying, spawnAge = nil, 0
local leaving=nil
local authId, authStarted, attempts, nextTry = nil, 0, 0, 0
local function report(id, status)
  if last == id..status then return end
  last = id..status
  jsonWriteFile(path..'status.json',{id=id,status=status})
end
local function matches(r)
  local s = MPCoreNetwork.getCurrentServer()
  r=r or current
  if not s or not r then return false end
  local h=tostring(s.ip):lower()
  return tonumber(s.port)==r.port and (h==r.host or (r.ownServer and (h=='localhost' or h=='::ffff:127.0.0.1')))
end
local function handleSwitch(mp,r)
  if mp.isMPSession() or mp.isGoingMPSession() then
    if not matches(r) or not mp.isMPSession() or mp.isGoingMPSession() then
      report(r.id,'otherSession');return
    end
    if not leaving then
      if type(mp.leaveServer)~='function' or not pcall(mp.leaveServer,false) then report(r.id,'leaveFailed');return end
      leaving=r.id
    end
    return
  end
  local sent=leaving==r.id
  leaving=nil;current=nil;wait=nil;verifying=nil
  report(r.id,sent and 'switchLeft' or 'switchIdle')
end
function M.onWorldReadyState(state)
  if state == 2 and current and MPCoreNetwork and matches() then wait=2 end
end
function M.onUpdate(dt)
  timer=timer+dt
  if verifying then
    spawnAge=spawnAge+dt
    local v=be:getPlayerVehicle(0)
    if not MPCoreNetwork or not MPCoreNetwork.isMPSession() then
      report(verifying.id,'spawnFailed'); verifying=nil
    elseif v and (not verifying.model or verifying.model=='' or v:getJBeamFilename()==verifying.model) then
      report(verifying.id,'spawned'); verifying=nil
    elseif spawnAge>=40 then
      report(verifying.id,'spawnFailed'); verifying=nil
    end
  end
  if wait and current then
    wait=wait-dt
    if wait <= 0 then
      wait=nil
      if MPCoreNetwork and MPCoreNetwork.isMPSession() and matches() then
        local r=current
        current=nil
        local v=be:getPlayerVehicle(0)
        if v and (not r.quick or r.model=='' or v:getJBeamFilename()==r.model) then
          report(r.id,'spawned')
        elseif r.quick or (r.model and r.model~='' and not v) then
          local opts={}
          if r.pc and r.pc~='' then opts.config=r.pc end
          local model=r.model and r.model~='' and r.model or 'pickup'
          local fn=v and core_vehicles.replaceVehicle or core_vehicles.spawnNewVehicle
          local ok,result=pcall(fn,model,opts)
          if ok and result~=false then
            report(r.id,'spawning');verifying=r;spawnAge=0
          else report(r.id,'spawnFailed') end
        else
          report(r.id,'joined')
        end
      end
    end
  end
  if timer<1 then return end
  timer=0
  if not FS:fileExists(path..'request.json') then return end
  local r=jsonReadFile(path..'request.json')
  if not r or not r.id or not r.expires or r.expires<os.time() then return end
  if current and r.id==current.id then return end
  local prev=jsonReadFile(path..'status.json')
  if prev and prev.id==r.id and prev.status~='login' and prev.status~='launcher' then return end
  local mp=MPCoreNetwork
  if not mp or type(mp.isLauncherConnected)~='function' or type(mp.isLoggedIn)~='function' or type(mp.connectToServer)~='function' or not mp.isLauncherConnected() then report(r.id,'launcher') return end
  if r.kind=='prepareSwitch' then handleSwitch(mp,r);return end
  if mp.isMPSession() or mp.isGoingMPSession() then
    if r.quick and mp.isMPSession() then
      current=r
      if matches() then wait=2;report(r.id,'connecting');return end
      current=nil
    end
    report(r.id,'busy');return
  end
  if not mp.isLoggedIn() then
    local now=os.time()
    if authId~=r.id then
      authId,authStarted,attempts,nextTry=r.id,now,0,now+1
      report(r.id,'login')
    end
    if now-authStarted>=35 then report(r.id,'guestFailed') return end
    if now>=nextTry and attempts<2 then
      attempts=attempts+1
      nextTry=now+15
      if not pcall(mp.login) then report(r.id,'guestFailed') end
    end
    return
  end
  current=r
  wait=nil
  report(r.id,'connecting')
  if not pcall(mp.connectToServer,r.host,r.port,r.host,r.ownServer==true and r.host=="127.0.0.1") then report(r.id,'failed') current=nil end
end
function M.onClientEndMission()
  if not MPCoreNetwork or not MPCoreNetwork.isGoingMPSession() then current=nil wait=nil end
end
return M
"""
def bridge_paths(user):
    return [(user/'lua/ge/extensions/krutoiBeamDesk.lua',BRIDGE),(user/'scripts/krutoiBeamDesk/modScript.lua',ENTRY)]
def install(user):
    if not (user/'settings').is_dir():raise ValueError('Выберите профиль BeamNG с папкой settings')
    changed=False
    for p,body in bridge_paths(user):
        if p.exists():
            old=p.read_text('utf8')
            if old==body:continue
            if not old.startswith('-- Krutoi BeamDesk'):raise ValueError('Файл уже занят • '+str(p))
        p.parent.mkdir(parents=True,exist_ok=True)
        with stage(p,True) as tmp:tmp.write_text(body,'utf8')
        changed=True
    return changed

def launcher_command(exe):
    # BeamMP v2.8.1 forwards argv after --; this documented BeamNG argument
    # skips the welcome dialog without forcing a graphics renderer.
    return [str(exe),'--','-dont-grab-window-focus']

def client_ready_to_launch(user,launcher):
    exe=launcher/'BeamMP-Launcher.exe'
    if not exe.is_file():raise ValueError('Проверьте папку BeamMP Launcher')
    active=running('BeamMP-Launcher.exe')
    if active and active!=launcher:raise ValueError('BeamMP Launcher уже работает из другой папки.')
    if running('BeamNG.drive.x64.exe') and (not active or any(not p.is_file() or p.read_text('utf8')!=body for p,body in bridge_paths(user))):
        raise ValueError('Закройте игру один раз и повторите запуск, чтобы загрузить обновлённое расширение.')
    install(user)
    return exe,active

def boot_client(user,launcher):
    exe,active=client_ready_to_launch(user,launcher)
    folder=user/'settings/krutoiBeamDesk'
    req=folder/'request.json'
    if req.exists():
        # A previous pending command must not run while the host is starting.
        req.unlink()
    if not active:
        subprocess.Popen(launcher_command(exe),cwd=launcher,env=dict(os.environ,PYINSTALLER_RESET_ENVIRONMENT='1'))

def prepare_switch(user,launcher,port,log,timeout=22):
    exe,active=client_ready_to_launch(user,launcher)
    if not running('BeamNG.drive.x64.exe'):
        if active:
            raise ValueError('BeamMP Launcher уже запускает игру. Дождитесь загрузки и повторите.')
        # When game is closed it will start normally once we know the new map is ready.
        return False
    folder=user/'settings/krutoiBeamDesk';folder.mkdir(exist_ok=True)
    req=folder/'request.json';tag=uuid.uuid4().hex
    payload=dict(id=tag,host='127.0.0.1',port=port,ownServer=True,kind='prepareSwitch',expires=int(time.time())+timeout+1)
    with stage(req,True) as tmp:tmp.write_text(json.dumps(payload),'utf8')
    try:
        log('Проверяю текущую игровую сессию…')
        limit=time.monotonic()+timeout
        while time.monotonic()<limit:
            try:result=json.loads((folder/'status.json').read_text('utf-8-sig'))
            except (OSError,ValueError):result={}
            if result.get('id')==tag:
                status=result.get('status')
                if status=='switchLeft':
                    log('Игра вышла со своего сервера, окно игры остаётся открытым.')
                    return True
                if status=='switchIdle':return False
                if status=='otherSession':raise ValueError('Игра в другой или ещё загружающейся сессии. Сервер не остановлен.')
                if status=='leaveFailed':raise ValueError('BeamMP не подтвердил выход. Сервер не остановлен.')
            time.sleep(.25)
        raise ValueError('Запущенная игра не ответила на смену карты. Убедитесь, что после обновления BeamNG перезапущена один раз.')
    finally:
        try:
            if json.loads(req.read_text('utf8')).get('id')==tag:req.unlink()
        except (OSError,ValueError):pass

def request(user,launcher,address,item,log,own=False,*,started=False,quick=False):
    host,port=endpoint(address)
    if not started:exe,active=client_ready_to_launch(user,launcher)
    folder=user/'settings/krutoiBeamDesk'
    folder.mkdir(exist_ok=True)
    data=dict(id=uuid.uuid4().hex,host=host,port=port,ownServer=bool(own and host=="127.0.0.1"),model=item.model.key if item else '',pc=item.key if item else '',quick=quick,expires=int(time.time())+600)
    with stage(folder/'request.json',True) as tmp:tmp.write_text(json.dumps(data,ensure_ascii=False),'utf8')
    if not started and not active:
        try:subprocess.Popen(launcher_command(exe),cwd=launcher,env=dict(os.environ,PYINSTALLER_RESET_ENVIRONMENT='1'))
        except Exception:
            (folder/'request.json').unlink(missing_ok=True)
            raise
    log('Ожидаю BeamMP • '+host+':'+str(port))
    return folder,data
