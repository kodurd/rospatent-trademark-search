@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo Поиск товарных знаков Роспатента
echo.

python -c "import fastapi, uvicorn, websockets, multipart" 2>nul
if errorlevel 1 (
    echo Устанавливаю зависимости...
    python -m pip install -r requirements.txt
    echo.
)

start "" "http://127.0.0.1:8731"
echo Сервер: http://127.0.0.1:8731
echo Закройте это окно, чтобы остановить.
echo.

python app.py
pause