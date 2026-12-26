@echo off
cd /d "%~dp0"
echo Starting AI Photo Expert...
echo Leave this window open while you use the site.
echo.
set "LOCAL_PY=%LOCALAPPDATA%\Python\pythoncore-3.15-64\python.exe"
where py >nul 2>&1
if %errorlevel%==0 (
  py -m streamlit run app.py
) else if exist "%LOCAL_PY%" (
  "%LOCAL_PY%" -m streamlit run app.py
) else (
  python -m streamlit run app.py
)
echo.
echo The app stopped. You can close this window.
pause
