# GeoView

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)
[![Vue](https://img.shields.io/badge/Vue-3-42b883.svg)](https://vuejs.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-009688.svg)](https://fastapi.tiangolo.com/)

> GeoServer（geos_svr C 后端）的可视化前端 + Python BFF 代理层。
> 后端 FastAPI 聚合 PostgreSQL / Redis / MQTT，统一空间几何、DEM 高程、
> 空域查询等查询入口并代理慢任务接口；前端 Vue 3 + Leaflet 提供交互式
> 地图、几何体画、覆盖模拟可视化、矢量-TIFF 融合预览、DEM 管理等功能。

## 技术栈

| 层 | 技术 |
|----|------|
| 前端 | Vue 3 (Composition API) + Vite + Leaflet + Element Plus + Axios |
| BFF | Python 3 + FastAPI + Uvicorn + httpx + psycopg2 + redis + paho-mqtt + pyproj |
| 上游 | [geos_svr](https://gitee.com/sxzc/geoserver)（C 实现的空间服务） |

## 目录结构

```
geosview/
├── frontend/           # Vue 3 前端（Vite 构建 → backend/static/）
│   └── src/views/      # 20+ 个页面组件
├── backend/
│   ├── app/            # FastAPI 路由 + 业务逻辑（geometry/airspace/analysis/...）
│   ├── static/         # 构建产物（Vite 输出目录）
│   ├── run.py          # 服务入口
│   └── tests/          # Python 后端测试
├── etc/                # 运行时配置（svr/db/redis/mqtt）
├── data/               # GeoJSON 数据（airspace.geojson）
├── bin/                # 启停脚本
└── doc/                # 文档
```

## 快速开始

### 前置条件

1. **已启动 geos_svr**（参考 [GeoServer README](https://gitee.com/sxzc/geoserver)）
2. **Python ≥ 3.9**
3. **Node.js ≥ 18**（前端构建）

### 后端安装

```bash
python3 -m pip install fastapi uvicorn httpx psycopg2-binary redis paho-mqtt pyproj
```

### 前端构建

```bash
cd frontend
npm install          # 私服源已在 .npmrc 中配置
npm run build        # 产物输出到 backend/static/
```

### 配置

```bash
cp etc/svr.cfg.example   etc/svr.cfg
cp etc/db.cfg.example    etc/db.cfg
cp etc/redis.cfg.example etc/redis.cfg   # 可选
cp etc/mqtt.cfg.example  etc/mqtt.cfg    # 可选
# 修改 geosvr_url 指向 geos_svr，basemap_url 指向瓦片服务
```

### 启动

```bash
bash bin/start.sh     # 后台启动，监听 http://0.0.0.0:8691
bash bin/stop.sh

# 或直接
python3 backend/run.py
```

### 验证

```bash
curl http://127.0.0.1:8691/api/health
curl http://127.0.0.1:8691/api/config
# 浏览器访问 http://127.0.0.1:8691/
```

## 功能页面一览

| 页面 | 路径 | 说明 |
|------|------|------|
| 首页 | `/` | 底图 + 空域叠加 |
| 几何 | `/geometry` | 50+ 几何运算交互式表单 |
| 空间查询 | `/geo-query` | 空间关系查询 |
| 矢量-TIFF 融合 | `/integrate` | 融合配置 + 结果预览 |
| DEM 融合 | `/dem` | DEM 高程融合管理 |
| 信号覆盖 | `/coverage` | LOS 射线模拟 + 结果可视化 |
| 转换 | `/convert` | 坐标转换 |
| 仿射变换 | `/affine` | 平移/缩放/旋转 |
| 处理 | `/process` | 缓冲区/简化/凸包等 |
| 量算 | `/measurement` | 距离/面积周长 |
| 分析 | `/analysis` | 空间分析 |
| 矢量对象 | `/vector` | 矢量 CRUD |
| 任务 | `/tasks` | 慢任务状态 + 产物下载 |

## 与 geos_svr 的关系

```
geosview 前端 (Vue3, :8691)
  │
  ▼
geosview BFF (FastAPI, Python)
  │  聚合层：参数校验 + pyproj 本地量算（有 numpy 时）
  │  代理层：慢任务/几何运算/DEM/矢量 转发上游
  ▼
geos_svr (C, :8690)
  ├── GEOS 几何运算
  ├── GDAL 栅格处理
  └── PostgreSQL 持久化
```

后端 config.py 中 `upstream_timeout` 控制代理超时，文件下载放宽至 300s。

## 文档

| 文档 | 内容 |
|------|------|
| [gis-ui.md](./doc/gis-ui.md) | UI 设计说明 |

## 贡献

见 [CONTRIBUTING.md](./CONTRIBUTING.md)。

## 安全

见 [SECURITY.md](./SECURITY.md)。

## 变更日志

见 [CHANGELOG.md](./CHANGELOG.md)。

## 作者

见 [AUTHORS.md](./AUTHORS.md)。

## License

[MIT](./LICENSE) © sxzc
