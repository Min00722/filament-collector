@echo off
rem 필라멘트 수집기 실행 (Windows). 예: run.bat run -n 20 --loop
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>nul && (py -3 -m fcollect %*) || (python -m fcollect %*)
