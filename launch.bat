@echo off
start http://localhost:8743/weather-chart.html
python -m http.server 8743
