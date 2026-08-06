@echo off
taskkill /F /IM start_server.exe /T 2>nul
taskkill /F /IM start_client.exe /T 2>nul
echo 已尝试停止 CapsWriter 服务。
timeout /t 3
