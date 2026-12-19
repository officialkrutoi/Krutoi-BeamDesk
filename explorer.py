"""Native Windows Explorer selection and recycle-only operations."""
import ctypes as c
import uuid
from collections import defaultdict
from pathlib import Path

P=c.c_void_p
c.OleDLL('ole32').OleInitialize(None)
shell=c.OleDLL('shell32')
ole=c.OleDLL('ole32')
def reveal(files):
    groups=defaultdict(set)
    for f in files:
        if f and f.is_file():groups[f.absolute().parent].add(f.absolute())
    if not groups:raise ValueError('Нет доступных файлов в этом наборе.')
    for folder,files in groups.items():
        ids=[]
        try:
            for path in [folder,*files]:
                pidl=P()
                shell.SHParseDisplayName(str(path),None,c.byref(pidl),0,None)
                ids.append(pidl)
            last=c.WinDLL('shell32').ILFindLastID
            last.restype=P
            children=(P*len(files))(*(last(p) for p in ids[1:]))
            shell.SHOpenFolderAndSelectItems(ids[0],len(files),children,0)
        finally:
            for p in ids:c.windll.ole32.CoTaskMemFree(p)

def guid(s):return c.create_string_buffer(uuid.UUID(s).bytes_le)

def call(obj,index,types=(),args=()):
    method=c.cast(obj,c.POINTER(c.POINTER(P)))[0][index]
    return c.WINFUNCTYPE(c.HRESULT,P,*types)(method)(obj,*args)

def recycle(path):
    if path.suffix.lower() not in ('.zip','.pc') or path.is_symlink() or not path.is_file():
        raise ValueError('Недоступный файл')
    op,item=P(),P()
    try:
        ole.CoCreateInstance(guid('3ad05575-8857-4850-9277-11b85bdb8e09'),None,1,
            guid('947aab5f-0a5c-4c13-b4d6-4bf7836fc9f8'),c.byref(op))
        shell.SHCreateItemFromParsingName(str(path.absolute()),None,
            guid('43826d1e-e718-42ee-bc55-a1e261c37bfe'),c.byref(item))
        # IFileOperation, FOFX_RECYCLEONDELETE. Keep Windows prompts enabled.
        call(op,5,[c.c_uint],[0x80000 | 0x400 | 0x4 | 0x10 | 0x4000])
        call(op,18,[P,P],[item,None])
        call(op,21)
        return not path.exists()
    finally:
        for obj in (item,op):
            if obj:call(obj,2)
