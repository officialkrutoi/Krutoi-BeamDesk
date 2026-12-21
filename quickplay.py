"""Own-host lifecycle. A TCP listener belonging to another process is never readiness."""
from pathlib import Path
import ctypes as C
from ctypes import wintypes as W
import socket, struct, subprocess, time, datetime, re

def listener(port):
    """Return (PID, executable) of an IPv4 listener reachable on loopback."""
    iphlp=C.WinDLL('iphlpapi')
    return _listener4(port,iphlp) or _listener6(port,iphlp)

def _image(pid):
    k=C.WinDLL('kernel32',use_last_error=True)
    k.OpenProcess.restype=W.HANDLE
    h=k.OpenProcess(0x1000,False,pid)
    if not h:return pid,None
    try:
        n=W.DWORD(32768); path=C.create_unicode_buffer(n.value)
        if k.QueryFullProcessImageNameW(W.HANDLE(h),0,path,C.byref(n)):return pid,Path(path.value)
        return pid,None
    finally:k.CloseHandle(W.HANDLE(h))

def _listener4(port,iphlp):
    size=W.DWORD()
    api=iphlp.GetExtendedTcpTable
    for _ in range(4):
        buf=C.create_string_buffer(max(4,size.value))
        err=api(buf,C.byref(size),False,socket.AF_INET,3,0) # TCP_TABLE_OWNER_PID_LISTENER
        if err==122:continue
        if err:raise OSError(err,'Не удалось проверить порт сервера')
        (count,)=struct.unpack_from('<I',buf)
        for i in range(count):
            state,ip,local,_,_,pid=struct.unpack_from('<6I',buf,4+i*24)
            if ip not in (0,0x0100007f) or socket.ntohs(local & 65535)!=port:continue
            return _image(pid)
        return None
    raise OSError('Таблица сетевых портов меняется — повторите запуск')

def _listener6(port,iphlp):
    size=W.DWORD()
    for _ in range(4):
        buf=C.create_string_buffer(max(4,size.value))
        err=iphlp.GetExtendedTcpTable(buf,C.byref(size),False,socket.AF_INET6,3,0)
        if err==122:continue
        if err in (50,232):return None
        if err:raise OSError(err,'Не удалось проверить IPv6-порт сервера')
        (count,)=struct.unpack_from('<I',buf)
        for i in range(count):
            off=4+i*56
            if buf.raw[off:off+16] not in (bytes(16),socket.inet_pton(socket.AF_INET6,'::ffff:127.0.0.1')):continue
            local=struct.unpack_from('<I',buf,off+20)[0]
            if socket.ntohs(local & 65535)==port:
                return _image(struct.unpack_from('<I',buf,off+52)[0])
        return None
    raise OSError('Не удалось получить таблицу портов')

def wait_ready(exe,port,proc,*,probe,find=listener,clock=time.monotonic,pause=time.sleep,timeout=180):
    until=clock()+timeout
    while clock()<until:
        if proc and proc.poll() is not None:raise ValueError('BeamMP Server завершился; соединение с игрой не запрошено.')
        row=find(port)
        if row:
            pid,image=row
            if image is None or image!=exe or (proc and pid!=proc.pid):
                raise ValueError(f'Порт {port} занят другим процессом. Подключение отменено.')
            if hasattr(probe,"bind"):probe.bind(pid)
            if probe():return
        pause(.5)
    raise ValueError('Сервер не подтвердил готовность. Проверьте его консоль; подключение не отправлено.')

def launch_host(server,port,client,prepare,issue,log,*,running,probe_factory,start=None,find=listener,await_ready=wait_ready):
    exe=server/'BeamMP-Server.exe'
    if not exe.is_file():raise ValueError('Укажите папку с BeamMP-Server.exe')
    existing=running('BeamMP-Server.exe')
    if existing is not None and existing!=server:raise ValueError('Уже работает BeamMP Server из другой папки.')
    row=find(port)
    if row and row[1]!=exe:raise ValueError(f'Порт {port} уже занят. Чужой процесс не трогаю.')
    existing=existing or (server if row else None)
    probe=probe_factory(server,port,existing is not None)
    # No join is issued while the game and server start.
    client()
    if not existing:
        if start is None:start=lambda path:subprocess.Popen([str(path)],cwd=path.parent,creationflags=subprocess.CREATE_NEW_CONSOLE)
        proc=start(exe)
        log('Запускаю сервер с последней сохранённой картой и модами…')
    else:
        proc=None
        log('Использую уже запущенный сервер из выбранной папки…')
    prepare()
    await_ready(exe,port,proc,probe=probe,find=find)
    log('Сервер подтвердил готовность. Ожидаю готовности BeamMP в игре…')
    return proc,issue()

_READY=b'ALL SYSTEMS STARTED SUCCESSFULLY, EVERYTHING IS OKAY'
_FAILED=b'STARTUP NOT SUCCESSFUL'

class ReadyLog:
    """Watch only BeamMP's startup markers. Never emit log lines or player chat."""
    def __init__(self,server,port,existing):
        self.path=server/'Server.log'
        self.existing=existing;self.pid=None;self.born=None
        self.identity=None;self.offset=0;self.remainder=b'';self.ready=False
        if not existing:
            try:
                st=self.path.stat();self.identity=(st.st_dev,st.st_ino)
                self.offset=st.st_size
            except FileNotFoundError:pass

    def bind(self,pid):
        if self.pid==pid:return
        if self.pid:raise ValueError('Процесс сервера сменился. Запустите проверку заново.')
        self.pid=pid
        k=C.WinDLL('kernel32',use_last_error=True)
        k.OpenProcess.restype=W.HANDLE
        h=k.OpenProcess(0x1000,False,pid)
        if not h:raise OSError('Не удалось проверить время запуска сервера')
        try:
            created,ended,kernel,user=[W.FILETIME() for _ in range(4)]
            if not k.GetProcessTimes(W.HANDLE(h),C.byref(created),C.byref(ended),C.byref(kernel),C.byref(user)):
                raise OSError('Не удалось проверить время запуска сервера')
            self.born=((created.dwHighDateTime<<32)+created.dwLowDateTime)/10_000_000-11644473600
        finally:k.CloseHandle(W.HANDLE(h))

    def marker(self,line):
        # Official release/debug logs allow an optional context before the level.
        m=re.match(rb'^\[([^]]+)\] (?:[^\[]* )?\[(INFO|ERROR)\] (.*)$',line.rstrip(b'\r'))
        if not m:return
        level,msg=m[2],m[3]
        if msg!=_READY and not msg.startswith(_FAILED):return
        if self.born is not None:
            date=m[1].decode('ascii','replace').split('.')[0]
            for fmt in ('%d/%m/%y %H:%M:%S','%d/%m/%Y %H:%M:%S'):
                try:stamp=datetime.datetime.strptime(date,fmt).timestamp();break
                except ValueError:pass
            else:return
            if stamp+1.0<self.born:return
        if level==b'INFO' and msg==_READY:self.ready=True
        if level==b'ERROR' and msg.startswith(_FAILED):raise ValueError('BeamMP Server сообщил об ошибке запуска.')

    def __call__(self):
        try:
            with self.path.open('rb') as f:
                import os
                st=os.fstat(f.fileno())
                ident=(st.st_dev,st.st_ino)
                if self.identity!=ident or st.st_size<self.offset:
                    self.offset=0;self.remainder=b'';self.ready=False
                self.identity=ident
                f.seek(self.offset)
                while True:
                    data=f.read(65536)
                    if not data:break
                    self.offset+=len(data)
                    chunk=self.remainder+data
                    # Only startup log level markers; never accept player-chat text.
                    lines=chunk.split(b'\n')
                    self.remainder=lines.pop()[-512:]
                    for line in lines:
                        self.marker(line)
                    if self.ready:break
        except (FileNotFoundError,PermissionError):return False
        return self.ready
