@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"

where python >nul 2>&1
if errorlevel 1 goto no_python

if not exist ".venv\Scripts\python.exe" goto init_venv

if /i "%~1"=="build" goto do_build
if /i "%~1"=="--build" goto do_build
if /i "%~1"=="cli" goto do_cli
if /i "%~1"=="--cli" goto do_cli
if /i "%~1"=="run" goto do_run

start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0gui.py"
exit /b 0

:do_cli
call ".venv\Scripts\python.exe" scripts\menu.py
exit /b 0

:do_run
call ".venv\Scripts\python.exe" auto_summary.py
exit /b 0

:do_build
call ".venv\Scripts\python.exe" scripts\build.py
exit /b 0

:init_venv
echo [Setup] Initializing virtual environment...
python -m venv .venv
call ".venv\Scripts\activate.bat"
pip install -e . -i https://pypi.tuna.tsinghua.edu.cn/simple
pip install customtkinter flask waitress curl_cffi cryptography qrcode mini-racer opencv-python numpy -i https://pypi.tuna.tsinghua.edu.cn/simple
start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0gui.py"
exit /b 0

:no_python
echo ============================================================
echo [Error] Python not found. Please install Python 3.10+.
echo ============================================================
pause
exit /b 1
