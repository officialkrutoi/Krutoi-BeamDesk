"""Transactional local map switch, with narrowly scoped graceful Windows shutdown."""
import ctypes as C
from ctypes import wintypes as W
from pathlib import Path
import os, subprocess, sys, tempfile, time, shutil
import quickplay
from engine import CAR, stage

def stop_console(pid,exe,port):
    """Subprocess helper: signal only a dedicated console of the selected listener."""
    if quickplay.listener(port)!=(pid,exe) or exe.name.lower()!='beammp-server.exe':
        raise ValueError('Процесс выбранного сервера уже изменился.')
    k=C.WinDLL('kernel32',use_last_error=True)
    k.FreeConsole()
    if not k.AttachConsole(pid):raise ValueError('Нет доступа к отдельной консоли BeamMP Server.')
    try:
        # AttachConsole resets the handler table. Protect this helper before signaling.
        if not k.SetConsoleCtrlHandler(None,True):raise OSError('Не удалось подготовить безопасную остановку.')
        ids=(W.DWORD*8)()
        n=k.GetConsoleProcessList(ids,len(ids))
        if n!=2 or set(ids[:n])!={pid,os.getpid()} or quickplay.listener(port)!=(pid,exe):
            raise ValueError('Консоль общая или сервер сменился; никакие процессы не остановлены.')
        if not k.GenerateConsoleCtrlEvent(0,0):raise OSError('Сервер не принял штатный сигнал остановки.')
        time.sleep(.65)
    finally:k.FreeConsole()

def stop_running(pid,exe,port,*,probe=quickplay.listener):
    # This never sends keyboard input or forcibly terminates any process.
    if probe(port)!=(pid,exe):raise ValueError('Выбранный сервер больше не владеет этим портом.')
    args=[sys.executable]
    if not getattr(sys,'frozen',False):args.append(str(Path(__file__).with_name('BeamDesk.py')))
    p=subprocess.run(args+['--stop-owned-server',str(pid),str(exe),str(port)],cwd=exe.parent,
        creationflags=subprocess.CREATE_NO_WINDOW,env=dict(os.environ,PYINSTALLER_RESET_ENVIRONMENT='1'),
        timeout=10)
    if p.returncode:raise ValueError('Автоматически остановить сервер не удалось. Закройте только его консоль штатной командой exit.')
    wait_closed(pid,exe,port,probe=probe)

def wait_closed(pid,exe,port,*,probe=quickplay.listener,timeout=40):
    k=C.WinDLL('kernel32',use_last_error=True);k.OpenProcess.restype=W.HANDLE
    h=k.OpenProcess(0x100000,False,pid) # SYNCHRONIZE, never terminate
    try:
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            row=probe(port)
            if row and row!=(pid,exe):raise ValueError('Порт успел занять другой процесс; ничего не меняю.')
            wait=k.WaitForSingleObject(W.HANDLE(h),0) if h else 0
            if wait==0 and row is None:return
            if wait not in (0,258):raise OSError('Не удалось проверить завершение сервера.')
            time.sleep(.25)
    finally:
        if h:k.CloseHandle(W.HANDLE(h))
    raise ValueError('Сервер не завершился штатно; конфиг и моды не менялись.')

def start_server(exe):
    return subprocess.Popen([str(exe)],cwd=exe.parent,creationflags=subprocess.CREATE_NEW_CONSOLE)

def switch(server,port,config_file,folder,*,validate,preflight,update_mods,apply,start=start_server,stop=stop_running,
           listener=quickplay.listener,wait=quickplay.wait_ready,running,log,recover=None):
    """Stop only a verified old listener. Restore old files/mods on failed boot."""
    exe=server/'BeamMP-Server.exe'
    if not exe.is_file():raise ValueError('Исполняемый файл сервера не найден.')
    row=listener(port);existing=running('BeamMP-Server.exe')
    if row and row[1]!=exe:raise ValueError('Порт выбранного сервера занят другим процессом.')
    if existing is not None and (existing!=server or row is None):
        raise ValueError('Нет готового локального сервера из выбранной папки; чужой процесс не останавливаю.')
    validate()
    with tempfile.TemporaryDirectory(prefix='BeamDesk-switch-',dir=server) as name:
        backup=Path(name)
        shutil.copy2(config_file,backup/config_file.name)
        legacy=folder/CAR;old_legacy=legacy.is_file()
        if old_legacy:shutil.copy2(legacy,backup/CAR)
        done=[];old_stopped=False;changed=False;proc=None;client_prepared=False
        try:
            client_prepared=preflight()
            if row:
                log('Останавливаю прежний локальный сервер…')
                stop(row[0],exe,port)
                old_stopped=True
            if config_file.read_bytes()!=(backup/config_file.name).read_bytes():
                raise ValueError('Конфиг сервера изменился снаружи; новый пресет не записан.')
            validate()
            done=update_mods();changed=True
            apply()
            if listener(port):raise ValueError('Порт занят; новый сервер не запускаю.')
            probe=quickplay.ReadyLog(server,port,False)
            proc=start(exe)
            wait(exe,port,proc,probe=probe)
            return proc
        except Exception as error:
            if changed:
                if proc and proc.poll() is None:
                    # An owned process may fail before binding; do not overwrite its live files.
                    prop=listener(port)
                    if prop==(proc.pid,exe):
                        try:stop(proc.pid,exe,port)
                        except Exception as exc:
                            keep=server/'BeamDesk-backups'/('switch-'+str(time.time_ns()))
                            keep.parent.mkdir(exist_ok=True)
                            shutil.copytree(backup,keep)
                            raise ValueError(f'{error} Откат не выполнен: новый сервер не остановился. Резерв: {keep}.') from exc
                    else:
                        keep=server/'BeamDesk-backups'/('switch-'+str(time.time_ns()))
                        keep.parent.mkdir(exist_ok=True)
                        shutil.copytree(backup,keep)
                        raise ValueError(f'{error} Откат отложен: новый процесс ещё работает. Резерв: {keep}.') from error
                with stage(config_file,True) as p:shutil.copy2(backup/config_file.name,p)
                if old_legacy:
                    with stage(legacy,True) as p:shutil.copy2(backup/CAR,p)
                for dst,src in reversed(done):
                    if src:dst.rename(src)
                    else:dst.unlink(missing_ok=True)
                log('Вернул прежнюю карту и моды; новый выбор оставлен черновиком.')
            if old_stopped and listener(port) is None:
                try:
                    probe=quickplay.ReadyLog(server,port,False)
                    old=start(exe);wait(exe,port,old,probe=probe)
                    log('Прежний сервер снова готов.')
                    if client_prepared and recover:recover(old)
                except Exception as exc:log('Прежний сервер не удалось запустить автоматически • '+str(exc))
            elif client_prepared and row and listener(port)==row and recover:
                recover(None)
            raise error
