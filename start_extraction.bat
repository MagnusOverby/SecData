@echo off
REM Start ticker extraction in background
REM This will run in a new window that you can minimize

echo ================================================================================
echo Starting Background Ticker Extraction
echo ================================================================================
echo.
echo This will:
echo   - Extract data for 2000 tickers
echo   - Take several days due to SEC rate limiting
echo   - Prevent Windows from sleeping
echo   - Save progress automatically
echo   - Can be resumed if interrupted
echo.
echo Progress will be logged to: extraction_log.txt
echo.
echo You can safely minimize this window and continue working.
echo To stop: Close this window (progress will be saved)
echo.
echo ================================================================================
echo.

REM Change to the directory
cd /d D:\code\SEC_Fundamentals

REM Run with Python
C:\ProgramData\Anaconda3\python.exe extract_all_tickers_background.py

echo.
echo ================================================================================
echo Extraction finished!
echo Check extraction_log.txt for details
echo ================================================================================
pause
