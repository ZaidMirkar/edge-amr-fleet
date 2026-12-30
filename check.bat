@echo off
rem Runs all tests, style and type checks. See tools\check.py. macOS, Linux: check.sh
setlocal
cd /d "%~dp0"
set "PYTHON=.venv\Scripts\python.exe"
if not exist "%PYTHON%" set "PYTHON=python"
"%PYTHON%" tools\check.py %*
exit /b %ERRORLEVEL%
