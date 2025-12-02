#!/bin/bash

echo "========================================="
echo "  X-Trans 重启脚本"
echo "========================================="

# 进入项目目录
cd "$(dirname "$0")"

# 1. 拉取最新代码
echo ""
echo "[1/2] 正在拉取最新代码..."
git pull

if [ $? -ne 0 ]; then
    echo "❌ Git pull 失败，请检查网络或解决冲突"
    exit 1
fi
echo "✓ 代码更新完成"

# 2. 重启服务
echo ""
echo "[2/2] 正在重启服务..."

# 停止占用 5000 端口的进程
PID=$(lsof -ti:5000 2>/dev/null)
if [ -n "$PID" ]; then
    echo "正在停止端口 5000 上的进程 (PID: $PID)..."
    kill $PID 2>/dev/null
    sleep 2
    # 如果还没停止，强制杀死
    if lsof -ti:5000 > /dev/null 2>&1; then
        kill -9 $(lsof -ti:5000) 2>/dev/null
        sleep 1
    fi
fi

# 启动新进程
nohup python app.py > /tmp/xtrans.log 2>&1 &

sleep 2

# 检查是否启动成功（端口 5000 是否被监听）
if lsof -ti:5000 > /dev/null 2>&1; then
    echo "✓ 服务已重启成功"
    echo ""
    echo "日志文件: /tmp/xtrans.log"
    echo "查看日志: tail -f /tmp/xtrans.log"
else
    echo "❌ 服务启动失败，请检查日志"
    cat /tmp/xtrans.log
    exit 1
fi

echo ""
echo "========================================="
echo "  重启完成！"
echo "========================================="
