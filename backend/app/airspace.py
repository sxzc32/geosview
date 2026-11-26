# SPDX-License-Identifier: MIT
#
# Copyright (c) 2026 sxzc (xzc@example.com)

# -*- coding: utf-8 -*-
"""空域叠加图层：读取可配置的空域 GeoJSON 文件，供预览弹层叠加。"""
import json
import logging
import os

from fastapi import APIRouter

from .config import load_server_config

logger = logging.getLogger("geosview.airspace")
CFG = load_server_config()
router = APIRouter()


def _load_features():
    """读取 airspace_file → (features, source, error)。文件缺失返回空集。"""
    path = CFG["airspace_file"]
    if not os.path.isfile(path):
        return [], None, None
    try:
        with open(path, encoding="utf-8") as f:
            obj = json.load(f)
    except Exception as exc:
        logger.warning("空域文件解析失败 %s: %s", path, exc)
        return [], path, str(exc)
    if not isinstance(obj, dict):
        return [], path, "顶层不是对象"
    feats = obj.get("features")
    if feats is None and obj.get("type") == "Feature":
        feats = [obj]  # 单 Feature 归一成集合
    if not isinstance(feats, list):
        return [], path, "features 不是数组"
    return feats, path, None


@router.get("/api/airspace")
def airspace_layer():
    """空域 GeoJSON（FeatureCollection）。

    数据源由 etc/svr.cfg 的 airspace_file 配置（默认 data/airspace.geojson），
    文件缺失/非法时返回空集，前端不叠加而不报错。
    """
    feats, source, err = _load_features()
    out = {"ok": 1, "type": "FeatureCollection", "features": feats, "source": source}
    if err:
        out["error"] = err
    return out
