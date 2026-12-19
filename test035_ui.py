"""Isolated Windows shell drop and window recovery smoke test."""
import os, tempfile, time, tkinter as tk, ctypes as c, struct, json, zipfile
from pathlib import Path
from unittest.mock import patch
from ctypes import wintypes as w

with tempfile.TemporaryDirectory(dir='.') as folder:
    tmp=Path(folder).resolve()
    os.environ['APPDATA']=str(tmp)
    (tmp/'Launcher.cfg').write_text('{"CachingDirectory":"cache"}')
    with patch('discovery.discover',return_value=dict(server='',game='',profile=str(tmp),launcher=str(tmp))),patch.object(tk.Tk,'mainloop',lambda self:None):
        import BeamDesk as b
    r=b.root
    errors=[]
    r.report_callback_exception=lambda t,e,tb:errors.append(str(e))
    def pump(until=lambda:True,delay=.3):
        start=time.monotonic()
        while True:
            r.update()
            if errors:raise AssertionError(errors)
            if time.monotonic()-start>delay and until():break
            assert time.monotonic()-start<8,b.journal.get('1.0','end')
            time.sleep(.01)
    pump(lambda:not b.busy,.65)
    assert r.title()==b.TITLE
    hwnd=b.windows.handle(r)
    u=b.windows.user
    assert u.GetPropW(hwnd,b.windows.MARK)
    print('Window',hwnd,flush=True)
    for i in range(3):
        r.iconify();pump(lambda:r.state()=='iconic')
        assert b.windows.activate_existing(b.TITLE)
        pump(lambda:r.state()=='normal')
    dialog=tk.Toplevel(r);dialog.transient(r);dialog.grab_set();pump()
    dialog.withdraw();r.iconify();pump()
    b.windows.activate_existing(b.TITLE)
    pump()
    print('modal',r.state(),dialog.state(),r.grab_current(),r.winfo_viewable(),dialog.winfo_viewable(),flush=True)
    assert dialog.winfo_viewable() and r.winfo_viewable()
    dialog.withdraw();r.iconify();pump()
    u.PostMessageW(hwnd,0x112,0xf120,0)
    pump(lambda:dialog.winfo_viewable() and r.winfo_viewable())
    dialog.destroy()
    u.SetWindowPos(hwnd,None,-15000,-15000,0,0,0x15)
    b.windows.activate_existing(b.TITLE)
    pump(lambda:r.winfo_rootx()>=0)
    print('Minimize, hidden modal, off-screen restore PASS',flush=True)
    paths=[tmp/'Мой мод.zip',tmp/'Моя карта.zip']
    for path in paths:
        with zipfile.ZipFile(path,'w') as z:z.writestr('vehicles/auto.txt',path.name)
    raw=struct.pack('<IiiII',20,0,0,0,1)+('\0'.join(map(str,paths))+'\0\0').encode('utf-16le')
    kernel=c.WinDLL('kernel32')
    kernel.GlobalAlloc.restype=w.HANDLE
    kernel.GlobalLock.restype=c.c_void_p
    block=w.HANDLE(kernel.GlobalAlloc(0x42,len(raw)))
    c.memmove(kernel.GlobalLock(block),raw,len(raw))
    kernel.GlobalUnlock(block)
    def accept():
        def walk(widget):
            yield widget
            for child in widget.winfo_children():yield from walk(child)
        win=r.grab_current()
        if win:
            next(x for x in walk(win) if isinstance(x,tk.Button) and x.cget('text')=='Установить').invoke()
    r.after(350,accept)
    assert u.PostMessageW(hwnd,0x233,block.value,0)
    pump(lambda:not b.busy and b.selected_pack(),.7)
    assert len(b.packs.items[b.selected_pack()])==2
    b.address.set('localhost:30814')
    assert b.selected_pack()
    b.link_pack()
    old=b.selected_pack()
    b.address.set('localhost:30815')
    assert not b.selected_pack()
    b.address.set('LOCALHOST')
    assert b.selected_pack()==old
    b.get_list=lambda a,s:({'Мой мод.zip':'a'*64},[],{})
    with patch.object(b.packdialog,'choose',return_value=('new','Копия')):
        b.check()
        pump(lambda:not b.busy)
    assert b.selected_pack()=='Копия' and len(b.packs.items[old])==2
    b.get_list=lambda a,s:(None,[],{})
    with patch.object(b.packdialog,'choose',return_value=None),patch.object(b.net,'request') as request:
        b.check(True)
        pump(lambda:not b.busy)
        request.assert_not_called()
    r.geometry('880x660');pump()
    print('Guest height',b.guest.winfo_height(),b.guest.winfo_reqheight(),flush=True)
    assert all(x.winfo_y()+x.winfo_height()<=b.guest.winfo_height()+1 for x in b.guest.winfo_children())
    print('Windows multi-drop, save copy, cancel join PASS',flush=True)
    data=dict(b.catalogue,level=b.Item('Map','test','Игра'),s=tmp,wanted=set())
    view=b.Browser(r,data,'repo',set(),lambda i:True,lambda *a:True)
    b.windows.attach(view,lambda files:b.handle_drop(files,view))
    pump()
    with patch('browser.simpledialog.askstring',return_value='Сервер'):
        b.handle_drop(paths,view)
    assert view.wanted=={p.name.lower() for p in paths}
    assert set(b.choices.packs()['Сервер']['files'])==view.wanted
    view.withdraw()
    r.iconify();pump()
    u.PostMessageW(hwnd,0x112,0xf120,0)
    pump(lambda:view.winfo_viewable())
    view.finish();pump()
    assert not r.grab_current()
    assert list(b.windows.hooks)==[hwnd]
    print('Server pack and catalog recovery PASS',flush=True)
    r.destroy()
