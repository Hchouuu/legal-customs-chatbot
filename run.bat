@echo off
setlocal

set "ROOT=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "Set-Location '%ROOT%'; & '.\run.ps1' %*"

endlocal
