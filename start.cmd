@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0" || goto error

set "VENV_PY=.venv\Scripts\python.exe"
set "CHECK=import sys; sys.exit(sys.version_info < (3, 11))"
if exist "%VENV_PY%" goto dependencies

set "PYTHON_CMD=py -3"
%PYTHON_CMD% -c "%CHECK%" >nul 2>&1 && goto create
set "PYTHON_CMD=python"
%PYTHON_CMD% -c "%CHECK%" >nul 2>&1 || goto missing

:create
echo Создаю окружение Python...
%PYTHON_CMD% -m venv .venv || goto error

:dependencies
"%VENV_PY%" -c "%CHECK%" >nul 2>&1 || goto missing
"%VENV_PY%" -c "import flask, waitress" >nul 2>&1 && goto launch
echo Устанавливаю библиотеки...
"%VENV_PY%" -m pip install -r requirements.txt || goto error

:launch
"%VENV_PY%" -m zal || goto error
exit /b 0

:missing
echo Для запуска нужен Python 3.11 или новее. Проверьте установку Python и папку .venv.
:error
echo Не удалось запустить сервис.
pause
exit /b 1
