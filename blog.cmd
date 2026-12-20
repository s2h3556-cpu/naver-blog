@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
if not exist ".venv\Scripts\python.exe" goto missing
if not exist "블로그 운영 설정.json" goto missing
call ".venv\Scripts\activate.bat"
:menu
echo.
echo 1. 블로그 설정 확인
echo 2. 기사 작성기
echo 3. 원문 불러오기
echo 4. 일별 통계 수집 상태
echo 5. 기사 선정 계획
echo 6. 블로그 디자인 시안
echo 7. 서로이웃 도우미
echo 0. 종료
choice /c 12345670 /n /m "선택  "
set "pick=%errorlevel%"
if "%pick%"=="8" exit /b 0
if "%pick%"=="1" start "" ".venv\Scripts\pythonw.exe" -B -X utf8 "블로그 설정 확인.pyw"
if "%pick%"=="2" start "" "기사작성기.html"
if "%pick%"=="3" start "" ".venv\Scripts\pythonw.exe" -B -X utf8 "원문 불러오기.pyw"
if "%pick%"=="4" python -B -X utf8 daily_review.py status
if "%pick%"=="5" python -B -X utf8 newsroom.py plan
if "%pick%"=="6" start "" "index.html"
if "%pick%"=="7" start "" ".venv\Scripts\pythonw.exe" -B -X utf8 "서로이웃 도우미.pyw"
goto menu
:missing
echo setup.cmd를 먼저 실행하세요.
pause
exit /b 1
