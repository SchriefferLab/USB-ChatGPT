@echo off
setlocal
pushd "%~dp0" || exit /b 2
set "CSC=%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" goto failed
"%CSC%" /nologo /target:winexe /platform:x64 /optimize+ /codepage:65001 /win32icon:Link.ico /resource:Tray.ico,Launcher.Tray.ico /r:System.dll /r:System.Core.dll /r:System.Xml.dll /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.Management.dll /out:"..\USB-ChatGPT-local.exe" /r:Microsoft.CSharp.dll Link.cs Windows.cs Main.cs Tests.cs Guard.cs Firewall.cs
if errorlevel 1 goto failed
start "" /wait "..\USB-ChatGPT-local.exe" /test
if errorlevel 1 goto failed
echo Local build and test passed. Open USB-ChatGPT-local.exe in the parent folder.
popd
pause
exit /b 0
:failed
echo Build or test failed. Windows x64 with .NET Framework 4.8 is required.
popd
pause
exit /b 1


