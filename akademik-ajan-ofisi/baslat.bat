@echo off
REM Akademik Ajan Ofisi'ni baslatir: http://localhost:8000
cd /d "%~dp0"
if not exist .venv ( py -3 -m venv .venv || python -m venv .venv )
call .venv\Scripts\activate.bat
pip install -q -r requirements.txt
start "" http://127.0.0.1:8000
uvicorn backend.server:app --host 127.0.0.1 --port 8000
