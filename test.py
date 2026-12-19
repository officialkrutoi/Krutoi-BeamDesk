from engine import *
import unittest.mock as mock
with tempfile.TemporaryDirectory(dir='.') as tmp:
    s=Path(tmp)
    folder=s/'Resources/Client'
    folder.mkdir(parents=True)
    (s/'ServerConfig.toml').write_text('[General]\nMap = "/levels/test/info.json" # comment\nMaxPlayers = 4\nMaxCars = 1\nAuthKey = "sample"\n[Misc]\nOther = true\n')
    with mock.patch('engine.running',return_value=None):
        apply(s,'/levels/italy/info.json','pickup',8,3)
        assert config(s)[1]['Map']=='/levels/italy/info.json'
        assert zipfile.ZipFile(folder/CAR).read('model.txt')==b'pickup'
        out=s/'pack.zip'
        export(folder,out,print)
        target=s/'cache'
        assert sync(out,target,True,print)==(0,1,0)
        assert sync(out,target,True,print)==(1,0,0)
        mods(target)[0].write_bytes(b'bad')
        assert sync(out,target,True,print)==(0,1,0)
        apply(s,'/levels/italy/info.json','',4,1)
        assert not (folder/CAR).exists()
        assert 'sample' in (s/'ServerConfig.toml').read_text()
        with zipfile.ZipFile(s/'unsafe.zip','w') as z:z.writestr(MAN,json.dumps({'../evil.zip':'0'*64}))
        try:sync(s/'unsafe.zip',target,True,print)
        except ValueError:pass
        else:raise AssertionError()
print('PASS')
