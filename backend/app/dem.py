# -*- coding: utf-8 -*-
"""DEM 地图管理与高程融合接口。

DEM 文件由上游 geos_svr（geosfun/merge_elevation）消费，此处仅做文件管理
（列表/上传/删除）与融合任务的参数组装转发；覆盖结果可视化所需
coverage.shp 在本地读取（上游产物目录）转 GeoJSON。
"""
import logging
import os
import re

import httpx
import shapefile
from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse

from .config import load_server_config

logger = logging.getLogger("geosview.dem")

CFG = load_server_config()
router = APIRouter(prefix="/api/dem")

_DEM_EXTS = {".tif", ".tiff", ".asc", ".hgt", ".img"}
_NAME_RE = re.compile(r"^[\w\u4e00-\u9fa5\-. ]+$")
_TASK_RE = re.compile(r"^[\w\-]+$")
_MAX_UPLOAD = 512 * 1024 * 1024  # 512MB

# 与 main.py 的代理客户端一致：禁用 keep-alive（上游重启后旧连接会乱码）
_client = httpx.AsyncClient(
    timeout=httpx.Timeout(CFG["upstream_timeout"],
                          read=max(CFG["upstream_timeout"], 300.0)),
    limits=httpx.Limits(max_keepalive_connections=0))


def _safe_name(name: str) -> str:
    """文件名合法性校验（防目录逃逸）。"""
    if not name or len(name) > 200 or not _NAME_RE.match(name) or ".." in name:
        raise HTTPException(status_code=400, detail="非法文件名")
    return name


@router.get("/list")
def dem_list():
    dem_dir = CFG["dem_dir"]
    if not os.path.isdir(dem_dir):
        return {"ok": 1, "dems": []}
    dems = []
    for f in sorted(os.listdir(dem_dir)):
        path = os.path.join(dem_dir, f)
        if os.path.isfile(path) and os.path.splitext(f)[1].lower() in _DEM_EXTS:
            dems.append({"name": f, "size": os.path.getsize(path)})
    return {"ok": 1, "dems": dems}


@router.post("/upload")
async def dem_upload(file: UploadFile = File(...)):
    name = _safe_name(file.filename or "")
    if os.path.splitext(name)[1].lower() not in _DEM_EXTS:
        raise HTTPException(status_code=400,
                            detail="仅支持 " + "/".join(sorted(_DEM_EXTS)))
    os.makedirs(CFG["dem_dir"], exist_ok=True)
    dest = os.path.join(CFG["dem_dir"], name)
    size = 0
    try:
        with open(dest, "wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > _MAX_UPLOAD:
                    raise HTTPException(status_code=413, detail="文件过大")
                out.write(chunk)
    except HTTPException:
        if os.path.exists(dest):
            os.remove(dest)
        raise
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"保存失败：{exc}")
    return {"ok": 1, "name": name, "size": size}


@router.post("/rename")
def dem_rename(body: dict):
    """DEM 重命名（U）：扩展名不可变更，未带扩展名时沿用原扩展名。"""
    old = _safe_name(str(body.get("old") or ""))
    new = _safe_name(str(body.get("new") or ""))
    old_ext = os.path.splitext(old)[1].lower()
    new_ext = os.path.splitext(new)[1].lower()
    if not new_ext:
        new += old_ext
    elif new_ext != old_ext:
        raise HTTPException(status_code=400,
                            detail=f"扩展名不可变更（须为 {old_ext}）")
    src = os.path.join(CFG["dem_dir"], old)
    dst = os.path.join(CFG["dem_dir"], new)
    if not os.path.isfile(src):
        raise HTTPException(status_code=404, detail="DEM 不存在")
    if os.path.exists(dst):
        raise HTTPException(status_code=409, detail="目标文件名已存在")
    try:
        os.rename(src, dst)
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"重命名失败：{exc}")
    return {"ok": 1, "name": new}


@router.delete("/{name}")
def dem_delete(name: str):
    _safe_name(name)
    path = os.path.join(CFG["dem_dir"], name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="DEM 不存在")
    os.remove(path)
    return {"ok": 1}


@router.post("/merge")
async def dem_merge(body: dict):
    """提交高程融合任务：组装 dem_path 后转发上游 /api/geos/dem_merge。

    body: {dem: 文件名, geojson: FeatureCollection,
           height: 默认高度(米), mode: 0替换/1抬升}
    """
    dem = _safe_name(str(body.get("dem") or ""))
    dem_path = os.path.join(CFG["dem_dir"], dem)
    if not os.path.isfile(dem_path):
        raise HTTPException(status_code=404, detail="DEM 不存在")
    geojson = body.get("geojson")
    if not isinstance(geojson, dict) or geojson.get("type") != "FeatureCollection":
        raise HTTPException(status_code=400, detail="geojson 须为 FeatureCollection")
    payload = {
        "dem_path": dem_path,
        "geojson": geojson,
        "height": float(body.get("height") or 0),
        "mode": int(body.get("mode") or 0),
    }
    try:
        resp = await _client.post(f"{CFG['geosvr_url']}/api/geos/dem_merge",
                                  json=payload)
    except httpx.HTTPError as exc:
        logger.warning("上游不可达 dem_merge: %s", exc)
        return JSONResponse(
            {"ok": 0, "error": f"上游 geos_svr 不可达（{CFG['geosvr_url']}）"},
            status_code=502)
    return JSONResponse(resp.json(), status_code=resp.status_code)


@router.get("/coverage-geojson")
def coverage_geojson(task_id: str):
    """读取上游覆盖任务的 coverage.shp 转 GeoJSON（可视化用）。"""
    if not _TASK_RE.match(task_id or ""):
        raise HTTPException(status_code=400, detail="非法任务号")
    shp = os.path.join(CFG["geos_output_dir"], task_id, "coverage.shp")
    if not os.path.isfile(shp):
        raise HTTPException(status_code=404,
                            detail="任务不存在或无覆盖结果（仅 coverage 任务有）")
    try:
        sf = shapefile.Reader(shp)
        fields = [f[0] for f in sf.fields[1:]]  # 首个为 DeletionFlag
        features = []
        for rec in sf.iterShapeRecords():
            props = {}
            for key, val in zip(fields, rec.record):
                props[key] = val if not hasattr(val, "item") else val.item()
            features.append({
                "type": "Feature",
                "properties": props,
                "geometry": rec.shape.__geo_interface__,
            })
    except Exception as exc:  # pyshp 解析失败不致 500 裸奔
        raise HTTPException(status_code=500, detail=f"coverage.shp 解析失败：{exc}")
    return {"ok": 1, "task_id": task_id,
            "type": "FeatureCollection", "features": features}
