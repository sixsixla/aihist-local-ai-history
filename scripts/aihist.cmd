@echo off
setlocal
set "REPO_ROOT=%~dp0.."
set "PYTHONPATH=%REPO_ROOT%\src;%PYTHONPATH%"
py -m aihist %*
exit /b %ERRORLEVEL%
