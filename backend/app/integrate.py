# SPDX-License-Identifier: MIT
#
# Copyright (c) 2026 sxzc (xzc@example.com)

# -*- coding: utf-8 -*-
"""数据融合（矢量 + GeoTIFF 整合）接口。

支持多矢量融合：前端可多选矢量要素，后端将所有所选要素合并为单个
GeoJSON FeatureCollection 落盘，再携带 TIFF 路径转发上游异步任务。
"""
import json
import logging
import os
import re
import time

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .config import load_server_config

logger = logging.getLogger("geosview.integrate")

CFG = load_server_config()
router = APIRouter(prefix="/api/integrate")

_client = httpx.AsyncClient(
    timeout=httpx.Timeout(CFG["upstream_timeout"],
                          read=max(CFG["upstream_timeout"], 300.0)),
    limits=httpx.Limits(max_keepalive_connections=0))

_NAME_RE = re.compile(r"^[\w\u4e00-\u9fa5\-. ]+$")


class IntegrateReq(BaseModel):
    """融合请求：vector_id 或 vector_ids 二选一，兼容老前端。"""
    vector_id: int | None = None
    vector_ids: list[int] = Field(default_factory=list)
    tiff: str
    height: float | None = None

    @property
    def ids(self) -> list[int]:
        if self.vector_ids:
            return self.vector_ids
        if self.vector_id is not None:
            return [self.vector_id]
        return []


def _split_top(s: str):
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


def _merge_features_to_geojson(feature_dicts: list[dict],
                                height: float | None = None,
                                prefix: str = "feature_batch") -> str:
    """把多条要素合并写入单个 GeoJSON FeatureCollection 文件。"""
    vdir = CFG["vector_dir"]
    os.makedirs(vdir, exist_ok=True)

    features = []
    for feat in feature_dicts:
        if not feat:
            continue
        try:
            geom = wkt_to_geojson(feat.get("wkt") or "")
        except ValueError as exc:
            logger.warning("跳过要素 #%s: WKT 解析失败 %s", feat.get("id"), exc)
            continue
        props = {"name": feat.get("name") or ""}
        if height is not None:
            props["height"] = float(height)
        features.append({"type": "Feature", "properties": props, "geometry": geom})

    if not features:
        raise HTTPException(status_code=400, detail="所有矢量数据 WKT 均无效，无法融合")

    # 清理同前缀旧文件
    for old in os.listdir(vdir):
        if old.startswith(prefix + "_"):
            try:
                os.remove(os.path.join(vdir, old))
            except OSError:
                pass
    path = os.path.join(vdir, f"{prefix}_{int(time.time())}.geojson")
    fc = {"type": "FeatureCollection", "features": features}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(fc, f, ensure_ascii=False)
    return path


async def _fetch_feature(fid: int) -> dict:
    r = await _client.get(f"{CFG['geosvr_url']}/api/geos/features/{fid}")
    if r.status_code != 200:
        detail = {}
        try:
            detail = r.json()
        except ValueError:
            pass
        raise HTTPException(status_code=404,
                            detail=f"矢量数据 #{fid} 不存在（{detail.get('error') or '上游 404'}）")
    return (r.json().get("feature") or {})


@router.post("")
async def integrate_submit(req: IntegrateReq):
    """提交数据融合：多矢量要素合并 + GeoTIFF → 上游异步任务。"""
    ids = req.ids
    if not ids:
        raise HTTPException(status_code=400, detail="请指定 vector_ids 或 vector_id")

    # 拉所有要素
    features = []
    seen = set()
    for fid in ids:
        if fid in seen:
            continue
        seen.add(fid)
        features.append(await _fetch_feature(fid))

    tiff_path = _safe_tiff(req.tiff)

    try:
        spatial_path = _merge_features_to_geojson(features, req.height,
                                                  prefix=f"feature_batch_{'_'.join(str(i) for i in sorted(seen))}")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    logger.info("数据融合 spatial=%s (features=%d) tiff=%s height=%s",
                spatial_path, len(features), tiff_path, req.height)

    up_body = {"spatial_path": spatial_path, "tiff_path": tiff_path}
    if req.height is not None:
        up_body["height"] = req.height
    up = await _client.post(
        f"{CFG['geosvr_url']}/api/geos/integrate",
        json=up_body)
    return JSONResponse(_safe_json(up), status_code=up.status_code)


def _safe_json(resp):
    try:
        return resp.json()
    except ValueError:
        return {"ok": 0, "error": f"上游响应异常（HTTP {resp.status_code}）"}
