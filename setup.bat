@echo off
rem Prepares the project on a new Windows computer. See tools\install.py. macOS, Linux: setup.sh
setlocal
cd /d "%~dp0"
for %%P in ("py -3.14" "py -3.13" "py -3.12" "py -3" "python") do call :try %%~P && goto :found
echo Python 3.12 or newer was not found. Help: documentation\00-getting-started.md
exit /b 1

:found
%PYTHON% tools\install.py %*
exit /b %ERRORLEVEL%

:try
%* -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>nul || exit /b 1
set "PYTHON=%*"
exit /b 0
