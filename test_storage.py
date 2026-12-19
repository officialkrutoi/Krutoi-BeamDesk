from engine import *
import session as net, storage
from unittest.mock import patch
from types import SimpleNamespace
with tempfile.TemporaryDirectory(dir='.') as tmp:
    t=Path(tmp);mp=t/'game';cache=t/'cache';mp.mkdir();cache.mkdir()
    f=mp/'a.zip'
    with zipfile.ZipFile(f,'w') as z:z.writestr('abc','demo')
    h=digest(f);other=cache/net.cached_name(f.name,h)
    shutil.copyfile(f,other)
    data={f.name:h}
    size=f.stat().st_size
    rows=list(net.inspect_mods(data,cache,[]))
    assert storage.budget(rows,data,{},cache,mp,print)==(0,size)
    assert storage.compact(cache,mp,data,print)==size
    assert f.samefile(other) and storage.compact(cache,mp,data,print)==0
    f.unlink()
    assert digest(other)==h
    f.write_bytes(b'wrong')
    assert storage.compact(cache,mp,data,print)==0 and not f.samefile(other)
    with patch('storage.shutil.disk_usage',return_value=SimpleNamespace(free=storage.GIB+100)):
        try:storage.space((cache,90),(mp,80))
        except OSError as e:print(e)
        else:raise AssertionError()
    with patch('storage.shutil.disk_usage',return_value=SimpleNamespace(free=200)):
        try:storage.budget(rows,data,{},cache,mp,print)
        except OSError:pass
        else:raise AssertionError()
    assert storage.budget([('a.zip','download',None)],data,{'a.zip':size},cache,mp,print)==(2*size,size)
    print('storage PASS')
