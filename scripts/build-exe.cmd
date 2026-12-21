@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
set "PYTHONDONTWRITEBYTECODE=1"
python -m pip install -r apps\kikusync\requirements.txt || exit /b 1
python -m PyInstaller --noconfirm --clean --distpath apps\kikusync\build\dist --workpath apps\kikusync\build\work apps\kikusync\KikuSync.spec || exit /b 1
start "" /wait "apps\kikusync\build\dist\KikuSync.exe" --self-test
if errorlevel 1 exit /b 1
if not exist release mkdir release
move /Y apps\kikusync\build\dist\KikuSync.exe release\KikuSync.exe
