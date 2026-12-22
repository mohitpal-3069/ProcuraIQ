@echo off
cd /d "%~dp0"
set "PY=..\..\work\env\Scripts\python.exe"
if exist "%PY%" goto run
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" python -m venv .venv || goto failed
"%PY%" -m pip install -r requirements.txt || goto failed
:run
"%PY%" -m streamlit run app/app.py --server.address 127.0.0.1 --server.headless false --browser.gatherUsageStats false
if not errorlevel 1 exit /b
:failed
echo Check Python installation and the error above.
pause
