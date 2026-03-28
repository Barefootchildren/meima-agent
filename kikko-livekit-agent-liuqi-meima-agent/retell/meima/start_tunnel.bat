@echo off
echo ========================================
echo  美马餐厅 Cloudflare Tunnel 启动脚本
echo ========================================
echo.
echo 确保本地服务器正在运行 (http://localhost:8000)
echo.
echo 启动 Cloudflare Tunnel...
echo.

cloudflared tunnel --url http://localhost:8000

echo.
echo Tunnel 已停止
pause
