@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
start "" "%~dp0runtime\bin\pythonw.exe" "%~dp0start.py"
