@echo off
setlocal
cd /d "%~dp0"

set "PY="
py -3.13 -c "import tkinter" >nul 2>&1 && set "PY=py -3.13"
if not defined PY (
    winget install -e --id Python.Python.3.13 --scope user --accept-package-agreements --accept-source-agreements
    if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" set "PY="%LOCALAPPDATA%\Programs\Python\Python313\python.exe""
)
if not defined PY (
    echo Python 3.13 could not be installed. Install it from python.org, then run Setup.bat again.
    pause
    exit /b 1
)

if exist ".venv" rmdir /s /q ".venv"
%PY% -m venv .venv || goto fail
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt || goto fail

set "CHECK=import tkinter, cv2, numpy, mss, win32api"
".venv\Scripts\python.exe" -c "%CHECK%" >nul 2>&1 && goto done
winget install -e --id Microsoft.VCRedist.2015+.x64 --accept-package-agreements --accept-source-agreements
".venv\Scripts\python.exe" -c "%CHECK%" || goto fail

:done
echo Setup done.
exit /b 0

:fail
if exist ".venv" rmdir /s /q ".venv"
echo Setup failed.
pause
exit /b 1
