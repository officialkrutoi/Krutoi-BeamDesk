"""Cross-platform archive and preset tests. Never use live profile/config."""
import os, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.t=Path(self.temp.name)
        os.environ['APPDATA']=os.environ['LOCALAPPDATA']=str(self.t)
        import plainmods as m
        self.m=m
        self.staged=self.t/'staging'
        self.src=self.t/'source';self.src.mkdir()
    def write(self,name,members,folder=None):
        p=(folder or self.src)/name
        with zipfile.ZipFile(p,'w') as z:
            for n,body in members:z.writestr(n,body)
        return p
    def test_map(self):
        repo=[SimpleNamespace(key='keep.zip',active=True),SimpleNamespace(key='later.zip',active=False)]
        f=self.m.needs_apply
        old='/levels/akagi/info.json';new='/levels/midgeline/info.json'
        self.assertTrue(f(old,new,{'keep.zip'},repo))
        self.assertTrue(f(old,old,{'keep.zip','later.zip'},repo))
        self.assertFalse(f(old,old,{'keep.zip'},repo))
    def test_copy_two_and_duplicate(self):
        a=self.write('Новая карта.zip',[('levels/midgeline/info.json','{}')])
        b=self.write('Новая машина.ZIP',[('vehicles/auto/info.json','{}')])
        m=self.m;self.assertEqual(m.route([a,b]),'mod')
        result=m.stage_mods([a,b,a],self.staged,{},set)
        self.assertEqual(result,{a.name.lower(),b.name.lower()})
        self.assertEqual(a.read_bytes(),(self.staged/a.name).read_bytes())
        self.assertEqual(b.read_bytes(),(self.staged/b.name).read_bytes())
        moved=self.staged/a.name
        m.stage_mods([a],self.staged,m.catalog_names([moved]),set)
        a.unlink();b.unlink()
        self.assertTrue(moved.is_file())
    def test_existing_collision_and_conflicting_selection(self):
        a=self.write('map.zip',[('levels/a/info.json','a')])
        other=self.t/'other';other.mkdir()
        b=self.write('MAP.ZIP',[('levels/a/info.json','b')],other)
        m=self.m
        for items,known in (([a,b],{}),([b],m.catalog_names([a]))):
            with self.assertRaises(ValueError):m.stage_mods(items,self.staged,known,set)
            self.assertFalse(self.staged.exists())
    def test_pack_and_mixed_rejected(self):
        a=self.write('map.zip',[('levels/a/info.json','{}')])
        b=self.write('pack.zip',[('beamdesk.json','{}')])
        self.assertEqual(self.m.route([b]),'pack')
        with self.assertRaises(ValueError):self.m.route([a,b])
        with self.assertRaises(ValueError):self.m.stage_mods([b],self.staged,{},set)
        self.assertFalse(self.staged.exists())
    def test_unsafe_rollback(self):
        m=self.m
        a=self.write('map.zip',[('levels/a/info.json','{}')])
        for member in ('../escape.lua','C:/x','levels/a/../../escape.lua','vehicles/CON/info.json'):
            b=self.write('bad.zip',[('levels/b/info.json','{}'),(member,'bad')])
            with self.assertRaises(ValueError):m.stage_mods([a,b],self.staged,{},set)
            self.assertFalse(self.staged.exists())
        b.write_bytes(b'bad')
        with self.assertRaises(ValueError):m.stage_mods([a,b],self.staged,{},set)
        self.assertFalse(self.staged.exists())
        def fail(keys):raise OSError('fixture draft failure')
        with self.assertRaises(OSError):m.stage_mods([a],self.staged,{},fail)
        self.assertFalse(list(self.staged.iterdir()))
if __name__=='__main__':unittest.main()
