@echo off
rem Enrolls (or, with --test, checks) the owner's voice for Jarvis.
cd /d "%~dp0"
".venv\Scripts\python.exe" -m jarvis_agent.voice_enroll %*
pause
