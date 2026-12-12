@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo VENV_MISSING: run: uv venv .venv ^& uv pip install --python .venv\Scripts\python.exe -r requirements-build.txt
  exit /b 1
)
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean build.spec
set BUILD_EXIT=%ERRORLEVEL%
echo BUILD_EXIT=%BUILD_EXIT%
exit /b %BUILD_EXIT%
