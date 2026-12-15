
@echo off
chcp 65001 >nul
title XT.COM RSI MONITOR

cd /d "%~dp0"

echo =====================================
echo       XT.COM RSI MONITOR
echo =====================================
echo.

py -3.12 rsi_bot.py

echo.
echo =====================================
echo       MONITOR STOPPED
echo =====================================
pause
