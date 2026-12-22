@echo off
rem Opens the window to paste a free cloud key (Gemini or OpenRouter). Saved only on D.
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" -m minerva_agent.cloud_key_window
