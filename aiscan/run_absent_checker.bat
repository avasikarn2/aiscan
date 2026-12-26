
@echo off
setlocal

cd /d C:\Users\anuchav\scancheck\aiscan

echo ========================================
echo Automatic Absent Checker
echo Started: %date% %time%
echo ========================================

C:\Users\anuchav\scancheck\Scripts\python.exe manage.py check_absent

if errorlevel 1 (
    echo ERROR: Absent Checker failed.
) else (
    echo SUCCESS: Absent Checker completed.
)

echo Finished: %date% %time%

endlocal
