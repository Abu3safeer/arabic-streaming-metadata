@echo off
rem Install / update the scraper for this Windows user (no admin). Double-click.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
pause
