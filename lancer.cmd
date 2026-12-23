@echo off
chcp 65001 >nul
if not defined RVC_DIR set "RVC_DIR=C:\RVC"
set "PY=%RVC_DIR%\.venv\Scripts\python.exe"
if not exist "%PY%" (echo RVC n'est pas installé dans %RVC_DIR%. Lance d'abord rvc-voice-changer.cmd. & pause & exit /b 1)
"%PY%" -c "import customtkinter" 2>nul || "%PY%" -m pip install "customtkinter>=5.2,<6"
"%PY%" "%~dp0app.py" || pause
