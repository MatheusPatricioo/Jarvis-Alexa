@echo off
rem Starts the installed Minerva (auto-update on). Lives in the install folder, next to
rem current.txt, versions\ and .venv\. A new version downloaded last time is tried first;
rem if it does not start, the previous one opens again. See README "Atualização automática".
cd /d "%~dp0"
set "MINERVA_INSTALL_ROOT=%~dp0"
set /p MINERVA_VERSION=<current.txt
set "PYTHONPATH=%~dp0versions\%MINERVA_VERSION%"
start "" ".venv\Scripts\pythonw.exe" -m jarvis_agent.launcher
