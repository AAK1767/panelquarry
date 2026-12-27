@echo off
python "%~dp0asm-legacy\serve.py" --bundle "%~dp0."
if errorlevel 1 pause
