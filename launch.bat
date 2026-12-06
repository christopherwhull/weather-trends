@echo off
start "NOAA Proxy" python proxy.py
start http://localhost:8743/weather-chart.html
python -m http.server 8743
