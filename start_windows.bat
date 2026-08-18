@echo off
setlocal EnableExtensions
chcp 65001 >nul

rem Always start from this script folder.
set "APP_DIR=%~dp0"
set "VENV_DIR=%APP_DIR%.venv"
set "PYTHON_BIN=%VENV_DIR%\Scripts\python.exe"
set "REQUIREMENTS=%APP_DIR%requirements.txt"
set "APP_FILE=%APP_DIR%app.py"
set "REQ_STAMP=%VENV_DIR%\.requirements.mtime"

cd /d "%APP_DIR%"

rem Some removable/exFAT drives do not record file ownership. If any library or
rem shell integration runs git here, Git may block with "dubious ownership".
rem Keep the exception temporary for this launcher process instead of writing
rem to the user's global Git config.
set "APP_DIR_SAFE=%APP_DIR:~0,-1%"
set "APP_DIR_SAFE=%APP_DIR_SAFE:\=/%"
set "GIT_CONFIG_COUNT=2"
set "GIT_CONFIG_KEY_0=safe.directory"
set "GIT_CONFIG_VALUE_0=%APP_DIR_SAFE%"
set "GIT_CONFIG_KEY_1=safe.directory"
set "GIT_CONFIG_VALUE_1=%APP_DIR_SAFE%/3d_model_annotator_v0.3.0"

if not exist "%APP_FILE%" (
  echo Error: app.py was not found in this folder.
  pause
  exit /b 1
)

if not exist "%REQUIREMENTS%" (
  echo Error: requirements.txt was not found in this folder.
  pause
  exit /b 1
)

if not exist "%PYTHON_BIN%" (
  echo First start: creating Python virtual environment...

  if exist "C:\Users\28595\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe" (
    "C:\Users\28595\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe" -m venv "%VENV_DIR%"
    goto :venv_created
  )

  py -3.12 --version >nul 2>nul
  if not errorlevel 1 (
    py -3.12 -m venv "%VENV_DIR%"
    goto :venv_created
  )

  py -3.11 --version >nul 2>nul
  if not errorlevel 1 (
    py -3.11 -m venv "%VENV_DIR%"
    goto :venv_created
  )

  py -3.10 --version >nul 2>nul
  if not errorlevel 1 (
    py -3.10 -m venv "%VENV_DIR%"
    goto :venv_created
  )

  echo Error: Python 3.10-3.12 was not found.
  echo Please install Python 3.11, then run this file again.
  pause
  exit /b 1
)

:venv_created
if not exist "%PYTHON_BIN%" (
  echo Failed to create virtual environment.
  pause
  exit /b 1
)

for %%I in ("%REQUIREMENTS%") do set "REQ_TIME=%%~tI %%~zI"
set "INSTALLED_REQ_TIME="
if exist "%REQ_STAMP%" (
  set /p INSTALLED_REQ_TIME=<"%REQ_STAMP%"
)

if not "%REQ_TIME%"=="%INSTALLED_REQ_TIME%" (
  echo Checking and installing dependencies...
  "%PYTHON_BIN%" -m pip install --upgrade pip
  if errorlevel 1 (
    echo Failed to upgrade pip.
    pause
    exit /b 1
  )

  "%PYTHON_BIN%" -m pip install -r "%REQUIREMENTS%"
  if errorlevel 1 (
    echo Failed to install dependencies.
    echo If the network is slow, run this file again later.
    pause
    exit /b 1
  )

  >"%REQ_STAMP%" echo %REQ_TIME%
)

if not exist "%PYTHON_BIN%" (
  echo Failed to find the virtual environment Python.
  pause
  exit /b 1
)

if /i "%~1"=="--setup-only" (
  echo Setup completed.
  exit /b 0
)

if /i "%~1"=="--smoke-test" (
  echo Running import smoke test...
  "%PYTHON_BIN%" -c "import PySide6, pyvista, pyvistaqt, trimesh, numpy; from annotator.main_window import MainWindow; print('Smoke test OK')"
  exit /b %ERRORLEVEL%
)

echo Starting 3D model annotation tool...
"%PYTHON_BIN%" "%APP_FILE%"
if errorlevel 1 (
  echo.
  echo The application exited with an error.
  pause
  exit /b 1
)

endlocal
