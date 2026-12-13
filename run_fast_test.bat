@echo off
echo ========================================
echo FAST PIPELINE TEST (4 tickers only)
echo ========================================
echo.
echo This will test: JPM, XOM, AAPL, GOOGL
echo Expected time: 30-60 seconds
echo.
pause

python test_pipeline_4tickers.py

if errorlevel 1 (
    echo.
    echo ERROR: Test pipeline failed!
    pause
    exit /b 1
)

echo.
echo ========================================
echo Running comparison...
echo ========================================
echo.

python compare_data_quality.py

echo.
pause
