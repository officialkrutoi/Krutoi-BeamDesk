$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$env:PYTHONPATH="$PWD\buildtools"
$title = python -c "from version import TITLE; print(TITLE)"
if ($LASTEXITCODE -or !$title) { throw 'Version unavailable' }
$out = "..\..\outputs\$title"
python win_version.py
if ($LASTEXITCODE) { throw 'Version resource failed' }
python -m PyInstaller --version-file "$PWD\build\version-info.txt" --clean --noconfirm --onefile --windowed --distpath $out --specpath build --name $title BeamDesk.py
if ($LASTEXITCODE) { throw 'Build failed' }
