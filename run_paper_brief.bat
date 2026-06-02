@echo off
setlocal

set "ROOT=%~dp0"
set "SCRIPT=%ROOT%scripts\paper_brief.py"

python "%SCRIPT%"
if errorlevel 1 (
  echo.
  echo Paper brief generation failed.
  pause
  exit /b 1
)

echo.
echo Opening the latest report...
start "" "%ROOT%reports\latest_paper_brief.html"
exit /b 0
