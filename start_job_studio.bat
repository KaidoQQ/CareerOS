@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PYTHON=python"
if exist ".venv\Scripts\python.exe" set "PYTHON=.venv\Scripts\python.exe"
"%PYTHON%" -c "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)"
if errorlevel 1 (
  echo CareerOS needs Python 3.11 or newer. Check Python and .venv.
  goto failed
)
"%PYTHON%" -c "from importlib.metadata import version; from packaging.requirements import Requirement; import sys; sys.exit(any(version(r.name) not in r.specifier for r in map(Requirement,open('requirements.txt',encoding='utf-8'))))"
if errorlevel 1 (
  echo Check dependencies with "%PYTHON%" -m pip install -r requirements.txt
  goto failed
)
if /i "%~1"=="--accounts" (
  "%PYTHON%" -m job_studio.accounts serve
) else (
  if not exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" if not exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" if not exist "%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe" (
    echo Chrome was not found in standard locations. Install Google Chrome for visible application forms.
    echo CareerOS will still start. Browsing saved vacancies does not require Chrome.
  )
  "%PYTHON%" -m job_studio.server %*
)
if not errorlevel 1 exit /b 0
echo CareerOS stopped unexpectedly. See the error above.
:failed
pause
exit /b 1
