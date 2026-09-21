#!/bin/bash
# geosview 停止脚本：优雅终止 backend/run.py 进程
# 用法: bin/stop.sh
set -u

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PID_FILE="$APP_DIR/run/geosview.pid"

# 取运行中的 pid：优先 pid 文件，其次按启动命令匹配
find_pid() {
    if [ -f "$PID_FILE" ]; then
        local pid
        pid="$(cat "$PID_FILE" 2>/dev/null)"
        if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
            echo "$pid"
            return 0
        fi
    fi
    pgrep -f "python.*$APP_DIR/backend/run\.py" | head -n 1
}

PID="$(find_pid)"
if [ -z "$PID" ]; then
    echo "geosview 未在运行"
    rm -f "$PID_FILE"
    exit 0
fi

echo "停止 geosview (pid=$PID) ..."
kill "$PID" 2>/dev/null

# 等待退出（最长 10 秒），超时则强制终止
for i in $(seq 1 10); do
    kill -0 "$PID" 2>/dev/null || break
    sleep 1
done

if kill -0 "$PID" 2>/dev/null; then
    echo "进程未响应 SIGTERM，强制终止 ..."
    kill -9 "$PID" 2>/dev/null
    sleep 1
fi

if kill -0 "$PID" 2>/dev/null; then
    echo "错误：无法终止进程 pid=$PID" >&2
    exit 1
fi

rm -f "$PID_FILE"
echo "geosview 已停止"
exit 0
