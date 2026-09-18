@echo off
set "BATCH_DIR=%~dp0"
cd /d "%BATCH_DIR%"

set "PYTHON_CMD="
where py >nul 2>nul
if not errorlevel 1 set "PYTHON_CMD=py"
if defined PYTHON_CMD goto python_found

where python >nul 2>nul
if not errorlevel 1 set "PYTHON_CMD=python"
if defined PYTHON_CMD goto python_found

echo [ERROR] Python 3 was not found.
echo Install Python from https://www.python.org/downloads/.
echo Select "Add Python to PATH" during installation.
goto end

:python_found
set "PYTHONUTF8=1"

echo [Setup] Checking required libraries...
%PYTHON_CMD% -m pip install -r requirements.txt --quiet
if errorlevel 1 (
    echo [ERROR] Could not install the required Python libraries.
    goto end
)

if not exist "scripts\codewars_sync.py" (
    echo [ERROR] 'scripts\codewars_sync.py' could not be found!
    echo Please make sure the Python script is inside the 'scripts' folder.
    goto end
)

%PYTHON_CMD% scripts\codewars_sync.py
if errorlevel 1 echo [ERROR] Synchronization could not be completed.

:end
echo Press any key to continue . . .
pause >nul
