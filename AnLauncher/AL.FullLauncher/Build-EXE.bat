@echo off
setlocal
title Build - AnLauncher
cd /d "%~dp0"
where dotnet >nul 2>nul
if errorlevel 1 (
  echo .NET SDK not found. Install: https://dotnet.microsoft.com/download/dotnet/
  pause
  exit /b 1
)
echo Publishing self-contained Windows x64 EXE...
dotnet publish "AL.FullLauncher.csproj" -c Release -r win-x64 --self-contained true -p:PublishSingleFile=true -p:IncludeNativeLibrariesForSelfExtract=true -p:EnableCompressionInSingleFile=true -p:DebugType=None -p:DebugSymbols=false -o "%~dp0publish"
if errorlevel 1 (echo BUILD FAILED.& pause & exit /b 1)
echo.
echo SUCCESS: %~dp0publish\AnLauncher.exe
pause
