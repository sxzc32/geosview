# -*- coding: utf-8 -*-
"""启动入口：读取 etc/svr.cfg 的端口与监听地址启动 uvicorn。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.config import load_server_config  # noqa: E402


def main():
    cfg = load_server_config()
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=cfg["bind_address"],
        port=cfg["web_port"],
        workers=1,
        log_level=cfg["log_level"],
        access_log=False,
    )


if __name__ == "__main__":
    main()
