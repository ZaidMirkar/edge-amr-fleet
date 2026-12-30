@echo off
rem Builds the paper and the report. See build.py. macOS, Linux: build.sh
setlocal
cd /d "%~dp0..\.."
set "PYTHON=.venv\Scripts\python.exe"
if not exist "%PYTHON%" set "PYTHON=python"
"%PYTHON%" documentation\latex\build.py %*
exit /b %ERRORLEVEL%
