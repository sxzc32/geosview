# Contributing to GeoView

欢迎贡献！以下是参与方式和代码规范。

## 开发环境

```bash
# Python 3.9+
python3 -m pip install fastapi uvicorn httpx psycopg2-binary redis \
  paho-mqtt pyproj

# Node.js 18+
cd frontend && npm install
```

## 提交流程

1. **Fork** 本仓库
2. **分支**：`git checkout -b feat/xxx` 或 `git checkout -b fix/xxx`
3. **测试**：后端 `pytest backend/tests/`，前端 `npm test`
4. **提交**：`git commit -m "feat/fix: 简洁描述"`
5. **推送** → 创建 Pull Request

## 代码规范

### Python

- Python 3.9+ 语法，类型注解优先
- 后端文件顶部加版权头：

```python
# SPDX-License-Identifier: MIT
#
# Copyright (c) 2026 sxzc (xzc@example.com)
```

- FastAPI 路由函数命名：`snake_case`
- pyproj / numpy 为可选依赖，缺失时走上游 geos_svr 转发，不要硬依赖

### Vue 3

- Composition API + `<script setup>`
- 缩进 **2 空格**
- 组件命名 PascalCase：`MapCoverage.vue`
- 文件顶部加版权头（ESLint 忽略无影响）

### 前端构建

```bash
cd frontend && npm run build   # 输出到 backend/static/
```

构建产物目录不要手动改，全部通过 Vite 构建。

### Commit Message

```
feat: 新增 xxx 功能
fix: 修复 xxx 问题（关闭 #123）
docs: 更新 xxx 文档
refactor: 重构 xxx，无功能变化
perf: xxx 场景提速 10×
chore: 构建/配置调整
```

## 禁止事项

- 不要提交 `etc/*.cfg` 中的真实账号密码（用 `.example` 模板）
- 不要提交 `backend/static/` 的手动修改（必须 `npm run build`）
- 不要在代码中硬编码内网 IP / 端口（用 `etc/svr.cfg`）
- 不要删除 `logs/`、`run/`、`__pycache__/` 的 `.gitignore`
