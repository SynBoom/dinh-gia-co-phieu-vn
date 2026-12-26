@echo off
setlocal
pushd "%~dp0"
set "HOSE_DEPLOYMENT=local"
if not exist ".env" copy /Y ".env.example" ".env" >nul
if not exist ".venv\Scripts\python.exe" (
    where py >nul 2>nul
    if errorlevel 1 (
        python -m venv .venv
    ) else (
        py -3.12 -m venv .venv 2>nul || py -3.11 -m venv .venv 2>nul || python -m venv .venv
    )
    if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -c "import sys; assert sys.version_info [:2] in ((3,11),(3,12))"
if errorlevel 1 goto fail
if not exist ".venv\hose-ready-v3" (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto fail
    echo HOSE V3 > ".venv\hose-ready-v3"
)
".venv\Scripts\python.exe" -m streamlit run app.py --server.address 127.0.0.1
if errorlevel 1 goto fail
popd
exit /b 0
:fail
echo Cannot start. Check Python 3.11 or 3.12 x64 and the installation log above.
pause
popd
exit /b 1
