@echo off
echo ========================================
echo EDGAR Data Pipeline - Full Run
echo ========================================
echo.
echo Step 1: Running standardization with all fixes...
echo   - Max-abs pick (no double-counting)
echo   - Disaggregation filter
echo   - YTD-to-quarterly conversion
echo   - Proper NaN handling
echo.

python OrderDataFrame.py
if errorlevel 1 (
    echo.
    echo ERROR: Standardization failed!
    pause
    exit /b 1
)

echo.
echo ========================================
echo Step 2: Running data quality comparison...
echo ========================================
echo.

python compare_data_quality.py

echo.
echo ========================================
echo DONE!
echo ========================================
pause
