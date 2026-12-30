@echo off
rem Starts the simulated warehouse and the dashboard, for example: start.bat --robots 8
setlocal
cd /d "%~dp0"
set "PYTHON=.venv\Scripts\python.exe"
if not exist "%PYTHON%" set "PYTHON=python"
"%PYTHON%" -m backend.main dashboard %*
exit /b %ERRORLEVEL%
