@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo 正在启动 CapsWriter-Offline ...
echo.

REM 先启动服务端（最小化到托盘）
start "" "start_server.exe"
echo [1/2] 服务端已启动，等待就绪 ...
timeout /t 3 /nobreak >nul

REM 再启动客户端（最小化到托盘）
start "" "start_client.exe"
echo [2/2] 客户端已启动。
echo.
echo 两个程序已最小化到系统托盘，右键托盘图标可操作。
timeout /t 2 /nobreak >nul
exit
