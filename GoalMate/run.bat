@echo off
cd /d "%~dp0"

if not exist "venv\Scripts\python.exe" (
    echo Creating virtual environment...
    python -m venv venv
)

echo Installing dependencies...
venv\Scripts\python.exe -m pip install -r requirements.txt

echo Starting GoalMate Full Stack App...
venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8080 --reload
pause
