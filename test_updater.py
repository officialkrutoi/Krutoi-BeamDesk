import hashlib,io,tempfile,zipfile
from pathlib import Path
import updater

buf=io.BytesIO()
with zipfile.ZipFile(buf,'w') as z:z.writestr('BeamDesk.exe',b'MZtest')
raw=buf.getvalue()
item=dict(name='BeamDesk-0.1.2',id=1,expired=False,size_in_bytes=len(raw),digest='sha256:'+hashlib.sha256(raw).hexdigest())
updater.VERSION='0.1.2'
assert updater.asset(item) is None
updater.VERSION='0.1.1'
assert updater.asset(dict(item,expired=True)) is None
assert updater.asset(dict(item,name='BeamDesk-../evil')) is None
a=updater.asset(item)
with tempfile.TemporaryDirectory() as folder:
    exe=updater.unpack(io.BytesIO(raw),a,Path(folder))
    assert exe.read_bytes()==b'MZtest'
    for bad in [raw[:-1],raw+b'!',b'x'+raw[1:]]:
        try:updater.unpack(io.BytesIO(bad),a,Path(folder))
        except ValueError:pass
        else:raise AssertionError
        assert exe.read_bytes()==b'MZtest'
print('PASS')
