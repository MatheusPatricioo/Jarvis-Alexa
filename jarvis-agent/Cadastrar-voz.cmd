@echo off
rem Enrolls (or, with --test, checks) the owner's voice for Minerva.
cd /d "%~dp0"
".venv\Scripts\python.exe" -m minerva_agent.voice_enroll %*
pause
