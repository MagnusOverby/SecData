@echo off
echo ========================================
echo FAST PIPELINE TEST WITH VERIFICATION
echo ========================================
echo.
echo This will:
echo   1. Run test pipeline (JPM, XOM, AAPL, GOOGL)
echo   2. Verify data quality fixes
echo.
echo Expected fixes:
echo   - GOOGL Q2/Q3 2022 should show ~69B (not 137B/206B)
echo   - GOOGL 2023 10-K should have sale value (not NaN)
echo   - AAPL 2022 should have positive values (not negative)
echo.
pause

echo.
echo ========================================
echo Step 1: Running test pipeline...
echo ========================================
echo.

python test_pipeline_4tickers.py

if errorlevel 1 (
    echo.
    echo ERROR: Test pipeline failed!
    pause
    exit /b 1
)

echo.
echo ========================================
echo Step 2: Verifying fixes...
echo ========================================
echo.

python verify_fixes.py

if errorlevel 1 (
    echo.
    echo ERROR: Verification failed - some issues remain
    pause
    exit /b 1
)

echo.
echo ========================================
echo SUCCESS: All fixes verified!
echo ========================================
echo.
pause
