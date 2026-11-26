# SPDX-License-Identifier: MIT
#
# Copyright (c) 2026 sxzc (xzc@example.com)

# -*- coding: utf-8 -*-
"""数据融合（矢量 + GeoTIFF 整合）接口。

矢量数据存于 geos_features 库（上游 geos_svr），而上游 /api/geos/integrate
任务需要服务端可访问的文件路径：此处把所选矢量要素落成 GeoJSON 文件
（data/vector/，同一要素仅保留最新一份），TIFF 取自 DEM 管理目录，
再携带两个绝对路径转发上游异步任务。
"""
import json
import logging
import os
import re
import time

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .config import load_server_config

logger = logging.getLogger("geosview.integrate")

CFG = load_server_config()
router = APIRouter(prefix="/api/integrate")

# 与 dem.py 一致：禁用 keep-alive（上游重启后旧连接会乱码）
_client = httpx.AsyncClient(
    timeout=httpx.Timeout(CFG["upstream_timeout"],
                          read=max(CFG["upstream_timeout"], 300.0)),
    limits=httpx.Limits(max_keepalive_connections=0))

_NAME_RE = re.compile(r"^[\w\u4e00-\u9fa5\-. ]+$")


class IntegrateReq(BaseModel):
    vector_id: int
    tiff: str
    # 需求 89：矢量高度（米，可选）——写入几何所有坐标点的 Z 参与融合
    height: float | None = None


def _split_top(s: str):
    """按顶层逗号拆分（括号深度为 0 处才切分）。"""
    out, depth, cur = [], 0, []
    for ch in s:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    tail = "".join(cur)
    if tail.strip():
        out.append(tail)
    return out


def _pts(s: str):
    """解析一串 "x y (z)" 逗号分隔坐标点 → [[x,y,(z)], ...]。"""
    pts = []
    for tok in _split_top(s):
        t = tok.strip().strip("()").strip()
        if t:
            pts.append([float(v) for v in t.split()])
    return pts


def _strip_parens(s: str) -> str:
    s = s.strip()
    return s[1:-1] if s.startswith("(") and s.endswith(")") else s


def wkt_to_geojson(wkt: str):
    """轻量 WKT → GeoJSON geometry（仅覆盖页面可产生的常规类型）。

    不支持的类型/非法文本抛 ValueError。Z 坐标原样保留为 [x, y, z]。
    """
    m = re.match(r"^([A-Za-z]+)\s*(Z|M|ZM)?\s*(\([\s\S]*\))\s*$",
                 (wkt or "").strip())
    if not m:
        raise ValueError("WKT 文本无法解析")
    typ = m.group(1).upper()
    inner = _strip_parens(m.group(3))

    if typ == "POINT":
        pts = _pts(inner)
        if not pts:
            raise ValueError("WKT POINT 无坐标")
        return {"type": "Point", "coordinates": pts[0]}
    if typ in ("LINESTRING", "LINEARRING"):
        return {"type": "LineString", "coordinates": _pts(inner)}
    if typ == "POLYGON":
        return {"type": "Polygon",
                "coordinates": [_pts(_strip_parens(r)) for r in _split_top(inner)]}
    if typ == "MULTIPOINT":
        # 兼容 "((x y), (x y))" 与 "(x y, x y)" 两种写法
        coords = []
        for p in _split_top(inner):
            t = p.strip()
            seg = _pts(_strip_parens(t)) if t.startswith("(") else _pts(t)
            coords.extend(seg)
        return {"type": "MultiPoint", "coordinates": coords}
    if typ == "MULTILINESTRING":
        return {"type": "MultiLineString",
                "coordinates": [_pts(_strip_parens(r)) for r in _split_top(inner)]}
    if typ == "MULTIPOLYGON":
        return {"type": "MultiPolygon",
                "coordinates": [[_pts(_strip_parens(r))
                                 for r in _split_top(_strip_parens(p))]
                                for p in _split_top(inner)]}
    raise ValueError(f"暂不支持的几何类型：{typ}")


def _safe_tiff(name: str) -> str:
    if not name or len(name) > 200 or not _NAME_RE.match(name) or ".." in name:
        raise HTTPException(status_code=400, detail="非法 TIFF 文件名")
    path = os.path.join(CFG["dem_dir"], name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="TIFF 文件不存在")
    return path


def _write_vector_file(vector_id: int, feature: dict, height: float | None = None) -> str:
    """把要素落成 GeoJSON 文件；同一要素仅保留最新一份（防目录膨胀）。

    需求 89：height 非空时写入 Feature properties（坐标保持 2D——上游 C 库
    ogr_geom_to_geos 不支持 25D 几何，带 Z 会解析失败）；融合成果中矢量
    范围内像素由上游以该高度值填充（auto_integrate..._fill）。
    """
    geom = wkt_to_geojson(feature.get("wkt") or "")
    props = {"name": feature.get("name") or ""}
    if height is not None:
        props["height"] = float(height)
    vdir = CFG["vector_dir"]
    os.makedirs(vdir, exist_ok=True)
    prefix = f"feature_{vector_id}_"
    for old in os.listdir(vdir):
        if old.startswith(prefix):
            try:
                os.remove(os.path.join(vdir, old))
            except OSError:
                pass
    path = os.path.join(vdir, f"{prefix}{int(time.time())}.geojson")
    fc = {"type": "FeatureCollection", "features": [{
        "type": "Feature",
        "properties": props,
        "geometry": geom,
    }]}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(fc, f, ensure_ascii=False)
    return path


@router.post("")
async def integrate_submit(req: IntegrateReq):
    """提交数据融合任务：矢量库要素 + DEM 目录 GeoTIFF → 上游异步任务。"""
    r = await _client.get(f"{CFG['geosvr_url']}/api/geos/features/{req.vector_id}")
    if r.status_code != 200:
        detail = {}
        try:
            detail = r.json()
        except ValueError:
            pass
        raise HTTPException(status_code=404,
                            detail=detail.get("error") or "矢量数据不存在")
    feature = r.json().get("feature") or {}
    tiff_path = _safe_tiff(req.tiff)
    try:
        spatial_path = _write_vector_file(req.vector_id, feature, req.height)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    logger.info("数据融合 spatial=%s tiff=%s height=%s", spatial_path, tiff_path, req.height)
    up_body = {"spatial_path": spatial_path, "tiff_path": tiff_path}
    if req.height is not None:
        up_body["height"] = req.height  # 需求 89：矢量范围填充高度（上游 _fill 通道）
    up = await _client.post(
        f"{CFG['geosvr_url']}/api/geos/integrate",
        json=up_body)
    return JSONResponse(_safe_json(up), status_code=up.status_code)


def _safe_json(resp):
    try:
        return resp.json()
    except ValueError:
        return {"ok": 0, "error": f"上游响应异常（HTTP {resp.status_code}）"}
