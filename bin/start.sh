#!/bin/bash
# GeoView（geosview）前后端启动脚本
#
# ★ 同样用 env -i 清环境 ——
#   TRAE/IDE 的 LD_LIBRARY_PATH 里注入了 modules/ai-agent/ 的旧 libstdc++，
#   Python/node 也会被它污染。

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
    (cd frontend && env -i HOME="$HOME" PATH=/usr/bin:/bin:/usr/local/bin npm run build --silent)
fi

# 启动后端 — 用 setsid 使进程成为独立 session leader，避免 TRAE 终端会话切换时被 SIGHUP 干掉
unset LD_LIBRARY_PATH
setsid env -i HOME="$HOME" PATH=/usr/local/bin:/usr/bin:/bin \
    python3 backend/run.py >> "$LOGFILE" 2>&1 < /dev/null &
echo $! > "$PIDFILE"
sleep 2

if kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
    echo "geosview 启动成功 (pid=$(cat "$PIDFILE"), port=$(get_port), 日志 $LOGFILE)"
else
    echo "geosview 启动失败，日志尾部："
    tail -20 "$LOGFILE"
    exit 1
fi
