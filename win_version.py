from pathlib import Path
from version import TITLE, VERSION
from PyInstaller.utils.win32.versioninfo import VSVersionInfo,FixedFileInfo,StringFileInfo,StringTable,StringStruct,VarFileInfo,VarStruct
v=tuple(map(int,VERSION.split('.')))+(0,)*(4-len(VERSION.split(".")))
info=VSVersionInfo(ffi=FixedFileInfo(filevers=v,prodvers=v,OS=0x40004,fileType=1,mask=0x3f,flags=0),
    kids=[StringFileInfo([StringTable('040904b0',[StringStruct(k,v) for k,v in {
        'FileDescription':TITLE,'ProductName':'Krutoi BeamDesk','OriginalFilename':TITLE+'.exe',
        'FileVersion':VERSION,'ProductVersion':VERSION}.items()])]),VarFileInfo([VarStruct('Translation',[1033,1200])])])
Path('build').mkdir(exist_ok=True)
Path('build/version-info.txt').write_text(str(info),'utf8')
