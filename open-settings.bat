@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

set "PY_CMD="
py -3 -c "import sys; assert sys.version_info >= (3, 9)" >nul 2>&1
if not errorlevel 1 (
    set "PY_CMD=py -3"
    goto :run
)

if exist "%LOCALAPPDATA%\Python\bin\python.exe" (
    "%LOCALAPPDATA%\Python\bin\python.exe" -c "import sys; assert sys.version_info >= (3, 9)" >nul 2>&1
    if not errorlevel 1 (
        set "PY_CMD=%LOCALAPPDATA%\Python\bin\python.exe"
        goto :run
    )
)

python -c "import sys; assert sys.version_info >= (3, 9)" >nul 2>&1
if not errorlevel 1 (
    set "PY_CMD=python"
    goto :run
)

echo.
echo [안내] Python 3.9 이상이 설치되어 있지 않거나 PATH에 등록되지 않았습니다.
echo 1. https://www.python.org/downloads/ 에서 Python 최신 버전을 내려받으세요.
echo 2. 설치 화면 맨 아래의 "Add python.exe to PATH" 에 반드시 체크하고 설치하세요.
echo 3. 설치가 끝난 뒤 이 파일(open-settings.bat)을 다시 더블클릭해 주세요.
echo.
pause
exit /b 1

:run
echo.
echo 브라우저에서 설정 화면을 여는 중입니다...
"%PY_CMD%" "%~dp0job_collector.py" web
if errorlevel 1 (
    echo.
    echo [오류] 설정 화면을 여는 중 문제가 발생했습니다. 위 메시지를 확인해 주세요.
    pause
)
