@echo off
rem Bấm đúp để chạy 45 kịch bản kiểm thử và mở báo cáo.
rem Thêm --tat-ca để chạy cả test backend và test giao diện:  kiem-thu.cmd --tat-ca
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
"%~dp0.venv\Scripts\python.exe" "%~dp0scripts\kiem_thu.py" %*
if exist "%~dp0reports\bao-cao-kiem-thu.html" start "" "%~dp0reports\bao-cao-kiem-thu.html"
pause
