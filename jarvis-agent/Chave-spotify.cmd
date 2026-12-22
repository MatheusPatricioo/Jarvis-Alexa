@echo off
rem Opens the window to paste the free Spotify app keys. Saved only on D.
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" -m minerva_agent.spotify_key_window
