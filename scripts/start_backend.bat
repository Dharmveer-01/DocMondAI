@echo off
echo =======================================================
echo          Starting DocMind AI - Backend API
echo =======================================================
echo.

cd backend
if exist "C:\Users\Lenovo\anaconda3\envs\docmind\python.exe" (
    "C:\Users\Lenovo\anaconda3\envs\docmind\python.exe" main.py
) else if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" main.py
) else (
    python main.py
)
