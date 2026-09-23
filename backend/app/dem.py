# -*- coding: utf-8 -*-
"""DEM 地图管理与高程融合接口。

DEM 文件由上游 geos_svr（geosfun/merge_elevation）消费，此处仅做文件管理
（列表/上传/删除）与融合任务的参数组装转发；覆盖结果可视化所需
coverage.shp 在本地读取（上游产物目录）转 GeoJSON。
"""
import logging
import os
import re
import struct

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


# ---------- 预览：元信息 + 地理范围（供前端弹层在底图上框出覆盖区域） ----------

_HGT_RE = re.compile(r"^([NS])(\d{2})([EW])(\d{3})\.hgt$", re.I)
# 只解析需要的标签：256/257 宽高，33550 像元尺度，33922 定位点
_TIFF_TAGS = {256, 257, 33550, 33922}
_TIFF_SIZE = {1: 1, 3: 2, 4: 4, 5: 8, 11: 4, 12: 8}


def _parse_asc(path: str):
    """ESRI ASCII Grid 文本头 → (info, bbox=[xmin,ymin,xmax,ymax])。"""
    keys = ("ncols", "nrows", "xllcorner", "yllcorner", "xllcenter",
            "yllcenter", "cellsize", "nodata_value")
    head = {}
    with open(path, encoding="utf-8", errors="ignore") as f:
        for _ in range(6):
            parts = (f.readline() or "").split()
            if len(parts) >= 2 and parts[0].lower() in keys:
                head[parts[0].lower()] = parts[1]
    if not {"ncols", "nrows", "cellsize"} <= head.keys():
        return {}, None
    ncols, nrows = int(float(head["ncols"])), int(float(head["nrows"]))
    cell = float(head["cellsize"])
    if "xllcorner" in head:
        xll = float(head["xllcorner"])
    elif "xllcenter" in head:
        xll = float(head["xllcenter"]) - cell / 2
    else:
        return {}, None
    if "yllcorner" in head:
        yll = float(head["yllcorner"])
    elif "yllcenter" in head:
        yll = float(head["yllcenter"]) - cell / 2
    else:
        return {}, None
    info = {"cols": ncols, "rows": nrows, "cellsize": cell}
    if "nodata_value" in head:
        info["nodata"] = float(head["nodata_value"])
    return info, [xll, yll, xll + ncols * cell, yll + nrows * cell]


def _parse_hgt(name: str, path: str):
    """SRTM .hgt：文件名 [NS]yy[EW]xxx 为左下角，固定 1°×1°。"""
    m = _HGT_RE.match(name.lower())
    if not m:
        return {}, None
    lat = int(m.group(2)) * (-1 if m.group(1).upper() == "S" else 1)
    lon = int(m.group(4)) * (-1 if m.group(3).upper() == "W" else 1)
    side = int(round((os.path.getsize(path) // 2) ** 0.5))
    info = {"samples": side}
    if side in (3601, 1201):
        info["resolution"] = f"{round(3600 / (side - 1))}″"
    return info, [lon, lat, lon + 1, lat + 1]


def _parse_geotiff(path: str):
    """最小 GeoTIFF 头解析（不依赖 GDAL）：读第一个 IFD 的
    ImageWidth/ImageLength/ModelPixelScale/ModelTiepoint 推算范围。"""
    with open(path, "rb") as f:
        head = f.read(8)
        if len(head) < 8 or head[:2] not in (b"II", b"MM"):
            return {}, None
        e = "<" if head[:2] == b"II" else ">"
        if struct.unpack(e + "H", head[2:4])[0] != 42:
            return {}, None
        (off,) = struct.unpack(e + "I", head[4:8])
        f.seek(off)
        (n,) = struct.unpack(e + "H", f.read(2))
        tags = {}
        for _ in range(n):
            ent = f.read(12)
            if len(ent) < 12:
                return {}, None
            tag, typ, cnt = struct.unpack(e + "HHI", ent[:8])
            if tag not in _TIFF_TAGS:
                continue  # StripOffsets 等大数组条目跳过，不读值
            size = _TIFF_SIZE.get(typ)
            if not size:
                continue
            total = size * cnt
            if total <= 4:
                raw = ent[8:8 + total]
            else:
                (voff,) = struct.unpack(e + "I", ent[8:12])
                pos = f.tell()
                f.seek(voff)
                raw = f.read(total)
                f.seek(pos)
            try:
                if typ == 5:  # RATIONAL：uint32 分子/分母对
                    nums = struct.unpack(e + "%dI" % (2 * cnt), raw)
                    tags[tag] = tuple(
                        nums[i] / nums[i + 1] if nums[i + 1] else 0.0
                        for i in range(0, 2 * cnt, 2))
                else:
                    tags[tag] = struct.unpack(
                        e + {3: "H", 4: "I", 11: "f", 12: "d"}[typ] * cnt, raw)
            except struct.error:
                return {}, None
    w, h = tags.get(256), tags.get(257)
    info = {}
    if w and h:
        info = {"width": int(w[0]), "height": int(h[0])}
    ps, tp = tags.get(33550), tags.get(33922)
    if not (ps and tp and len(ps) >= 2 and len(tp) >= 6 and w and h):
        return info, None
    sx, sy = float(ps[0]), float(ps[1])
    x0, y0 = float(tp[3]), float(tp[4])
    xs = (x0, x0 + sx * int(w[0]))
    ys = (y0, y0 - sy * int(h[0]))
    return info, [min(xs), min(ys), max(xs), max(ys)]


@router.get("/preview")
def dem_preview(name: str):
    """DEM 元信息 + 地理范围 bbox=[xmin,ymin,xmax,ymax]（预览弹层用）。

    asc 解析文本头；hgt 由 SRTM 文件名推算；tif/tiff 走最小 GeoTIFF
    头解析；img 或解析失败时 bbox=null，前端仅展示元信息。
    """
    _safe_name(name)
    path = os.path.join(CFG["dem_dir"], name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="DEM 不存在")
    ext = os.path.splitext(name)[1].lower()
    meta = {"name": name, "size": os.path.getsize(path),
            "format": ext.lstrip(".").upper()}
    try:
        if ext == ".asc":
            info, bbox = _parse_asc(path)
        elif ext == ".hgt":
            info, bbox = _parse_hgt(name, path)
        elif ext in (".tif", ".tiff"):
            info, bbox = _parse_geotiff(path)
        else:
            info, bbox = {}, None
    except Exception as exc:
        logger.warning("DEM 头解析失败 %s: %s", name, exc)
        info, bbox = {}, None
    meta.update(info)
    meta["bbox"] = bbox
    return {"ok": 1, **meta}
