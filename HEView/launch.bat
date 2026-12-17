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
if errorlevel 1 set "FFMPEG_MISSING=1" else set "FFMPEG_MISSING="

py -3 -c "import importlib.util,sys; sys.exit(0 if all(importlib.util.find_spec(m) for m in ('PIL','pillow_heif','tkinterdnd2')) else 1)" >nul 2>&1
if errorlevel 1 set "PY_PACKAGES_MISSING=1" else set "PY_PACKAGES_MISSING="

if defined FFMPEG_MISSING echo FFmpeg is missing.
if defined PY_PACKAGES_MISSING echo Python support packages are missing ^(Pillow, pillow-heif, tkinterdnd2^).
if not defined FFMPEG_MISSING if not defined PY_PACKAGES_MISSING goto run_app

echo.
set /p INSTALL_ALL=Download/install missing components now? [Y/N]:
if /I not "%INSTALL_ALL%"=="Y" goto components_skipped

if defined FFMPEG_MISSING call :install_ffmpeg
if errorlevel 1 goto components_failed
if defined PY_PACKAGES_MISSING call :install_python_packages
if errorlevel 1 goto components_failed
goto run_app

:install_ffmpeg
echo.
echo Downloading and installing FFmpeg. Please wait...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Tools\download_ffmpeg.ps1"
if errorlevel 1 (
    echo FFmpeg installation did not finish successfully.
    exit /b 1
)
if exist "%~dp0Tools\ffmpeg\ffmpeg.exe" set "PATH=%~dp0Tools\ffmpeg;%PATH%"
if exist "%~dp0Tools\ffmpeg\bin\ffmpeg.exe" set "PATH=%~dp0Tools\ffmpeg\bin;%PATH%"
exit /b 0

:install_python_packages
echo.
echo Installing Pillow, pillow-heif, and tkinterdnd2. Please wait...
py -3 -m pip install pillow pillow-heif tkinterdnd2
if errorlevel 1 (
    echo Python support package installation did not finish successfully.
    exit /b 1
)
exit /b 0

:components_skipped
echo Skipping missing components. The app will start; some features may be unavailable.
echo.
goto run_app

:components_failed
echo Component installation failed. The app will start if possible.
echo.

:run_app
py -3 Converter.py
if errorlevel 1 pause
