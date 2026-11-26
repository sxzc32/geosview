# SPDX-License-Identifier: MIT
#
# Copyright (c) 2026 sxzc (xzc@example.com)

# -*- coding: utf-8 -*-
"""GeoView 后端：托管前端构建产物（backend/static）+ 反向代理 geos_svr。

自身无业务状态：/api/geos/* 全量转发至上游 geos_svr（etc/svr.cfg 的
geosvr_url），几何计算、覆盖任务的实际执行与产物管理均由上游完成。
"""
import logging
import os

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from .config import load_server_config
from .dem import router as dem_router
from .judge import router as judge_router
from .analysis import router as analysis_router
from .airspace import router as airspace_router
from .integrate import router as integrate_router
from .geometry_metric import try_metric_local

cfg = load_server_config()

logging.basicConfig(
    level=getattr(logging, cfg["log_level"].upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("geosview")

app = FastAPI(title="GeoView", description="geos_svr 空间计算服务 Web 前端")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# 上游客户端：覆盖 POST 提交与产物文件下载（读超时放宽）。
# 禁用 keep-alive：上游 geos_svr 重启后连接池中的旧连接复用会产生乱码响应
# （实测必现），内网代理每请求新建连接的开销可忽略。
client = httpx.AsyncClient(
    timeout=httpx.Timeout(cfg["upstream_timeout"],
                          read=max(cfg["upstream_timeout"], 300.0)),
    limits=httpx.Limits(max_keepalive_connections=0))

# 不透传给上游的逐跳头（accept-encoding 由 httpx 统一解压，不透传）
_HOP_HEADERS = {"host", "content-length", "connection", "keep-alive",
                "transfer-encoding", "upgrade", "accept-encoding"}


# DEM 管理与高程融合（本地文件管理 + 转发上游任务）
app.include_router(dem_router)
# 空间判断聚合接口（并发调上游多算子后聚合；
# 须先于下方 /api/geos 通配代理注册，否则会被通配路由吞掉）
app.include_router(judge_router)
# 空间分析聚合接口（地形建模/服务范围/就近分配；同样须先于通配代理注册）
app.include_router(analysis_router)
# 空域叠加图层（可配置 GeoJSON；/api/airspace 不与 /api/geos 通配冲突，
# 仍保持先于通配代理注册的习惯）
app.include_router(airspace_router)
# 数据融合（矢量库要素落盘 + TIFF → 上游整合任务；先于通配代理注册）
app.include_router(integrate_router)


@app.post("/api/geos/geometry")
async def geos_geometry_local(request: Request):
    """需求 61：量值类算子（面积/长度/距离等）经纬度输入时本地测地计算。

    上游为平面算法，经纬度输入得到的面积是"平方度"、长度是"度"，
    结果失真；此处用 pyproj（WGS84 椭球）重算出真实的米/平方米。
    非量值算子或投影坐标输入返回 None，原样转发上游。
    """
    try:
        local = try_metric_local(await request.json())
    except Exception as exc:
        logger.warning("geometry 本地测地计算异常，转发上游: %s", exc)
        local = None
    if local is not None:
        return JSONResponse(local)
    return await geos_proxy("geometry", request)


@app.api_route("/api/geos/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
async def geos_proxy(path: str, request: Request):
    """反向代理上游 geos_svr 的 /api/geos/* 接口。"""
    url = f"{cfg['geosvr_url']}/api/geos/{path}"
    headers = {k: v for k, v in request.headers.items()
               if k.lower() not in _HOP_HEADERS}
    try:
        resp = await client.request(
            request.method, url,
            params=dict(request.query_params),
            content=await request.body(),
            headers=headers,
        )
    except httpx.HTTPError as exc:
        logger.warning("上游不可达 %s %s: %s", request.method, url, exc)
        return JSONResponse(
            {"ok": 0, "error": f"上游 geos_svr 不可达（{cfg['geosvr_url']}）"},
            status_code=502)
    return Response(content=resp.content,
                    status_code=resp.status_code,
                    media_type=resp.headers.get("content-type"))


@app.get("/api/health")
def health():
    return {"status": "ok", "upstream": cfg["geosvr_url"]}


@app.get("/api/config")
def frontend_config():
    """前端运行时配置（底图瓦片地址等，etc/svr.cfg）。"""
    return {"basemap_url": cfg["basemap_url"]}


# ---------- 静态资源：前端构建产物（backend/static） ----------
STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "static")


@app.get("/")
def index():
    index_html = os.path.join(STATIC_DIR, "index.html")
    if not os.path.exists(index_html):
        return JSONResponse(
            {"error": "前端未构建：请在 frontend/ 目录执行 npm run build"},
            status_code=503)
    # no-cache：index.html 引用的资源带 hash，每次取最新索引防浏览器用旧包
    return FileResponse(index_html, headers={"Cache-Control": "no-cache"})


if os.path.isdir(os.path.join(STATIC_DIR, "assets")):
    app.mount("/assets", StaticFiles(
        directory=os.path.join(STATIC_DIR, "assets")), name="assets")
