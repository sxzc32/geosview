# SPDX-License-Identifier: MIT
#
# Copyright (c) 2026 sxzc (xzc@example.com)

# -*- coding: utf-8 -*-
"""配置加载：etc/svr.cfg（Web 端口、上游 geos_svr 地址等）。"""
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))))


def _parse_kv_file(path):
    """解析 key=value 配置文件，'#' 开头为注释。"""
    result = {}
    if not os.path.exists(path):
        return result
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                key, _, val = line.partition("=")
                result[key.strip()] = val.strip()
    return result


def load_server_config():
    kv = _parse_kv_file(os.path.join(PROJECT_ROOT, "etc", "svr.cfg"))

    def _abs(rel):
        """相对 PROJECT_ROOT 的路径转绝对路径。"""
        return os.path.normpath(os.path.join(PROJECT_ROOT, rel))

    return {
        "web_port": int(kv.get("web_port", "8691")),
        "bind_address": kv.get("bind_address", "0.0.0.0"),
        "log_level": kv.get("log_level", "info"),
        "geosvr_url": kv.get("geosvr_url",
                             "http://127.0.0.1:8690").rstrip("/"),
        "upstream_timeout": float(kv.get("upstream_timeout", "60")),
        "dem_dir": _abs(kv.get("dem_dir", "../geosserver/data/dem")),
        "geos_output_dir": _abs(kv.get("geos_output_dir",
                                       "../geosserver/data/output")),
        # 数据融合矢量要素落盘目录（geos_svr 需要文件路径，绝对路径传递）
        # 注意：上游仓库目录名是 geosserver（9 字符单 s），拼写勿错
        "vector_dir": _abs(kv.get("vector_dir", "../geosserver/data/vector")),
        # 空域叠加图层 GeoJSON（预览弹层底图上叠加；文件缺失时前端不叠加）
        "airspace_file": _abs(kv.get("airspace_file", "data/airspace.geojson")),
        # 底图瓦片默认地址。生产环境务必在 etc/svr.cfg 中显式设置 basemap_url。
        # 此处 fallback 仅在 svr.cfg 缺失该配置时兜底，避免引用废弃内网 IP。
        "basemap_url": kv.get(
            "basemap_url",
            "http://127.0.0.1:7781/tiles/gdwx/{z}/{x}/{y}.jpeg"),
    }
