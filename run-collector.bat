@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

set "PY_CMD="
py -3 -c "import sys; assert sys.version_info >= (3, 9)" >nul 2>&1
if not errorlevel 1 (
    set "PY_CMD=py -3"
    goto :check_config
)

if exist "%LOCALAPPDATA%\Python\bin\python.exe" (
    "%LOCALAPPDATA%\Python\bin\python.exe" -c "import sys; assert sys.version_info >= (3, 9)" >nul 2>&1
    if not errorlevel 1 (
        set "PY_CMD=%LOCALAPPDATA%\Python\bin\python.exe"
        goto :check_config
    )
)

python -c "import sys; assert sys.version_info >= (3, 9)" >nul 2>&1
if not errorlevel 1 (
    set "PY_CMD=python"
    goto :check_config
)

echo.
echo [안내] Python 3.9 이상이 설치되어 있지 않거나 PATH에 등록되지 않았습니다.
echo 1. https://www.python.org/downloads/ 에서 Python 최신 버전을 내려받으세요.
echo 2. 설치 화면 맨 아래의 "Add python.exe to PATH" 에 반드시 체크하고 설치하세요.
echo 3. 설치가 끝난 뒤 이 파일(run-collector.bat)을 다시 더블클릭해 주세요.
echo.
pause
exit /b 1

:check_config
if not exist "%~dp0sites.json" (
    echo.
    echo [안내] 아직 초기 설정이 되어 있지 않습니다.
    echo 먼저 open-settings.bat 을 더블클릭해 직무와 채용 사이트를 등록해 주세요.
    echo.
    pause
    exit /b 1
)

echo.
echo 채용공고 수집과 브리핑 생성을 시작합니다...
"%PY_CMD%" "%~dp0job_collector.py" run --agent cli
echo.
echo 결과는 output 폴더 안에 YYYY-MM-DD_채용브리핑.md 파일로 저장됩니다.
pause
