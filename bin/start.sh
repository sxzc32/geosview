#!/bin/bash
# GeoView（geosview）前后端启动脚本
#
# 架构：Vue3 前端 vite 构建产物输出 backend/static，由 FastAPI 后端单进程
# 托管（静态 + /api 反代 geos_svr 同端口），故"前后端启动" = 构建前端 + 启动后端。
#
# 用法：
#   bin/start.sh              # 构建前端并启动后端
#   bin/start.sh --no-build   # 跳过前端构建，仅启动后端
set -e

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PIDFILE="$ROOT/run/geosview.pid"
LOGFILE="$ROOT/logs/geosview.log"
mkdir -p run logs

get_port() {
    sed -n 's/^[[:space:]]*web_port[[:space:]]*=[[:space:]]*\([0-9]*\).*/\1/p' \
        etc/svr.cfg | head -1
}

# 已在运行则直接退出
if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
    echo "geosview 已在运行 (pid=$(cat "$PIDFILE"), port=$(get_port))"
    exit 0
fi

# 前端构建（产物 → backend/static）
if [ "$1" != "--no-build" ]; then
    echo "构建前端 (frontend → backend/static) ..."
    (cd frontend && npm run build --silent)
fi

# 启动后端
nohup python3 backend/run.py >> "$LOGFILE" 2>&1 &
echo $! > "$PIDFILE"
sleep 1

if kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
    echo "geosview 启动成功 (pid=$(cat "$PIDFILE"), port=$(get_port), 日志 $LOGFILE)"
else
    echo "geosview 启动失败，日志尾部："
    tail -20 "$LOGFILE"
    exit 1
fi
