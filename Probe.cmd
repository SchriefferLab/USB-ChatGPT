@echo off
pushd "%~dp0" || exit /b 2
start "" /wait "USB-ChatGPT-local.exe" /probe
if errorlevel 1 echo Probe failed. Check USB tethering and phone proxy.
type Probe.log
popd
pause
