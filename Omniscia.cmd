@echo off
rem Point d'entree unique Omniscia : double-cliquer pour tout demarrer.
rem (equivalent : powershell .\scripts\start.ps1)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start.ps1"
if errorlevel 1 pause
