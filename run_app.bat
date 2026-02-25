@echo off
setlocal
cd /d "%~dp0"

echo ==========================================
echo Starting Gmail Bulk Sender...
echo Folder: %cd%
echo ==========================================

if not exist "venv\Scripts\activate.bat" (
  echo ERROR: venv not found. Run setup first:
  echo   python -m venv venv
  echo   venv\Scripts\activate
  echo   pip install -r requirements.txt
  echo.
  pause
  exit /b 1
)

call "venv\Scripts\activate.bat"

echo Installing/Updating requirements (safe)...
pip install -r requirements.txt

echo Starting Streamlit...
start "" http://localhost:8501
streamlit run app.py --server.port 8501 --server.address localhost

pause