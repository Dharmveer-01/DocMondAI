@echo off
echo =======================================================
echo          DocMind AI - Pull Ollama Local Model
echo =======================================================
echo.

ollama --version >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] Ollama is not installed or not in system PATH!
    echo Download and install Ollama for Windows from: https://ollama.ai/download
    pause
    exit /b 1
)

echo Pulling recommended CPU quantized model: qwen2.5:3b (~1.9 GB)...
ollama pull qwen2.5:3b

echo.
echo Model downloaded successfully! You can verify with 'ollama list'.
pause
