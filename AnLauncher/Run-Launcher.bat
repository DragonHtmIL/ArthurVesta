@echo off
setlocal
cd /d "%~dp0"
wscript.exe //B //Nologo "%~dp0Bin\Run-Launcher.vbs" %*
endlocal
