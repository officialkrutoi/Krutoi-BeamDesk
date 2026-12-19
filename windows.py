"""Windows shell file drops and recovery of Tk's owned windows."""
import ctypes as c
from ctypes import wintypes as w
import queue

user=c.WinDLL('user32')
shell=c.WinDLL('shell32')
controls=c.WinDLL('comctl32')
ptr=c.c_size_t
result=c.c_ssize_t
proc=c.WINFUNCTYPE(result,w.HWND,w.UINT,ptr,result,ptr,ptr)
controls.SetWindowSubclass.argtypes=[w.HWND,proc,ptr,ptr]
controls.RemoveWindowSubclass.argtypes=[w.HWND,proc,ptr]
controls.DefSubclassProc.argtypes=[w.HWND,w.UINT,ptr,result]
controls.DefSubclassProc.restype=result
shell.DragAcceptFiles.argtypes=[w.HWND,w.BOOL]
shell.DragQueryFileW.argtypes=[w.HANDLE,w.UINT,w.LPWSTR,w.UINT]
shell.DragFinish.argtypes=[w.HANDLE]
user.GetAncestor.argtypes=[w.HWND,w.UINT]
user.GetAncestor.restype=w.HWND
user.GetWindowRect.argtypes=[w.HWND,c.POINTER(w.RECT)]
user.MonitorFromRect.argtypes=[c.POINTER(w.RECT),w.DWORD]
user.MonitorFromRect.restype=w.HANDLE
user.SetWindowPos.argtypes=[w.HWND,w.HWND,c.c_int,c.c_int,c.c_int,c.c_int,w.UINT]
user.FindWindowExW.argtypes=[w.HWND,w.HWND,w.LPCWSTR,w.LPCWSTR]
user.FindWindowExW.restype=w.HWND
MARK='KrutoiBeamDesk.MainWindow.035'
user.SetPropW.argtypes=[w.HWND,w.LPCWSTR,w.HANDLE]
user.GetPropW.argtypes=[w.HWND,w.LPCWSTR]
user.RemovePropW.argtypes=[w.HWND,w.LPCWSTR]
user.ShowWindowAsync.argtypes=[w.HWND,c.c_int]
user.SetForegroundWindow.argtypes=[w.HWND]
user.PostMessageW.argtypes=[w.HWND,w.UINT,ptr,result]
RESTORE=user.RegisterWindowMessageW('KrutoiBeamDesk.Restore.035')
hooks={}
events=queue.SimpleQueue()

def activate_existing(title):
    hwnd=None
    while True:
        hwnd=user.FindWindowExW(None,hwnd,'TkTopLevel',title)
        if not hwnd:return False
        if user.GetPropW(hwnd,MARK):break
    if user.IsIconic(w.HWND(hwnd)):user.ShowWindowAsync(hwnd,9)
    user.PostMessageW(hwnd,RESTORE,0,0)
    user.SetForegroundWindow(hwnd)
    return True

def handle(win):
    return user.GetAncestor(win.winfo_id(),2)

def visible(win):
    hwnd=handle(win)
    rect=w.RECT()
    if not user.GetWindowRect(hwnd,c.byref(rect)):return
    rect.bottom=rect.top+32
    if not user.MonitorFromRect(c.byref(rect),0):
        user.SetWindowPos(hwnd,None,40,40,0,0,0x15)

def recover(root,explicit=False):
    if not root.winfo_exists():return
    if explicit and root.state() in ('withdrawn','iconic'):root.deiconify()
    if root.state() not in ('normal','zoomed'):return
    visible(root)
    modal=root.grab_current()
    if modal:
        child=modal.winfo_toplevel()
        if child!=root:
            if child.state() in ('withdrawn','iconic'):child.deiconify()
            visible(child)
            child.lift()
            child.focus_set()
    elif explicit:
        root.lift()
        root.focus_set()

def files(drop):
    try:
        paths=[]
        for i in range(shell.DragQueryFileW(drop,0xffffffff,None,0)):
            length=shell.DragQueryFileW(drop,i,None,0)
            buf=c.create_unicode_buffer(length+1)
            shell.DragQueryFileW(drop,i,buf,length+1)
            paths.append(buf.value)
        return paths
    finally:shell.DragFinish(drop)

def attach(win,drop):
    win.update_idletasks()
    hwnd=handle(win)
    root=win.winfo_toplevel().master or win
    @proc
    def callback(h,msg,wp,lp,ident,data):
        if msg==0x233:  # WM_DROPFILES. Never re-enter Tk inside this callback.
            events.put((win,drop,files(wp)))
            return 0
        if msg==RESTORE:
            events.put((win,recover,root,True))
            return 0
        if msg==0x112 and wp & 0xfff0==0xf120:  # SC_RESTORE
            events.put((win,recover,root,True))
        if msg==0x82:
            user.RemovePropW(h,MARK)
            controls.RemoveWindowSubclass(h,callback,ident)
            hooks.pop(h,None)
        return controls.DefSubclassProc(h,msg,wp,lp)
    if not controls.SetWindowSubclass(hwnd,callback,1,0):raise OSError('Не удалось подключить приём ZIP')
    hooks[hwnd]=callback
    shell.DragAcceptFiles(hwnd,True)

def install(root,drop):
    attach(root,drop)
    user.SetPropW(handle(root),MARK,1)
    def wake(event):
        if event.widget==root:root.after_idle(recover,root)
    root.bind('<Map>',wake,add='+')
    root.bind('<FocusIn>',wake,add='+')
    def poll():
        try:
            while not events.empty():
                win,fn,*args=events.get()
                if win.winfo_exists():fn(*args)
        finally:root.after(80,poll)
    poll()
