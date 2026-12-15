@echo off
rem Open the Arabic status page of the last run.
cd /d "%~dp0.."
".venv\Scripts\python.exe" windows\status.py
start "" "logs\status.html"
