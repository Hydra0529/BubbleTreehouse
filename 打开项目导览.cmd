@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\open-showcase.ps1"
if errorlevel 1 pause
