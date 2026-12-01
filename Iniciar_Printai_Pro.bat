@echo off
cd /d "%~dp0"
if exist "dist\PrintaiPro\PrintaiPro.exe" (
    start "" "dist\PrintaiPro\PrintaiPro.exe" %*
) else (
    start "" "venv\Scripts\pythonw.exe" "main.py" %*
)

