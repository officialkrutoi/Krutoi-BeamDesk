import tempfile, zipfile, shutil
from pathlib import Path
from engine import sync,export,digest
from clientpacks import Packs,difference,combine
from session import cached_name
from unittest.mock import patch

def make(path,value):
    with zipfile.ZipFile(path,'w') as z:z.writestr('vehicles/demo/a.txt',value)
    return path

def quiet(msg):pass

def test():
    with tempfile.TemporaryDirectory(dir='.') as folder:
        root=Path(folder).resolve()
        source=root/'mods';source.mkdir()
        one=make(source/'машина 1.zip','v1')
        two=make(source/'карта.zip','v1')
        loose=make(root/'мод.zip','v2')
        parts=export(source,root/'сборка.zip',quiet,330)
        assert len(parts)==3,len(parts)
        cache=root/'cache';cache.mkdir()
        keep=make(cache/'other.zip','untouched')
        def reject(files):
            try:sync(files,cache,True,quiet)
            except (ValueError,zipfile.BadZipFile):pass
            else:raise AssertionError(files)
            assert list(cache.iterdir())==[keep]
        first=parts[0].read_bytes()
        parts[0].unlink()
        reject([loose,parts[1]])
        parts[0].write_bytes(b'x'+first[1:])
        reject([parts[1],loose])
        parts[0].write_bytes(first)
        conflict=make(root/one.name,'v2')
        reject([loose,parts[1],conflict])
        packs=Packs(root/'client.json')
        saved=lambda files:packs.save('Первый',files,'example.com')
        assert sync([parts[1],parts[2],loose,one],cache,True,quiet,on_ready=saved)==(0,3,0)
        assert sync([parts[1]],cache,True,quiet)==(2,0,0)
        old=packs.items['Первый']
        assert old=={f.name:digest(f) for f in (one,two,loose)}
        assert packs.linked('EXAMPLE.com:30814')=='Первый'
        changed=combine(old,{one.name:digest(conflict)})
        assert list(difference(old,changed))==[one.name]
        assert len(difference(old,{'new.zip':'f'*64}))==4
        packs.save('Копия',changed)
        assert Packs(packs.path).items['Первый']==old
        try:sync([conflict],cache,True,quiet,on_ready=saved)
        except ValueError:pass
        else:raise AssertionError('duplicate')
        assert not (cache/cached_name(conflict.name,digest(conflict))).exists()
        packs.save('Первый',changed,replace=True)
        assert Packs(packs.path).items['Первый']==changed
        assert keep.exists()
        broken=cache/cached_name(one.name,digest(one))
        broken.write_bytes(b'broken')
        in_game=root/'mounted.zip'
        in_game.hardlink_to(broken)
        try:sync([one,loose],cache,True,quiet,on_ready=saved)
        except ValueError:pass
        else:raise AssertionError('failed pack save did not roll back')
        assert broken.samefile(in_game) and broken.read_bytes()==b'broken'
        assert not list(cache.glob('*.bak'))
        assert sync([one],cache,True,quiet)==(0,1,0)
        assert not broken.samefile(in_game) and digest(broken)==digest(one)
        assert next(cache.glob('*.bak')).samefile(in_game)
        print('3 parts, missing/corrupt, conflict, duplicate, merge, rollback and links PASS')
if __name__=='__main__':test()
