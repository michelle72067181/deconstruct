@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title 解构 deconstruct
if not exist ".venv\Scripts\python.exe" (
  echo 请先按 README 配置运行环境。
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -X utf8 server.py --open
if errorlevel 1 pause
