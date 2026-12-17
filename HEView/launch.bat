@echo off
cd /d "%~dp0"

py -3 --version >nul 2>&1
if errorlevel 1 (
    echo Python 3 was not found. Install Python 3, then run this file again.
    echo During Python setup, enable "Add Python to PATH" if that option appears.
    pause
    exit /b 1
)

set "LOCAL_FFMPEG=%~dp0Tools\FFmpeg"
if exist "%LOCAL_FFMPEG%\ffmpeg.exe" set "PATH=%LOCAL_FFMPEG%;%PATH%"
if exist "%LOCAL_FFMPEG%\bin\ffmpeg.exe" set "PATH=%LOCAL_FFMPEG%\bin;%PATH%"
if exist "%~dp0Tools\ffmpeg\ffmpeg.exe" set "PATH=%~dp0Tools\ffmpeg;%PATH%"
if exist "%~dp0Tools\ffmpeg\bin\ffmpeg.exe" set "PATH=%~dp0Tools\ffmpeg\bin;%PATH%"
for /d %%D in ("%~dp0Tools\*") do (
    if exist "%%~fD\ffmpeg.exe" set "PATH=%%~fD;%PATH%"
    if exist "%%~fD\bin\ffmpeg.exe" set "PATH=%%~fD\bin;%PATH%"
)
where ffmpeg >nul 2>&1
if errorlevel 1 (
    echo FFmpeg executable was not found. Put the Windows build's ffmpeg.exe in Tools\FFmpeg\ or its bin folder.
    echo The FFmpeg source-code folder alone cannot run the viewer or converter.
    echo You can still open the app, but video preview and conversion will be unavailable.
    echo.
)
goto check_python_packages

:check_python_packages
py -3 -c "import importlib.util,sys; sys.exit(0 if all(importlib.util.find_spec(m) for m in ('PIL','pillow_heif','tkinterdnd2')) else 1)" >nul 2>&1
if errorlevel 1 goto ask_install
goto run_app

:ask_install
echo Some optional support packages are missing.
echo Installing them enables HEIC/HEIF viewing and drag-and-drop.
set /p INSTALL_SUPPORT=Install the missing packages now? [Y/N]: 
if /I "%INSTALL_SUPPORT%"=="Y" goto install_support
echo Skipping installation. The app will start; some features will be unavailable.
goto run_app

:install_support
echo Installing Pillow, pillow-heif, and tkinterdnd2. Please wait...
py -3 -m pip install pillow pillow-heif tkinterdnd2
if errorlevel 1 (
    echo Installation did not finish. Check your internet connection and try again.
    echo You can install later with: py -3 -m pip install pillow pillow-heif tkinterdnd2
    pause
)

:run_app
py -3 Converter.py
if errorlevel 1 pause
