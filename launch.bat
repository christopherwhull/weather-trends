@echo off
cd /d "%~dp0"
start "NOAA Proxy" cmd /k python proxy.py
timeout /t 1 /nobreak >nul
start http://localhost:8743/weather-chart.html
python -m http.server 8743
