@echo off
cd /d "%~dp0"
".authvenv\Scripts\python.exe" -m uvicorn auth_backend.main:app --host 127.0.0.1 --port 8001 --no-proxy-headers --no-access-log
pause
