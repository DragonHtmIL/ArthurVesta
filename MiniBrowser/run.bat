@echo off
cd /d "%~dp0"

if not exist "%~dp0System\run.py" (
    echo Could not find the MiniBrowser entry point at System\run.py.
    pause
    exit /b 1
)

if not exist "%~dp0System\check_requirements.py" (
    echo Could not find the dependency checker at System\check_requirements.py.
    pause
    exit /b 1
)

where py.exe >nul 2>nul
if not errorlevel 1 (
    py.exe -3 --version >nul 2>nul
    if errorlevel 1 goto python_missing
    py.exe -3 "%~dp0System\check_requirements.py"
    if errorlevel 1 goto requirements_error
    where pyw.exe >nul 2>nul
    if not errorlevel 1 (
        start "MiniBrowser" pyw.exe -3 "%~dp0System\run.py"
    ) else (
        start "MiniBrowser" py.exe -3 "%~dp0System\run.py"
    )
    exit /b 0
)

where python.exe >nul 2>nul
if not errorlevel 1 (
    python.exe "%~dp0System\check_requirements.py"
    if errorlevel 1 goto requirements_error
    where pythonw.exe >nul 2>nul
    if not errorlevel 1 (
        start "MiniBrowser" pythonw.exe "%~dp0System\run.py"
    ) else (
        start "MiniBrowser" python.exe "%~dp0System\run.py"
    )
    exit /b 0
)

:python_missing
echo Python 3.10 or later was not found.
echo Download Python for Windows: https://www.python.org/downloads/windows/
echo During installation, enable "Add python.exe to PATH".
pause
exit /b 1

:requirements_error
echo Dependency check did not complete. MiniBrowser was not started.
pause
exit /b 1
