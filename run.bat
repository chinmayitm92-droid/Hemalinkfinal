@echo off
cd /d "%~dp0"
python -m pip install -r requirements.txt || goto fail
start "" cmd /c "timeout /t 3 >nul & start http://127.0.0.1:5000"
python app.py
:fail
pause
