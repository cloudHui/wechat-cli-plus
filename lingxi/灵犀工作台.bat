@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"

where python >nul 2>&1
if %errorlevel% neq 0 goto no_python

python -c "import customtkinter, flask, waitress, curl_cffi, cryptography" >nul 2>&1
if %errorlevel% neq 0 (
    echo [Info] Installing dependencies...
    python -m pip install -r requirements.txt customtkinter pystray pillow -i https://pypi.tuna.tsinghua.edu.cn/simple
)

if /i "%~1"=="web" goto do_web
if /i "%~1"=="--web" goto do_web
if /i "%~1"=="tray" goto do_tray

start "" pythonw.exe -X utf8 "%~dp0gui.py"
exit

:do_web
python -X utf8 "%~dp0app.py"
exit /b 0

:do_tray
start "" pythonw.exe -X utf8 "%~dp0desktop.py"
exit /b 0

:no_python
echo ============================================================
echo [Error] Python not found. Please install Python 3.11+.
echo ============================================================
pause
exit /b 1
