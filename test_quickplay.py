"""Isolated Windows tests: uses only temporary paths, no game/launcher/server processes."""
import os, tempfile, time, socket, tkinter as tk
from pathlib import Path
from unittest.mock import patch,Mock
from contextlib import ExitStack
from types import SimpleNamespace
import quickplay as qp
def expect(fn,msg):
    try:fn()
    except ValueError as exc:assert msg in str(exc),exc
    else:raise AssertionError(msg)
with tempfile.TemporaryDirectory() as tmp:
    t=Path(tmp);os.environ['APPDATA']=str(t);os.environ['LOCALAPPDATA']=str(t)
    import session as net
    s=t/'server';s.mkdir();exe=s/'BeamMP-Server.exe';exe.touch()
    lp=t/'launcher';lp.mkdir();l=lp/'BeamMP-Launcher.exe';l.touch()
    u=t/'profile';(u/'settings').mkdir(parents=True)
    (lp/'Launcher.cfg').write_text('{"CachingDirectory":"cache"}')
    server_cfg='[General]\nPort=32091\nMap="/levels/gridmap_v2/info.json"\nMaxPlayers=2\nMaxCars=1\n'
    (s/'ServerConfig.toml').write_text(server_cfg);(s/'Resources/Client').mkdir(parents=True)
    g=t/'game';(g/'content/vehicles').mkdir(parents=True)
    proc=SimpleNamespace(pid=99,poll=lambda:None)
    def run(existing=False):
        calls=[]
        def record(x,ret=None):
            def op(*args):calls.append(x);return ret
            return op
        out=qp.launch_host(s,32091,record('client'),record('mods'),record('join','issued'),lambda _:None,
          running=lambda _:s if existing else None,probe_factory=lambda *_:record('ready',True),
          start=record('server',proc),find=lambda port:(99,exe) if existing or 'server' in calls else None)
        assert calls==(['client','mods','ready','join'] if existing else ['client','server','mods','ready','join'])
        assert out==(None if existing else proc,'issued')
    run();run(True)
    expect(lambda:qp.wait_ready(exe,32091,proc,probe=lambda:True,find=lambda _:(100,exe)),'другим процессом')
    expect(lambda:qp.wait_ready(exe,32091,SimpleNamespace(poll=lambda:8),probe=lambda:True),'завершился')
    ticks=iter([10,11,30]);expect(lambda:qp.wait_ready(exe,32091,proc,probe=lambda:False,find=lambda _:None,
        clock=lambda:next(ticks),pause=lambda _:None,timeout=10),'не подтвердил')
    # Prove actual Windows owner PID/path lookup, not just a successful TCP handshake.
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));sock.listen(1)
        pid,image=qp.listener(sock.getsockname()[1]);assert pid==os.getpid() and image.is_file()
        pr=qp.ReadyLog(s,32091,True);pr.bind(pid);assert 0<pr.born<=time.time()
    with socket.socket(socket.AF_INET6) as sock:
        sock.setsockopt(socket.IPPROTO_IPV6,socket.IPV6_V6ONLY,0)
        sock.bind(('::ffff:127.0.0.1',0));sock.listen(1)
        with socket.create_connection(('127.0.0.1',sock.getsockname()[1]),1):
            assert qp.listener(sock.getsockname()[1])[0]==os.getpid()
    log=s/'Server.log';old=b'[21/12/20 16:15:14] [INFO] '+qp._READY+b'\n'
    log.write_bytes(old);fresh=qp.ReadyLog(s,32091,False);assert not fresh()
    reused=qp.ReadyLog(s,32091,True);reused.born=time.time();assert not reused()
    log.rename(s/'Server.old.log')
    stamp=time.strftime('[%d/%m/%y %H:%M:%S]').encode()
    log.write_bytes(stamp+b' [INFO] '+qp._READY+b'\n');assert fresh()
    log.write_bytes(stamp+b' [ERROR] '+qp._FAILED+b', SYSTEMS ...\n')
    expect(lambda:qp.ReadyLog(s,32091,True)(),'ошибке запуска')
    with patch('session.running',return_value=None),patch('session.subprocess.Popen') as pop:
        net.boot_client(u,lp)
        assert pop.call_args.args[0]==[str(l),'--','-dont-grab-window-focus']
        assert not (u/'settings/krutoiBeamDesk/request.json').exists()
        net.request(u,lp,'localhost:31111',None,lambda _:None)
        assert pop.call_count==2 and pop.call_args.args[0]==net.launcher_command(l)
    with patch('session.running',side_effect=lambda n:lp if 'Launcher' in n else None),patch('session.subprocess.Popen') as pop:
        net.boot_client(u,lp);assert not pop.called
    # Hidden real Tk entry point, early click while scan pending -> single host/join/job.
    hidden=tk.Tk.__init__
    def hide(self,*args,**kwargs):hidden(self,*args,**kwargs);self.withdraw()
    with ExitStack() as st:
        st.enter_context(patch.object(tk.Tk,'__init__',hide));st.enter_context(patch.object(tk.Tk,'mainloop',lambda _:None))
        st.enter_context(patch('windows.install'));st.enter_context(patch('discovery.discover',return_value=dict(server=str(s),launcher=str(lp),profile=str(u),game=str(g))))
        import BeamDesk as b
        b.share.set(False)
        st.enter_context(patch.object(b,'running',return_value=None))
        st.enter_context(patch.object(b,'library',return_value=dict(maps=[],repo=[],cars=[],mine=[])))
        st.enter_context(patch.object(b,'watch_storage'));st.enter_context(patch.object(b,'announce'))
        st.enter_context(patch.object(net,'running',return_value=None));pop=st.enter_context(patch('session.subprocess.Popen'))
        seen=[];oldlaunch=qp.launch_host
        def sandbox_host(*args,**kwargs):
            def fake_start(ex):seen.append('process');return proc
            def ready():seen.append('ready');return True
            return oldlaunch(*args,**dict(kwargs,running=lambda _:None,probe_factory=lambda *_:ready,
                start=fake_start,find=lambda _:(99,exe) if seen else None))
        st.enter_context(patch.object(qp,'launch_host',sandbox_host))
        errors=[];b.root.report_callback_exception=lambda t,v,tb:errors.append(str(v))
        b.play_btn.invoke();b.play_btn.invoke()
        start=time.monotonic(); req=u/'settings/krutoiBeamDesk/request.json';folder=req.parent
        import json
        while time.monotonic()-start<10:
            b.root.update()
            if req.exists():
                data=json.loads(req.read_text('utf8'))
                if data.get('quick'):(folder/'status.json').write_text(json.dumps({'id':data['id'],'status':'spawned'}))
            if seen and not b.quick_pending:break
            time.sleep(.015)
        assert not errors,errors
        assert seen==['process','ready'] and not b.quick_pending,(seen,b.journal.get('1.0','end'))
        assert data['host']=='127.0.0.1' and data['port']==32091 and data['ownServer']
        assert pop.call_count==1 and pop.call_args.args[0]==net.launcher_command(l)
        assert (s/'ServerConfig.toml').read_text()==server_cfg
        assert 'машина появилась' in b.journal.get('1.0','end')
        b.root.destroy()
print('PASS: new/existing server; PID/stale log/wrong port; exit/timeout; Windows listener; guest and host argv; early+duplicate hidden Tk clicks; exact saved port; confirmed status.')
