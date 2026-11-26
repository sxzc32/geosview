# SPDX-License-Identifier: MIT
#
# Copyright (c) 2026 sxzc (xzc@example.com)

# -*- coding: utf-8 -*-
"""空间判断聚合接口：一次请求完成 2D 拓扑关系判断 + 2D/3D 距离量算。

上游 geos_svr 的 /api/geos/geometry 为单算子接口，此处将一次空间判断
所需的 17 个算子并发调用后聚合返回。拓扑关系为 GEOS DE-9IM（XY 平面，
2D 语义）；3D 部分为距离类计算与最近点对（真 3D，按顶点 Z 插补）。
单个算子失败不影响整体（如 hausdorff/frechet 仅线类几何有意义，置 null）。
"""
import asyncio
import logging

import httpx
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from .config import load_server_config
from .geometry_metric import try_metric_local

logger = logging.getLogger("geosview.judge")

CFG = load_server_config()
router = APIRouter(prefix="/api/geos")

# 与 main.py / dem.py 的代理客户端一致：禁用 keep-alive（上游重启后旧连接会乱码）
_client = httpx.AsyncClient(
    timeout=httpx.Timeout(CFG["upstream_timeout"],
                          read=max(CFG["upstream_timeout"], 300.0)),
    limits=httpx.Limits(max_keepalive_connections=0))

# 2D 拓扑关系谓词（GEOS DE-9IM，XY 平面）
RELATIONS = ["intersects", "disjoint", "contains", "within",
             "covers", "covered_by", "equals", "touches", "crosses", "overlaps"]

# 聚合返回键 -> 上游算子名
_OPS = {key: key for key in RELATIONS}
_OPS.update({
    "de9im": "relate",
    "distance": "distance",
    "distance_3d": "distance_3d",
    "nearest": "distance_nearest",
    "nearest_3d": "distance_nearest_3d",
    "hausdorff": "hausdorff",
    "frechet": "frechet",
})


# 距离类聚合键 -> 上游算子名（全部属于 geometry_metric.METRIC_OPS，可本地测地）
_DIST_OPS = [("distance", "distance"), ("distance_3d", "distance_3d"),
             ("nearest", "distance_nearest"), ("nearest_3d", "distance_nearest_3d"),
             ("hausdorff", "hausdorff"), ("frechet", "frechet")]


async def _geom_op(op, a, b):
    """调用上游单算子；成功返回响应 dict，失败返回带 __error__/__http_error__ 的 dict。"""
    try:
        resp = await _client.post(
            f"{CFG['geosvr_url']}/api/geos/geometry",
            json={"op": op, "wkt": a, "wkt2": b})
    except httpx.HTTPError as exc:
        logger.warning("上游不可达 geometry/%s: %s", op, exc)
        return {"__http_error__": str(exc)}
    if resp.status_code != 200:
        try:
            detail = resp.json().get("error") or resp.text
        except Exception:
            detail = resp.text
        return {"__error__": detail.strip() or f"HTTP {resp.status_code}"}
    try:
        data = resp.json()
    except Exception:
        return {"__error__": "上游响应非 JSON"}
    if data.get("ok") != 1:
        return {"__error__": data.get("error") or "上游返回失败"}
    return data


@router.post("/judge")
async def judge(body: dict):
    """body: {a: WKT, b: WKT, threshold?: number（阈值判定由前端完成）}"""
    a = str(body.get("a") or "").strip()
    b = str(body.get("b") or "").strip()
    if not a or not b:
        return JSONResponse(
            {"ok": 0, "error": "参数 a、b 均必填（WKT 文本）"}, status_code=400)

    raw = dict(zip(
        _OPS.keys(),
        await asyncio.gather(*(_geom_op(op, a, b) for op in _OPS.values()))))

    # 需求 93：经纬度输入时距离类算子本地测地（米），覆盖上游平面"度"值；
    # 投影坐标输入 try_metric_local 返回 None，保持上游平面结果原样
    for key, op in _DIST_OPS:
        try:
            loc = try_metric_local({"op": op, "wkt": a, "wkt2": b})
        except Exception:
            loc = None
        if loc is not None:
            raw[key] = loc

    # intersects 对任意两几何都应可判：以其失败原因区分"上游不可达"与"WKT 非法"
    base = raw["intersects"]
    if "__http_error__" in base:
        return JSONResponse(
            {"ok": 0,
             "error": f"上游 geos_svr 不可达（{CFG['geosvr_url']}）：{base['__http_error__']}"},
            status_code=502)
    if "__error__" in base:
        return JSONResponse(
            {"ok": 0, "error": f"几何解析或计算失败：{base['__error__']}"},
            status_code=400)

    relations = {key: raw[key].get("bool") for key in RELATIONS}

    def _num(key):
        val = raw[key].get("value")
        return val if isinstance(val, (int, float)) else None

    def _nearest(key):
        val = raw[key]
        if not isinstance(val.get("distance"), (int, float)) \
                or not isinstance(val.get("nearest"), dict):
            return None
        return {"distance": val["distance"], **val["nearest"]}

    return {
        "ok": 1,
        "relations": relations,
        "de9im": raw["de9im"].get("text"),
        "distance": _num("distance"),
        "distance_3d": _num("distance_3d"),
        "nearest": _nearest("nearest"),
        "nearest_3d": _nearest("nearest_3d"),
        "hausdorff": _num("hausdorff"),
        "frechet": _num("frechet"),
    }
