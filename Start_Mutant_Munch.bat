@echo off
cd /d "%~dp0"
py -3 -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
if not errorlevel 1 (
  py -3 app.py --demo
) else (
  python -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
  if errorlevel 1 (
    echo Python 3.10 or later is required. Install Python and run this file again.
  ) else (
    python app.py --demo
  )
)
pause
