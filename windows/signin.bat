@echo off
rem One-time GitHub sign-in so this PC can push the data (a browser window opens; sign in as Abu3safeer).
cd /d "%~dp0.."
git push --dry-run origin HEAD:main
if errorlevel 1 (echo Sign-in failed, try again.) else (echo OK - this PC can push to GitHub now.)
pause
