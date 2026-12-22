@echo off
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    .venv\Scripts\python.exe -m pip install -r backend\requirements.txt
)

if not exist ".env" copy ".env.example" ".env" >nul

echo Backend: http://127.0.0.1:8000/demo
echo Swagger: http://127.0.0.1:8000/docs
.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --port 8000
pause
