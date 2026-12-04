@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Building docs/zh/index.html ...
python build.py
echo.
pause
