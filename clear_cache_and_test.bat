@echo off
echo ========================================
echo CLEAR PYTHON CACHE AND RUN TEST
echo ========================================
echo.
echo This will:
echo   1. Delete all .pyc cache files
echo   2. Delete __pycache__ directories
echo   3. Run test pipeline with fresh imports
echo.
pause

echo.
echo Clearing Python cache files...
echo.

REM Delete .pyc files
del /s /q *.pyc 2>nul

REM Delete __pycache__ directories
for /d /r . %%d in (__pycache__) do @if exist "%%d" rd /s /q "%%d"

echo.
echo ✓ Cache cleared
echo.
echo ========================================
echo Running test pipeline...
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
echo Verifying fixes...
echo ========================================
echo.

python verify_fixes.py

if errorlevel 1 (
    echo.
    echo ERROR: Verification failed
    pause
    exit /b 1
)

echo.
echo ========================================
echo SUCCESS!
echo ========================================
echo.
pause
