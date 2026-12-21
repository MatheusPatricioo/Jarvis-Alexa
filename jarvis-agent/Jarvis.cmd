@echo off
rem Starts Jarvis as a desktop app: tray icon near the clock + avatar window, no console.
rem Logs go to LOG_DIRECTORY\jarvis-desktop.log.
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" -m jarvis_agent.desktop_main
