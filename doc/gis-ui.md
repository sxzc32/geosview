# geosview GIS 功能前端说明

geosview 前端（Vue3 + Element Plus + Leaflet）的地理空间功能使用说明，覆盖
「空间对象」「几何计算」两个页签及配套工具。

- 后端接口参考：`geosserver/doc/geos_api.md`
- 页面源码：`frontend/src/views/Features.vue`、`frontend/src/views/Geometry.vue`
- 预览组件：`frontend/src/views/components/MapPreview.vue`
- 解析工具：`frontend/src/wkt.js`
- 单测：`frontend/tests/wkt.test.mjs`（`npm test`）

## 空间对象页签（Features.vue）

对后端 `geos_features` 表的可视化管理，典型用途：电子围栏维护、设备/站点落点、
辖区范围录入。

功能布局（左右 13/11 分栏，右侧为地图联动）：

- **列表与过滤**：按类别（fclass）、名称关键字过滤，分页浏览；点击行可在地图上高亮。
- **新建 / 编辑**：对话框内填写名称、类别、WKT 与属性 JSON（实时校验），内嵌
  MapPreview 预览几何形状。
- **删除**：行内删除，二次确认。
- **空间关系查询面板**：输入/粘贴 WKT，选择关系（intersects、contains、within、
  touches、crosses、overlaps、disjoint、equals、covers、covered_by 共 10 种），
  可按类别过滤，结果列表与地图联动展示。

对应 API 封装（`src/api.js` 的 `featureApi`）：

```js
featureApi.list(params)            // GET /geos/features?fclass=&q=&bbox=&limit=&offset=
featureApi.get(id)                 // GET /geos/features/<id>
featureApi.create(data)            // POST /geos/features  {name, fclass?, wkt, properties?}
featureApi.update(id, data)        // PUT /geos/features/<id>
featureApi.remove(id)              // DELETE /geos/features/<id>
featureApi.query(data)             // POST /geos/features/query {wkt, relation, fclass?}
```

## 几何计算页签（Geometry.vue）

对后端 `/api/geos/geometry` 58 个算子的交互式调用面板，算子按 11 组下拉分组：

| 分组 | 算子 |
|---|---|
| 类型与量值 | type, num_points, area, length, perimeter, length_3d, distance |
| 构造变换 | buffer, convex_hull, concave_hull, envelope, centroid, simplify, make_valid |
| 扩展分析 | voronoi, delaunay, triangulate, skeleton |
| 扩展处理 | densify, boundary, intersection_precise, extract_unique_points, normalize |
| 仿射变换 | affine, translate, scale, rotate |
| 扩展量算 | hausdorff, frechet, distance_3d, distance_nearest, distance_nearest_3d |
| 有效性 | is_valid, is_simple, is_empty, is_closed |
| 叠置分析 | intersection, union, difference, sym_difference |
| 关系判断 | intersects, contains, within, equals, touches, crosses, overlaps, disjoint, covers, covered_by, relate, relate_pattern |
| 几何属性 | dimension, coordinate_dimension, num_geometries, num_interior_rings |
| 转换辅助 | to_wkb, from_wkb |

交互说明：

- 大多数算子需要「几何 A」（wkt1）；双几何算子另提供「几何 B」（wkt2）；
  `from_wkb` 用 hex 文本框代替 wkt1；`relate_pattern` 需填 DE-9IM 模式串。
- 输入自动识别为 WKT（正则判定），几何类结果进入绿色「结果」预览；
  距离类结果（如 `distance_nearest`）直接格式化显示最近点对坐标。
- 计算结果的三类展示：WKT 文本、数值、布尔，并配地图可视化。

## MapPreview 组件

轻量 WKT 地图预览组件，底图与主图共用 Leaflet 配置（`maxNativeZoom: 10`，
底图地址来自后端 `/api/config` 的 `basemap_url`，可热切换）。

```vue
<MapPreview
  :wkt-a="wktA"      <!-- 蓝：几何 A / 结果 -->
  :wkt-b="wktB"      <!-- 红：几何 B，可选 -->
  :wkt-r="wktR"      <!-- 绿：计算结果，可选 -->
  :height="300"
  :legend="true"
  legend-a="几何 A / 结果" legend-b="几何 B" legend-r="结果"
  tab-name="geometry"  <!-- 所属页签名，切回时自动 invalidateSize -->
/>
```

- 三条 WKT 分别以蓝/红/绿渲染，自动 fitBounds 到全部几何。
- 组件内部 `inject('activeTab')` 监听页签切换，容器从隐藏变为可见时调用
  `invalidateSize()` 修复 0 尺寸问题（配合页签 `lazy` 懒渲染）。

## wkt.js 解析工具

零依赖 WKT 解析（无第三方库，配套单测见 `tests/wkt.test.mjs`）：

```js
import { parseWKT, forEachPoint, bboxOf } from '@/wkt.js'

const r = parseWKT('POLYGON ((0 0, 4 0, 4 4, 0 4, 0 0))')
// => { type: 'POLYGON', dim: 2, coordinates: [[[0,0],[4,0],[4,4],[0,4],[0,0]]] }
```

- `parseWKT(text)` → `{type, dim, coordinates}`；支持 Z/ZM 维度、全部 7 类几何
  （GEOMETRYCOLLECTION 递归）、MULTIPOINT 双形态、科学计数法；非法输入返回 `null`。
- `forEachPoint(parsed, cb)`：遍历结构内全部坐标点，回调返回 `false` 提前终止。
- `bboxOf(parsed)` → `[minLat, minLng, maxLat, maxLng]`（Leaflet fitBounds 约定），
  空几何返回 `null`。

coordinates 层级约定：点 `[x,y,(z)]`；线/环为点数组；面为环数组；多点/多线/多面
逐级嵌套；集合为子结构数组。

## 场景映射

| 场景 | 推荐功能组合 |
|---|---|
| 设备部署选址 | 空间对象落点（features CRUD）+ concave_hull + distance_nearest |
| 电子围栏告警 | features 新建围栏 + query(contains/intersects) 轮询 |
| 辖区统计 | features(bbox 检索) + intersection / area |
| 轨迹比对 | hausdorff（整体差异）+ frechet（走向顺序相似度） |
| 站点服务划分 | voronoi（泰森多边形）+ delaunay |
| 影像出图 | DEM/coverage 页签（既有功能）+ envelope |

## 开发

```bash
cd frontend
npm run dev      # 开发
npm run build    # 构建产物入库 backend/static/
npm test         # wkt.js 单测（21 用例）
```
