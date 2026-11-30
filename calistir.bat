@echo off
chcp 65001 >nul
cd /d "%~dp0"
python tarama.py %*
echo.
echo Raporlar "raporlar" klasorunde.
pause
