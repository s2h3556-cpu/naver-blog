@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
if exist ".venv\Scripts\python.exe" goto install
python -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>&1
if errorlevel 1 goto launcher
python -m venv .venv || goto fail
goto install
:launcher
py -3 -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>&1 || goto missing
py -3 -m venv .venv || goto fail
:install
".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto fail
".venv\Scripts\python.exe" -B -X utf8 setup_blog.py || goto fail
if /i "%~1"=="--device" (
    ".venv\Scripts\python.exe" -B -X utf8 setup_device.py %2 %3
    if errorlevel 1 exit /b 1
)
echo 설치 완료. blog.cmd로 설정과 작성기를 엽니다.
if /i not "%~1"=="--quiet" if /i not "%~1"=="--device" pause
exit /b 0
:missing
echo Python 3.11 이상과 Tcl/Tk를 설치한 뒤 다시 실행하세요.
:fail
echo 설치를 완료하지 못했습니다. 위의 오류를 확인하세요.
if /i not "%~1"=="--quiet" if /i not "%~1"=="--device" pause
exit /b 1
