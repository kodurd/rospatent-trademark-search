@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo Trademark search for Rospatent
echo.

python -c "import fastapi, uvicorn, websockets, multipart" 2>nul
if errorlevel 1 (
    echo Installing dependencies...
    python -m pip install -r requirements.txt
    echo.
)

start "" "http://127.0.0.1:8731"
echo Server: http://127.0.0.1:8731
echo Close this window to stop.
echo.

python app.py
pause