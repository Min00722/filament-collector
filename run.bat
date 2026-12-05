@echo off
rem Filament collector launcher (Windows). Example: run.bat run -n 20 --loop
rem In PowerShell, type .\run.bat instead of run.bat
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>nul && (py -3 -m fcollect %*) || (python -m fcollect %*)
