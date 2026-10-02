@echo off
rem ============================================================
rem  LoqAI Jarvis - one-click startup (double-click this file)
rem  No manual venv activation, Ollama, backend, or frontend
rem  commands are required.
rem ============================================================
setlocal

rem Project directory = folder containing this BAT file.
set "PROJECT_ROOT=%~dp0"
if "%PROJECT_ROOT:~-1%"=="\" set "PROJECT_ROOT=%PROJECT_ROOT:~0,-1%"

rem Find a Python interpreter for the launcher itself
rem (the backend still runs on the project venv - no activation).
where py >nul 2>nul
if %ERRORLEVEL%==0 (
    set "PY=py -3"
) else (
    set "PY=python"
)

%PY% "%PROJECT_ROOT%\launcher\loqai_launcher.py" %*
set "EXITCODE=%ERRORLEVEL%"

echo.
if %EXITCODE%==0 (
    echo LoqAI launcher finished cleanly.
) else (
    echo LoqAI launcher exited with code %EXITCODE%. See messages above.
)

pause
exit /b %EXITCODE%
