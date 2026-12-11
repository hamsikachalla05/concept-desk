@echo off
REM Starts Concept Desk locally: API on http://localhost:8000, website on http://localhost:5173
cd /d "%~dp0"

if not exist backend\.env (
  copy backend\.env.example backend\.env >nul
  echo Created backend\.env - add TAVILY_API_KEY and GEMINI_API_KEY there, then run this again.
  notepad backend\.env
  exit /b
)
if not exist backend\.venv (
  echo Setting up Python environment...
  py -3 -m venv backend\.venv || python -m venv backend\.venv
  backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
)
if not exist frontend\node_modules (
  echo Installing website packages...
  pushd frontend && call npm install && popd
)

start "Concept Desk API" cmd /k "cd /d %~dp0backend && .venv\Scripts\uvicorn app.main:app --port 8000"
start "Concept Desk website" cmd /k "cd /d %~dp0frontend && npm run dev"
timeout /t 6 >nul
start http://localhost:5173
