@echo off
setlocal
cd /d "%~dp0"
python -m ai_office.portal --db office.db --open
if errorlevel 1 pause
