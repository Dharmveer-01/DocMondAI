@echo off
echo =======================================================
echo          DocMind AI - Environment Setup Script
echo =======================================================
echo.

:: 1. Check Python
echo [1/4] Checking Python installation...
python --version >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] Python not found in PATH!
    echo Please ensure Python 3.10+ is installed.
    pause
    exit /b 1
)
echo Python detected.

:: 2. Setup Virtual Environment
echo [2/4] Setting up Python virtual environment...
if not exist "backend\.venv" (
    python -m venv backend\.venv
    echo Virtual environment created at backend\.venv
) else (
    echo Virtual environment already exists at backend\.venv
)

:: 3. Install Python Dependencies
echo [3/4] Installing backend dependencies...
call backend\.venv\Scripts\activate.bat
pip install --upgrade pip
pip install -r backend\requirements.txt
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] Failed to install backend dependencies!
    pause
    exit /b 1
)

:: 4. Install Node Dependencies
echo [4/4] Installing frontend dependencies...
cd frontend
npm install
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] Failed to install frontend dependencies!
    cd ..
    pause
    exit /b 1
)
cd ..

echo.
echo =======================================================
echo Setup complete! Run scripts\pull_models.bat to fetch Ollama model.
echo =======================================================
pause
