
import os
import re
import sys
import winreg
from pathlib import Path

def steam_roots():
    for hive, key, value in (
        (winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam', 'SteamPath'),
        (winreg.HKEY_LOCAL_MACHINE, r'Software\WOW6432Node\Valve\Steam', 'InstallPath'),
        (winreg.HKEY_LOCAL_MACHINE, r'Software\Valve\Steam', 'InstallPath'),
    ):
        try:
            with winreg.OpenKey(hive, key) as handle:
                raw, _ = winreg.QueryValueEx(handle, value)
                if isinstance(raw, str) and raw:
                    yield Path(raw)
        except OSError:
            pass
    for v in ('ProgramFiles(x86)', 'ProgramFiles'):
        if os.getenv(v):
            yield Path(os.environ[v])/'Steam'

def discover(saved, process_path):
    appdata = Path(os.environ['APPDATA'])
    local = Path(os.environ['LOCALAPPDATA'])
    home = Path.home()
    portable = Path(sys.executable).parent if getattr(sys, 'frozen', False) else Path(__file__).parent
    places = [portable, Path.cwd(), home/'Desktop', home/'Documents', home/'Downloads']
    if os.getenv('OneDrive'):
        one = Path(os.environ['OneDrive'])
        places += [one/'Desktop', one/'Рабочий стол', one/'Documents']
    steam_libs = []
    for path in steam_roots():
        steam_libs.append(path)
        vdf = path/'steamapps/libraryfolders.vdf'
        try:
            if vdf.stat().st_size <= 1024*1024:
                for value in re.findall(r'(?im)^\s*"path"\s+"([^"]+)"', vdf.read_text('utf-8-sig')):
                    steam_libs.append(Path(value.replace('\\\\', '\\')))
        except (OSError, UnicodeError):
            pass
    # Fixed-depth common Windows layout, not a drive scan.
    for drive in 'CDEFGHIJKLM':
        stem = Path(drive + ':/')
        steam_libs += [stem/'SteamLibrary', stem/'Steam']
    def pick(key, exe, marker, candidates):
        old = saved.get(key, '')
        if old and marker(Path(old)):
            return str(Path(old))
        active = None
        if exe:
            try: active = process_path(exe)
            except OSError: pass
        for p in ([active] if active else []) + candidates:
            try:
                if marker(p): return str(p.resolve())
            except OSError: pass
        return old
    def has(*names):
        return lambda p: all((p/n).is_file() for n in names)
    games = [p/'steamapps/common/BeamNG.drive' for p in steam_libs]
    games += [p/'BeamNG.drive' for p in places] + [portable]
    game = pick('game', 'BeamNG.drive.exe', has('BeamNG.drive.exe'), games)
    userroot = local/'BeamNG/BeamNG.drive'
    profiles = [userroot/'current', local/'BeamNG.drive/current']
    if game:
        g = Path(game)
        startup = g/'startup.ini'
        try:
            if startup.stat().st_size <= 256*1024:
                m = re.search(r'(?im)^\s*UserPath\s*=\s*(.+?)\s*$',startup.read_text('utf-8-sig'))
                if m:
                    value = m[1].strip().strip('"')
                    if not value.startswith(';'):
                        p = Path(os.path.expandvars(value))
                        p = p if p.is_absolute() else g/p
                        profiles = [p/'current', p] + profiles
        except (OSError, UnicodeError):
            pass
        profiles += [g/'userpath/current', g/'userpath']
    profiles += [p/'BeamNG.drive' for p in (home/'Documents',)]
    def is_profile(p):
        return p.is_dir() and any((p/n).exists() for n in ('settings', 'mods', 'beamng.log'))
    launcher_names = ('BeamMP-Launcher', 'BeamMP Launcher', 'BeamMP')
    launchers = [appdata/'BeamMP-Launcher', local/'BeamMP-Launcher', local/'Programs/BeamMP-Launcher']
    launchers += [p/name for p in places for name in launcher_names] + [portable]
    launcher = pick('launcher', 'BeamMP-Launcher.exe', has('BeamMP-Launcher.exe','Launcher.cfg'), launchers)
    server_names = ('BeamMP-Server', 'BeamMP Server', 'BeamMP', 'BeamDesk', 'Server')
    servers = [p/name for p in places+[appdata,local] for name in server_names] + [portable]
    servers += [p for p in places]
    for base in places:
        try:
            # One level only, capped; look for actual program and config together.
            from itertools import islice
            servers.extend(p for p in islice(base.iterdir(), 256) if p.is_dir())
        except OSError: pass
    cfg = has('BeamMP-Server.exe','ServerConfig.toml')
    server = pick('server', 'BeamMP-Server.exe', cfg, servers)
    return dict(game=game, profile=pick('profile',None,is_profile,profiles),
                launcher=launcher, server=server)
