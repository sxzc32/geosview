# Changelog

本文件记录 GeoView 的重要变更，遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/) 规范，
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

---

## [Unreleased]

### Added

- 无

### Changed

- 无

### Fixed

- 无

### Removed

- 无

---

## [1.0.0] - 2026-11-26

### Added

- 初始开源版本（内部已稳定运行数月）
- **Vue 3 前端**：20+ 页面组件，Leaflet 交互式地图
- **FastAPI BFF**：聚合 PostgreSQL/Redis/MQTT + 代理 geos_svr
- 几何运算交互式表单（50+ op）
- 信号覆盖模拟 + 结果可视化
- 矢量-TIFF 融合配置与预览
- DEM 管理与高程融合
- 空域叠加图层（GeoJSON）
- 2 个 Python 后端测试 + 2 个前端测试

### Fixed

- geometry_metric.py numpy 改为惰性 import，缺失时降级转发上游（CPU 指令集不兼容场景）

### Security

- etc/*.cfg 加入 .gitignore，新增 etc/*.cfg.example 模板
- 源代码添加 SPDX-License-Identifier: MIT 版权头
- 新增 LICENSE (MIT)、CONTRIBUTING.md、SECURITY.md、AUTHORS.md、README.md
- 修复前端硬编码旧网段 `192.168.12.254`（共 4 处）
