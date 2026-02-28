@echo off
REM ============================================================
REM  Commodity Tracker — Windows Task Scheduler 啟動腳本
REM  每次執行時自動切換到腳本所在目錄，然後呼叫 Python
REM ============================================================

cd /d "%~dp0"

REM ---- 若 Python 不在 PATH，請修改下方為完整路徑 ----
REM 範例: SET PYTHON_EXE=C:\Python312\python.exe
SET PYTHON_EXE=python

echo [%DATE% %TIME%] Starting Commodity Tracker ...

%PYTHON_EXE% main.py

IF %ERRORLEVEL% EQU 0 (
    echo [%DATE% %TIME%] Commodity Tracker completed successfully.
) ELSE (
    echo [%DATE% %TIME%] Commodity Tracker exited with error code %ERRORLEVEL%.
)

exit /b %ERRORLEVEL%
