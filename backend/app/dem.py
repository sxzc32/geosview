# SPDX-License-Identifier: MIT
#
# Copyright (c) 2026 sxzc (xzc@example.com)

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
import zlib

import httpx
import shapefile
import uuid
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse

from .config import load_server_config

logger = logging.getLogger("geosview.dem")

CFG = load_server_config()
router = APIRouter(prefix="/api/dem")

_DEM_EXTS = {".tif", ".tiff", ".asc", ".hgt", ".img"}
_NAME_RE = re.compile(r"^[\w\u4e00-\u9fa5\-. ]+$")
_TASK_RE = re.compile(r"^[\w\-]+$")
_UID_RE = re.compile(r"^[a-f0-9]{32}$")
# 需求 20：分片上传。前端按 30K 切片顺序追加，规避大文件整体上传触发 413
_CHUNK_MAX = 64 * 1024
_UPLOAD_DIR = os.path.join(CFG["dem_dir"], ".upload")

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
            # 需求 69：附创建/修改时间（epoch 秒）；Linux 无原生创建时间，用状态变更时间 st_ctime 近似
            st = os.stat(path)
            dems.append({"name": f, "size": os.path.getsize(path),
                         "created_at": int(st.st_ctime), "updated_at": int(st.st_mtime)})
    return {"ok": 1, "dems": dems}


def _check_dem_name(name: str) -> str:
    """文件名 + 扩展名校验（分片上传 prepare / finish 共用）。"""
    name = _safe_name(name)
    if os.path.splitext(name)[1].lower() not in _DEM_EXTS:
        raise HTTPException(status_code=400,
                            detail="仅支持 " + "/".join(sorted(_DEM_EXTS)))
    return name


@router.post("/upload/prepare")
def dem_upload_prepare(body: dict):
    """分片上传准备（需求 20）：校验文件名，建空分片暂存会话。"""
    name = _check_dem_name(str(body.get("name") or ""))
    os.makedirs(_UPLOAD_DIR, exist_ok=True)
    uid = uuid.uuid4().hex
    try:
        open(os.path.join(_UPLOAD_DIR, uid + ".part"), "wb").close()
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"创建上传会话失败：{exc}")
    return {"ok": 1, "upload_id": uid, "name": name}


@router.post("/upload/chunk")
async def dem_upload_chunk(request: Request, upload_id: str, seq: int = -1):
    """追加分片（需求 20）：请求体为原始字节，按到达顺序顺序追加。

    前端 30K 切片顺序上传；单分片上限 64K，超出判定为切片错位拒绝。
    """
    if not _UID_RE.match(upload_id or ""):
        raise HTTPException(status_code=400, detail="非法 upload_id")
    data = await request.body()
    if not data or len(data) > _CHUNK_MAX:
        raise HTTPException(status_code=400, detail="分片大小非法")
    part = os.path.join(_UPLOAD_DIR, upload_id + ".part")
    if not os.path.isfile(part):
        raise HTTPException(status_code=404, detail="上传会话不存在，请重新开始")
    try:
        with open(part, "ab") as out:
            out.write(data)
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"写入失败：{exc}")
    return {"ok": 1, "seq": seq, "received": len(data)}


@router.post("/upload/finish")
def dem_upload_finish(body: dict):
    """完成分片上传（需求 20）：暂存分片落盘到 DEM 目录。"""
    uid = str(body.get("upload_id") or "")
    if not _UID_RE.match(uid):
        raise HTTPException(status_code=400, detail="非法 upload_id")
    name = _check_dem_name(str(body.get("name") or ""))
    part = os.path.join(_UPLOAD_DIR, uid + ".part")
    if not os.path.isfile(part):
        raise HTTPException(status_code=404, detail="上传会话不存在，请重新开始")
    os.makedirs(CFG["dem_dir"], exist_ok=True)
    dest = os.path.join(CFG["dem_dir"], name)
    try:
        size = os.path.getsize(part)
        os.replace(part, dest)
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"保存失败：{exc}")
    return {"ok": 1, "name": name, "size": size}


@router.get("/download")
def dem_download(name: str):
    """下载 DEM 原始文件（需求 27）：FileResponse 流式传输，浏览器端触发保存。"""
    name = _safe_name(name)
    path = os.path.join(CFG["dem_dir"], name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="DEM 不存在")
    return FileResponse(path, filename=name)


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
    if os.path.abspath(src) == os.path.abspath(dst):
        return {"ok": 1, "name": new}  # 同名提交幂等成功，避免与自身冲突报 409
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


@router.post("/coverage")
async def dem_coverage(body: dict):
    """提交覆盖计算任务（需求 24）：DEM 仅传文件名，组装绝对路径后转发上游。

    上游 geos_svr 以自身工作目录解析相对 dem_path 会报"DEM 加载失败"，
    故与 dem_merge 一致由本地组装绝对路径。
    """
    payload = dict(body)
    # 需求 91：高度必须为正数——负数会使上游 sqrt(2Rh+h²) 得 NaN，
    # 钳制比较全部失效，用户设的最大距离被无视、覆盖半径可膨胀数十倍
    alt = payload.get("altitude")
    if not isinstance(alt, (int, float)) or isinstance(alt, bool) or alt <= 0:
        raise HTTPException(status_code=400, detail="高度必须为大于 0 的数值（米）")
    dem = str(payload.get("dem_path") or "").strip()
    if dem:
        dem = _safe_name(dem)
        dem_abs = os.path.join(CFG["dem_dir"], dem)
        if not os.path.isfile(dem_abs):
            raise HTTPException(status_code=404, detail="DEM 不存在")
        payload["dem_path"] = dem_abs
    try:
        resp = await _client.post(f"{CFG['geosvr_url']}/api/geos/coverage",
                                  json=payload)
    except httpx.HTTPError as exc:
        logger.warning("上游不可达 coverage: %s", exc)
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
# 预览只解析需要的标签：256/257 宽高，33550 像元尺度，33922 定位点
_TIFF_TAGS = {256, 257, 33550, 33922}
# 渲染额外需要：258 位深 / 259 压缩 / 273 条带偏移 / 277 波段数 /
# 278 每条带行数 / 279 条带字节数 / 339 采样格式
_TIFF_RENDER_TAGS = _TIFF_TAGS | {258, 259, 273, 277, 278, 279, 339}
_TIFF_SIZE = {1: 1, 3: 2, 4: 4, 5: 8, 11: 4, 12: 8}
_ASC_KEYS = ("ncols", "nrows", "xllcorner", "yllcorner", "xllcenter",
             "yllcenter", "cellsize", "nodata_value")


def _parse_asc(path: str):
    """ESRI ASCII Grid 文本头 → (info, bbox=[xmin,ymin,xmax,ymax])。"""
    head = {}
    with open(path, encoding="utf-8", errors="ignore") as f:
        for _ in range(6):
            parts = (f.readline() or "").split()
            if len(parts) >= 2 and parts[0].lower() in _ASC_KEYS:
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


def _read_tiff_tags(path: str, wanted: set):
    """读第一个 IFD 的指定标签 → (字节序'<'/'>', {tag: 值元组})。

    RATIONAL 按 uint32 分子/分母对除算；解析失败返回 (None, {})。
    """
    with open(path, "rb") as f:
        head = f.read(8)
        if len(head) < 8 or head[:2] not in (b"II", b"MM"):
            return None, {}
        e = "<" if head[:2] == b"II" else ">"
        if struct.unpack(e + "H", head[2:4])[0] != 42:
            return None, {}
        (off,) = struct.unpack(e + "I", head[4:8])
        f.seek(off)
        (n,) = struct.unpack(e + "H", f.read(2))
        tags = {}
        for _ in range(n):
            ent = f.read(12)
            if len(ent) < 12:
                return None, {}
            tag, typ, cnt = struct.unpack(e + "HHI", ent[:8])
            if tag not in wanted:
                continue  # StripOffsets 等未申请的条目跳过，不读值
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
                        e + {1: "B", 3: "H", 4: "I", 11: "f", 12: "d"}[typ] * cnt,
                        raw)
            except struct.error:
                return None, {}
        return e, tags


def _parse_geotiff(path: str):
    """最小 GeoTIFF 头解析（不依赖 GDAL）：读第一个 IFD 的
    ImageWidth/ImageLength/ModelPixelScale/ModelTiepoint 推算范围。"""
    _, tags = _read_tiff_tags(path, _TIFF_TAGS)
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

# ---------- 渲染：DEM 灰度/地形着色出图（纯 stdlib PNG，底图叠加用） ----------

def _read_asc_grid(path: str):
    """asc 文本头之后的栅格值 → (grid 行列表, nodata)。"""
    head, head_lines = {}, 0
    with open(path, encoding="utf-8", errors="ignore") as f:
        for _ in range(6):
            line = f.readline()
            if not line:
                break
            parts = line.split()
            if len(parts) >= 2 and parts[0].lower() in _ASC_KEYS:
                head[parts[0].lower()] = parts[1]
                head_lines += 1
            else:
                break
        body = f.read()
    if head_lines == 0 or not {"ncols", "nrows"} <= head.keys():
        return None, None
    ncols, nrows = int(float(head["ncols"])), int(float(head["nrows"]))
    if ncols <= 0 or nrows <= 0 or ncols * nrows > 64_000_000:
        return None, None
    try:
        vals = [float(t) for t in body.split()]
    except ValueError:
        return None, None
    if len(vals) < ncols * nrows:
        return None, None
    nodata = float(head.get("nodata_value", -9999))
    return [vals[r * ncols:(r + 1) * ncols] for r in range(nrows)], nodata


def _read_hgt_grid(path: str):
    """SRTM .hgt 大端 int16 方阵 → (grid, nodata)。行序北→南。"""
    side = int(round((os.path.getsize(path) // 2) ** 0.5))
    if side <= 0:
        return None, None
    with open(path, "rb") as f:
        data = f.read(side * side * 2)
    if len(data) < side * side * 2:
        return None, None
    vals = struct.unpack(">%dh" % (side * side), data)
    return [list(vals[r * side:(r + 1) * side]) for r in range(side)], -32768.0


def _read_tiff_grid(path: str):
    """未压缩单波段 GeoTIFF 条带数据 → (grid, nodata)。

    支持 16/32 位整型与 32/64 位浮点；压缩/多波段/其它位深返回 None。
    """
    e, tags = _read_tiff_tags(path, _TIFF_RENDER_TAGS)
    if not e:
        return None, None
    w, h = tags.get(256), tags.get(257)
    comp = tags.get(259, (1,))[0]
    offs, cnts = tags.get(273), tags.get(279)
    if not (w and h and offs and cnts and len(offs) == len(cnts)):
        return None, None
    if comp != 1 or tags.get(277, (1,))[0] != 1:
        return None, None  # 压缩 / 多波段不支持
    bits = tags.get(258, (16,))[0]
    sfmt = tags.get(339, (1,))[0]  # 1 uint / 2 int / 3 float
    if bits == 16:
        code = "H" if sfmt == 1 else "h"
    elif bits == 32 and sfmt == 3:
        code = "f"
    elif bits == 32:
        code = "I" if sfmt == 1 else "i"
    elif bits == 64 and sfmt == 3:
        code = "d"
    else:
        return None, None
    rows_total, cols = int(h[0]), int(w[0])
    if rows_total <= 0 or cols <= 0 or rows_total * cols > 64_000_000:
        return None, None
    vals = []
    with open(path, "rb") as f:
        for off, cnt in zip(offs, cnts):
            f.seek(int(off))
            raw = f.read(int(cnt))
            vals.extend(struct.unpack(e + "%d%s" % (len(raw) * 8 // bits, code), raw))
    if len(vals) < rows_total * cols:
        return None, None
    grid = [list(vals[r * cols:(r + 1) * cols]) for r in range(rows_total)]
    if sfmt == 3:
        return grid, float("nan")  # 浮点：NaN 视为 nodata
    return grid, -32768.0 if bits == 16 else -9999.0


def _read_tiff_grid_pil(path: str):
    """PIL+numpy 兜底：压缩（LZW/DEFLATE 等）/ 8 位 GeoTIFF → 灰度网格。

    纯 stdlib 的 _read_tiff_grid 仅支持未压缩 16/32/64 位单波段条带；
    上游融合产物与外源 DEM 多为压缩 8/16 位，此路径取首波段出图。
    大图先块均值降采样至 ≤1024，避免纯 Python 逐像元循环卡顿。
    """
    try:
        import numpy as np
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None
        im = Image.open(path)
        w, h = im.size
        if w <= 0 or h <= 0:
            return None, None
        # 出图上限 1024：大图（亿级像元）先用 PIL BOX 框缩放降采样，
        # 避免 np.asarray 展开全图造成数 GB 内存峰值（只需一份解码缓冲）
        scale = max(w, h) / 1024
        if scale > 1:
            out = (max(1, round(w / scale)), max(1, round(h / scale)))
            try:
                im = im.resize(out, Image.BOX)
            except Exception:  # 个别模式（I;16/P 等）不支持 BOX，转 8/32 位再缩
                im = im.convert("I" if im.mode not in
                                ("P", "PA", "RGB", "RGBA", "LA",
                                 "CMYK", "YCbCr") else "L").resize(out, Image.BOX)
        if im.mode in ("P", "PA", "RGB", "RGBA", "LA", "CMYK", "YCbCr"):
            im = im.convert("L")
        arr = np.asarray(im)
        if arr.ndim == 3:  # 未列出的多波段模式取首波段
            arr = arr[..., 0]
        if arr.ndim != 2:
            return None, None
        nrows, ncols = arr.shape
        if nrows <= 0 or ncols <= 0:
            return None, None
        vals = arr.tolist()
        if np.issubdtype(arr.dtype, np.floating):
            nodata = float("nan")
        elif arr.dtype == np.int16:
            nodata = -32768.0
        else:
            nodata = -9999.0
        return vals, nodata
    except Exception as exc:
        logger.warning("PIL 读取失败 %s: %s", path, exc)
        return None, None


def _is_nodata(v, nodata):
    return v != v or (nodata is not None and v == nodata)  # NaN 或命中 nodata


def _downsample(grid, nodata, max_px):
    """块均值降采样 → (rows=[[(v, ok)]], vmin, vmax)。ok=False 表示空块。"""
    nrows, ncols = len(grid), len(grid[0])
    scale = max(nrows, ncols) / max(1, min(int(max_px), 1024))
    if scale > 1:
        out_h = max(1, round(nrows / scale))
        out_w = max(1, round(ncols / scale))
    else:
        out_h, out_w = nrows, ncols
    vmin, vmax = float("inf"), float("-inf")
    rows = []
    for r in range(out_h):
        r0 = round(r * nrows / out_h)
        r1 = max(round((r + 1) * nrows / out_h), r0 + 1)
        row = []
        for c in range(out_w):
            c0 = round(c * ncols / out_w)
            c1 = max(round((c + 1) * ncols / out_w), c0 + 1)
            acc, cnt = 0.0, 0
            for rr in grid[r0:r1]:
                for v in rr[c0:c1]:
                    if not _is_nodata(v, nodata):
                        acc += v
                        cnt += 1
                        if v < vmin:
                            vmin = v
                        if v > vmax:
                            vmax = v
            row.append((acc / cnt, True) if cnt else (0.0, False))
        rows.append(row)
    if vmin == float("inf"):
        return rows, None, None
    return rows, vmin, vmax


# 地形着色 ramp（低→高：绿 / 浅绿 / 黄 / 棕 / 灰白）
_RAMP = [(0.0, (66, 140, 92)), (0.3, (152, 200, 118)), (0.55, (240, 224, 132)),
         (0.78, (186, 142, 94)), (1.0, (238, 234, 226))]


def _colorize(t):
    for (t0, c0), (t1, c1) in zip(_RAMP, _RAMP[1:]):
        if t <= t1:
            k = 0.0 if t1 <= t0 else (t - t0) / (t1 - t0)
            return tuple(round(a + (b - a) * k) for a, b in zip(c0, c1))
    return _RAMP[-1][1]


def _png_bytes(width, height, rgb_rows):
    """打包 8bit RGB PNG（filter 0，纯 stdlib）。"""
    raw = b"".join(b"\x00" + bytes(row) for row in rgb_rows)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def _render_response(name: str, path: str, mode: str, max_px: int, meta: int):
    """共用渲染管线：按扩展名读网格 → 降采样 → 着色出图。

    meta=1 返回 JSON 元信息（高程范围/出图尺寸），否则返回 PNG。
    仅支持能解析出高程网格的格式（asc / hgt / 未压缩单波段 GeoTIFF）。
    """
    ext = os.path.splitext(name)[1].lower()
    try:
        if ext == ".asc":
            grid, nodata = _read_asc_grid(path)
        elif ext == ".hgt":
            grid, nodata = _read_hgt_grid(path)
        elif ext in (".tif", ".tiff"):
            grid, nodata = _read_tiff_grid(path)
            if grid is None:  # 压缩 / 8 位等交由 PIL+numpy 兜底
                grid, nodata = _read_tiff_grid_pil(path)
        else:
            grid, nodata = None, None
    except Exception as exc:
        logger.warning("DEM 读取失败 %s: %s", name, exc)
        grid, nodata = None, None
    if not grid:
        raise HTTPException(status_code=422,
                            detail="该格式暂不支持渲染（仅 asc / hgt / 未压缩 GeoTIFF）")
    rows, vmin, vmax = _downsample(grid, nodata, max_px)
    if vmin is None:
        raise HTTPException(status_code=422, detail="无有效高程样本（全为 NoData）")
    out_h, out_w = len(rows), len(rows[0])
    span = (vmax - vmin) or 1.0
    png_rows = []
    for row in rows:
        line = bytearray()
        for v, ok in row:
            if ok:
                rgb = _colorize((v - vmin) / span) if mode == "color" \
                    else (round((v - vmin) / span * 255),) * 3
            else:
                rgb = (0, 0, 0)
            line.extend(rgb)
        png_rows.append(line)
    if meta:
        return {"ok": 1, "name": name, "mode": mode,
                "elev_min": round(vmin, 3), "elev_max": round(vmax, 3),
                "width": out_w, "height": out_h}
    resp = Response(content=_png_bytes(out_w, out_h, png_rows),
                    media_type="image/png")
    resp.headers["Cache-Control"] = "no-cache"
    resp.headers["X-Elev-Min"] = f"{vmin:.3f}"
    resp.headers["X-Elev-Max"] = f"{vmax:.3f}"
    return resp


@router.get("/render")
def dem_render(name: str, mode: str = "color", max_px: int = 512, meta: int = 0):
    """DEM 渲染出图：地形着色 / 灰度 PNG，供预览弹层叠加在底图上。

    仅支持能解析出高程网格的格式（asc / hgt / 未压缩单波段 GeoTIFF），
    img 或压缩 TIFF 返回 422。meta=1 时返回 JSON（高程范围与出图尺寸）。
    """
    _safe_name(name)
    if mode not in ("color", "gray"):
        raise HTTPException(status_code=400, detail="mode 须为 color / gray")
    max_px = max(64, min(int(max_px), 1024))
    path = os.path.join(CFG["dem_dir"], name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="DEM 不存在")
    resp = _render_response(name, path, mode, max_px, meta)
    if meta and isinstance(resp, dict):
        resp["url"] = f"/api/dem/render?name={name}&mode={mode}&max_px={max_px}"
    return resp


@router.get("/task-render")
def task_render(task_id: str, name: str, mode: str = "color",
                max_px: int = 512, meta: int = 0):
    """任务中心预览（需求 19）：渲染上游任务产物目录中的 TIF 出图。

    与 /render 同一管线，仅数据源改为 geos_output_dir/<task_id>/<name>；
    产物多为融合/覆盖 TIF，其它格式返回 422 由前端降级提示。
    """
    if not _TASK_RE.match(task_id or ""):
        raise HTTPException(status_code=400, detail="非法任务号")
    _safe_name(name)
    if mode not in ("color", "gray"):
        raise HTTPException(status_code=400, detail="mode 须为 color / gray")
    max_px = max(64, min(int(max_px), 1024))
    path = os.path.join(CFG["geos_output_dir"], task_id, name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="任务产物不存在")
    resp = _render_response(name, path, mode, max_px, meta)
    if meta and isinstance(resp, dict):
        resp["url"] = (f"/api/dem/task-render?task_id={task_id}&name={name}"
                       f"&mode={mode}&max_px={max_px}")
    return resp
