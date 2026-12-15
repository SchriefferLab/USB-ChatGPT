@echo off
setlocal
start "" /wait "%~dp0USB-ChatGPT-local.exe" /test
if errorlevel 1 pause
