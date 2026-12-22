@echo off
rem Starts Minerva as a desktop app: tray icon near the clock + avatar window, no console.
rem Logs go to LOG_DIRECTORY\minerva-desktop.log.
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" -m minerva_agent.desktop_main
