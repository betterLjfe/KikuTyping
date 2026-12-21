@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
set "PYTHONDONTWRITEBYTECODE=1"
set "PY=apps\kikusync\.venv\Scripts\python.exe"
if not exist "%PY%" (
  python -m venv --system-site-packages apps\kikusync\.venv || exit /b 1
)
"%PY%" -c "import fastapi, sqlalchemy, uvicorn, httpx, zstandard, keyring, genanki, vosk" 2>nul
if errorlevel 1 (
  "%PY%" -m pip install -r apps\server\requirements.txt keyring || exit /b 1
)
if /i "%~1"=="serve" if not exist apps\web\dist\index.html (
  call npm --prefix apps\web run build || exit /b 1
)
"%PY%" scripts\local.py %*
