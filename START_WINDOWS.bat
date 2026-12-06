@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -3.13 -m venv .venv
    if errorlevel 1 goto failed
)
if not exist ".venv\eduquality-ready" (
    ".venv\Scripts\python.exe" -m pip install --no-cache-dir -r requirements.txt
    if errorlevel 1 goto failed
    type nul > ".venv\eduquality-ready"
)
echo EduQuality Analytics: http://127.0.0.1:8000
".venv\Scripts\python.exe" main.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo Не удалось запустить приложение. Проверьте наличие Python 3.13 и сообщение об ошибке.
pause
exit /b 1
