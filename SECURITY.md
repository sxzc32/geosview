# Security Policy

## 报告安全漏洞

如在 GeoView 中发现安全漏洞（包括但不限于代理 SSRF、路径穿越、敏感信息泄露、
上游 geos_svr 接口透传风险等），请**不要**在 Issue 或公开 PR 中披露。

**请通过以下方式安全报告：**

- 邮件：xzc@example.com（请使用 PGP 加密，指纹后段 6B8C A5D2）

我们会在 72 小时内回复，并在完成修复后 7 天内发布安全公告。

## 已知风险与防护

| 风险 | 现状 | 缓解措施 |
|------|------|---------|
| etc/*.cfg 泄露 | .gitignore 忽略真实配置，提供 .example 模板 | 生产部署用环境变量注入敏感值 |
| 代理 SSRF | geos_svr 地址硬配置在 etc/svr.cfg | 非动态传入，前端不可修改 |
| 前端代理接口滥用 | 文件下载接口做了文件名校验 | 禁止 `..` 与绝对路径 |
| pyproj / numpy 缺失 | 可选依赖，缺失时降级转发上游 | 见 `geometry_metric.py` 的惰性 import |

## 合规

- MIT License，使用本项目 **不需要** 额外授权
- 上游依赖许可证：FastAPI (MIT)、pyproj (MIT)、NumPy (BSD-3-Clause)

## 更新

本文档版本 `v1.0`，最后更新 2026-11-26。
