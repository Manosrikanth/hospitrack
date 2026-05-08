@echo off
REM Run Django Development Server
cd /d "%~dp0"
.venv\Scripts\python.exe manage.py runserver
pause
