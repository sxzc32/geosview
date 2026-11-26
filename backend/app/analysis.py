# SPDX-License-Identifier: MIT
#
# Copyright (c) 2026 sxzc (xzc@example.com)

# -*- coding: utf-8 -*-
"""空间分析聚合接口：地形建模（TIN 插值）、站点服务范围划分、就近分配。

单几何分析算子（凸包/凹包/外接矩形/质心/三角网/泰森）由前端直接经
/api/geos/geometry 代理调用上游；此处只做上游没有的"组合分析"：

- terrain：3D 高程点 → 上游 delaunay 建 2D 三角网 → 按顶点坐标回填 Z
  （上游 delaunay 会丢弃 Z）→ 查询点在所属三角形内按重心坐标线性插值
- service-area：站点点集 → 上游 voronoi 生成服务单元 → 按包含关系把
  单元映射回站点
- assign：目标点集就近分配到站点（欧氏最近，本地计算）
"""
import logging
import math
import re

import httpx
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from .config import load_server_config

logger = logging.getLogger("geosview.analysis")

CFG = load_server_config()
router = APIRouter(prefix="/api/analysis")

# 与 main.py / dem.py / judge.py 的代理客户端一致：禁用 keep-alive
_client = httpx.AsyncClient(
    timeout=httpx.Timeout(CFG["upstream_timeout"],
                          read=max(CFG["upstream_timeout"], 300.0)),
    limits=httpx.Limits(max_keepalive_connections=0))

# voronoi/delaunay 输出形如 GEOMETRYCOLLECTION (POLYGON ((...)), ...)，
# 单外环无内环，正则提取各外环坐标串
_POLY_RE = re.compile(r"POLYGON\s*\(\(([^)]+)\)\)")

# 站点/高程点坐标匹配精度（WKT 文本往返有精度损失，1e-4 足以区分合法点）
_Q = 4


class _UpstreamError(Exception):
    def __init__(self, status, msg):
        super().__init__(msg)
        self.status = status
        self.msg = msg


def _err(status, msg):
    return JSONResponse({"ok": 0, "error": msg}, status_code=status)


def _pt_list(val, key, need_z=False):
    """校验并规整 [{name?, x, y, z?}] 入参。"""
    if not isinstance(val, list):
        raise _UpstreamError(400, f"{key} 须为点数组")
    pts = []
    for i, item in enumerate(val):
        if not isinstance(item, dict):
            raise _UpstreamError(400, f"{key}[{i}] 须为对象")
        try:
            p = {"x": float(item["x"]), "y": float(item["y"])}
        except (KeyError, TypeError, ValueError):
            raise _UpstreamError(400, f"{key}[{i}] 缺少数值型 x/y")
        p["z"] = float(item.get("z") or 0.0)
        if need_z and "z" not in item:
            raise _UpstreamError(400, f"{key}[{i}] 缺少高程 z")
        p["name"] = str(item.get("name") or f"{key[0].upper()}{i + 1}")
        if not (math.isfinite(p["x"]) and math.isfinite(p["y"]) and math.isfinite(p["z"])):
            raise _UpstreamError(400, f"{key}[{i}] 坐标非法")
        pts.append(p)
    return pts


def _dedup_check(pts, what):
    seen = set()
    for p in pts:
        k = (round(p["x"], _Q), round(p["y"], _Q))
        if k in seen:
            raise _UpstreamError(400, f"{what}存在重复坐标点：{p['name']}（精度 {_Q} 位内视为同点）")
        seen.add(k)


async def _upstream_op(op, wkt):
    """调上游构造类算子，成功返回 result WKT；失败抛 _UpstreamError。"""
    try:
        resp = await _client.post(f"{CFG['geosvr_url']}/api/geos/geometry",
                                  json={"op": op, "wkt": wkt})
    except httpx.HTTPError as exc:
        logger.warning("上游不可达 analysis/%s: %s", op, exc)
        raise _UpstreamError(502, f"上游 geos_svr 不可达（{CFG['geosvr_url']}）：{exc}")
    if resp.status_code != 200:
        try:
            detail = resp.json().get("error") or resp.text
        except Exception:
            detail = resp.text
        raise _UpstreamError(resp.status_code, detail.strip() or f"HTTP {resp.status_code}")
    data = resp.json()
    if data.get("ok") != 1 or "result" not in data:
        raise _UpstreamError(500, data.get("error") or "上游返回异常")
    return data["result"]


def _parse_polys(wkt):
    """解析 GEOMETRYCOLLECTION/MULTIPOLYGON 中的多边形外环 → [[(x,y[,z])...], ...]"""
    rings = []
    for body in _POLY_RE.findall(wkt):
        pts = []
        for tok in body.split(","):
            vals = tok.split()
            if len(vals) >= 2:
                pts.append(tuple(float(v) for v in vals[:3]))
        if len(pts) >= 4:
            rings.append(pts)
    return rings


def _multiwkt(pts, dim3=False):
    fmt = (lambda p: f"({p['x']:.9g} {p['y']:.9g} {p['z']:.9g})") if dim3 \
        else (lambda p: f"({p['x']:.9g} {p['y']:.9g})")
    head = "MULTIPOINT Z " if dim3 else "MULTIPOINT "
    return head + "(" + ", ".join(fmt(p) for p in pts) + ")"


def _poly_area(ring):
    s = 0.0
    n = len(ring) - 1  # 闭合环首尾重复
    for i in range(n):
        x1, y1 = ring[i][0], ring[i][1]
        x2, y2 = ring[i + 1][0], ring[i + 1][1]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2


def _point_in_ring(x, y, ring, eps=1e-9):
    """射线法（环首尾闭合）。"""
    inside = False
    n = len(ring) - 1
    for i in range(n):
        x1, y1 = ring[i][0], ring[i][1]
        x2, y2 = ring[i + 1][0], ring[i + 1][1]
        if (y1 > y) != (y2 > y):
            xi = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if xi > x + eps:
                inside = not inside
    return inside


def _tin_zmap(pts):
    zmap = {}
    for p in pts:
        zmap[(round(p["x"], _Q), round(p["y"], _Q))] = p["z"]
    return zmap


def _lift_z(rings, zmap, pts):
    """按顶点坐标回填 Z；坐标匹配不上时取最近高程点。"""
    def nearest_z(x, y):
        best = min(pts, key=lambda p: (p["x"] - x) ** 2 + (p["y"] - y) ** 2)
        return best["z"]

    lifted, unmatched = [], 0
    for ring in rings:
        out = []
        for (x, y, *_) in ring:
            z = zmap.get((round(x, _Q), round(y, _Q)))
            if z is None:
                z = nearest_z(x, y)
                unmatched += 1
            out.append((x, y, z))
        lifted.append(out)
    return lifted, unmatched


def _interpolate(x, y, tri):
    """三角形重心坐标插值；外部返回 None。tri = [(x,y,z), (x,y,z), (x,y,z)]"""
    (x1, y1, z1), (x2, y2, z2), (x3, y3, z3) = tri
    den = (y2 - y3) * (x1 - x3) + (x3 - x2) * (y1 - y3)
    if abs(den) < 1e-12:
        return None
    a = ((y2 - y3) * (x - x3) + (x3 - x2) * (y - y3)) / den
    b = ((y3 - y1) * (x - x3) + (x1 - x3) * (y - y3)) / den
    c = 1 - a - b
    if a < -1e-9 or b < -1e-9 or c < -1e-9:
        return None
    return a * z1 + b * z2 + c * z3


@router.post("/terrain")
async def terrain(body: dict):
    """地形建模：高程点 → TIN 三角网（带 Z）→ 查询点线性插值。

    body: {points: [{x, y, z}], queries?: [{x, y}]}
    """
    try:
        # 需求 94：高程点必须显式携带 z，缺失时 400 报错（静默按 0 建网会无声产出错误 TIN）
        pts = _pt_list(body.get("points"), "points", need_z=True)
        if len(pts) < 3:
            return _err(400, "高程点至少需要 3 个")
        _dedup_check(pts, "高程点")
        queries = _pt_list(body.get("queries") or [], "queries")
        wkt = _multiwkt(pts)
        result = await _upstream_op("delaunay", wkt)
    except _UpstreamError as e:
        return _err(e.status, e.msg)

    rings = _parse_polys(result)
    if not rings:
        return _err(500, "上游 delaunay 未返回三角形（点集可能共线）")
    zmap = _tin_zmap(pts)
    lifted, unmatched = _lift_z(rings, zmap, pts)

    tri_wkts, areas = [], []
    for ring in lifted:
        coords = ", ".join(f"{x:.9g} {y:.9g} {z:.9g}" for x, y, z in ring)
        tri_wkts.append(f"POLYGON Z (({coords}))")
        areas.append(_poly_area(ring))

    elevations = []
    for q in queries:
        z = None
        for ring in lifted:
            z = _interpolate(q["x"], q["y"], ring[:3])
            if z is not None:
                break
        elevations.append({
            "name": q["name"], "x": q["x"], "y": q["y"],
            "z": None if z is None else round(z, 6),
            "outside": z is None,
        })

    zs = [z for ring in lifted for _, _, z in ring]
    return {
        "ok": 1,
        "tin": "GEOMETRYCOLLECTION (" + ", ".join(tri_wkts) + ")",
        "triangles": len(lifted),
        "tin_area": round(sum(areas), 6),
        "zmin": round(min(zs), 6),
        "zmax": round(max(zs), 6),
        "z_fallback_vertices": unmatched,
        "elevations": elevations,
    }


@router.post("/service-area")
async def service_area(body: dict):
    """站点服务范围划分：站点 → 泰森多边形 → 单元映射回站点。

    body: {sites: [{name, x, y}]}
    """
    try:
        sites = _pt_list(body.get("sites"), "sites")
        if len(sites) < 2:
            return _err(400, "站点至少需要 2 个")
        _dedup_check(sites, "站点")
        result = await _upstream_op("voronoi", _multiwkt(sites))
    except _UpstreamError as e:
        return _err(e.status, e.msg)

    cells = _parse_polys(result)
    if not cells:
        return _err(500, "上游 voronoi 未返回服务单元")
    used, out = set(), []
    for ring in cells:
        owner = None
        for i, s in enumerate(sites):
            if i not in used and _point_in_ring(s["x"], s["y"], ring):
                owner = i
                break
        if owner is None:  # 兜底：取距单元质心最近的未占用站点
            cx = sum(p[0] for p in ring[:-1]) / (len(ring) - 1)
            cy = sum(p[1] for p in ring[:-1]) / (len(ring) - 1)
            cand = [i for i in range(len(sites)) if i not in used]
            if cand:
                owner = min(cand, key=lambda i: (sites[i]["x"] - cx) ** 2
                            + (sites[i]["y"] - cy) ** 2)
        if owner is None:
            continue
        used.add(owner)
        out.append({
            "name": sites[owner]["name"], "x": sites[owner]["x"],
            "y": sites[owner]["y"], "area": round(_poly_area(ring), 6),
            "wkt": "POLYGON ((" + ", ".join(f"{p[0]:.9g} {p[1]:.9g}" for p in ring) + "))",
        })
    return {"ok": 1, "cells": out}


@router.post("/assign")
async def assign(body: dict):
    """就近分配：目标点指派到欧氏最近的站点（本地计算）。

    body: {sites: [{name, x, y}], targets: [{name, x, y}]}
    """
    try:
        sites = _pt_list(body.get("sites"), "sites")
        targets = _pt_list(body.get("targets"), "targets")
        if len(sites) < 1:
            return _err(400, "站点至少需要 1 个")
        if len(targets) < 1:
            return _err(400, "目标点至少需要 1 个")
        _dedup_check(sites, "站点")
    except _UpstreamError as e:
        return _err(e.status, e.msg)

    assignments, summary = [], {s["name"]: 0 for s in sites}
    for t in targets:
        s = min(sites, key=lambda p: (p["x"] - t["x"]) ** 2 + (p["y"] - t["y"]) ** 2)
        dist = math.hypot(s["x"] - t["x"], s["y"] - t["y"])
        summary[s["name"]] += 1
        assignments.append({
            "name": t["name"], "x": t["x"], "y": t["y"],
            "site": s["name"], "distance": round(dist, 6),
        })
    return {"ok": 1, "assignments": assignments,
            "summary": [{"name": k, "count": v} for k, v in summary.items()]}
