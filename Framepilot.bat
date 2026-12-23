@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Framepilot
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\launch.ps1"
set "EXITCODE=%ERRORLEVEL%"
if not "%EXITCODE%"=="0" (
  echo.
  echo Framepilot stopped with an error.
  pause
)
exit /b %EXITCODE%
