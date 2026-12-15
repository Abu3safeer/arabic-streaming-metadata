@echo off
rem Run one full cycle now in this window: pull, scrape all platforms, build site, commit, push.
chcp 65001 >nul
cd /d "%~dp0.."
".venv\Scripts\python.exe" windows\cycle.py %*
pause
