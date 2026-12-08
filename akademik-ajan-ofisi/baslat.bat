@echo off
chcp 65001 >nul
where claude >nul 2>nul || echo [UYARI] Claude Code bulunamadi. Kurulum: https://claude.com/claude-code
REM Akademik Ajan Ofisi'ni baslatir: http://localhost:8000
cd /d "%~dp0"
if not exist .venv ( py -3 -m venv .venv || python -m venv .venv )
call .venv\Scripts\activate.bat
pip install -q -r requirements.txt
start "" cmd /c "timeout /t 5 >nul & start http://127.0.0.1:8000"
uvicorn backend.server:app --host 127.0.0.1 --port 8000
