@echo off
setlocal
cd /d "%~dp0"
"runtime\bin\python.exe" install.py
pause
