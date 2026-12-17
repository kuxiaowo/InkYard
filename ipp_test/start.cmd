@echo off
setlocal
cd /d "%~dp0"
echo InkYard Test - http://127.0.0.1:631/
echo Press Ctrl+C in this window to stop the receiver.
call conda run --no-capture-output -n inkyard-test python app.py --open
if errorlevel 1 pause
