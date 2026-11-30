// SPDX-License-Identifier: MIT
//
// Copyright (c) 2026 sxzc (xzc@example.com)

<template>
  <div class="map-sketch">
    <div ref="mapEl" class="sketch-map" :style="{ height: height + 'px' }"></div>
    <!-- 需求 104：多点入口并入左上角工具条（标注点图标下方），地图下方的独立按钮已移除 -->
    <div v-if="drawing && hType !== 'marker'" class="sketch-bar">
      <span>已绘 <b>{{ vertexCount }}</b> 点（{{ hType === 'polygon' ? '面至少 3 点' : hType === 'multipoint' ? '多点至少 1 点' : '线至少 2 点' }}）</span>
      <el-button size="small" type="primary" :disabled="vertexCount < minPts" @click="finishDraw">完成</el-button>
      <el-button size="small" :disabled="!vertexCount" @click="undoVertex">撤销一点</el-button>
      <el-button size="small" type="danger" plain @click="cancelDraw">取消</el-button>
      <span class="hint">右键 / 双击地图也可完成</span>
    </div>
    <div class="sketch-foot">
      <span class="hint">地图左上角工具手绘：标注点 / 折线 / 多边形 / 多点（标注点下方），绘制完成自动弹出录入表单</span>
      <span class="hint">蓝 = 列表要素，橙 = 选中要素，点击要素可定位到表格行</span>
    </div>

    <!-- 需求 104：多点完成后弹"统一海拔 Z"对话框；全部几何类型（点/线/面/多点）统一入口 -->
    <el-dialog v-model="altDlg.visible" :title="altDlg.title || '统一海拔 Z（可选，0 表示未指定）'" width="380px" destroy-on-close>
      <el-form label-width="100px">
        <el-form-item label="统一海拔 Z">
          <el-input-number v-model="altDlg.value" :precision="3" :step="10" controls-position="right" style="width: 200px" />
          <div class="hint">单位米（默认 0；点击「确定」应用到全部顶点，「取消」则不加 Z）</div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="cancelAltDlg">取消</el-button>
        <el-button type="primary" @click="confirmAltDlg">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, inject, onMounted, onBeforeUnmount } from 'vue'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import 'leaflet-draw'
import 'leaflet-draw/dist/leaflet.draw.css'
import { configApi } from '../../api'
import { addZToGeojson } from '../../wkt'
import { TILES_DEFAULT } from '../../gisenv'

// ---- 内置闭合手势摘除（需求 18 根治）----
// leaflet-draw 1.0.4 每次加顶点都会经 _updateFinishHandler 动态挂载闭合手势：
// 多边形=点击起点闭合 + 双击尾点闭合；折线=点击尾点闭合。
// 手势挂在 DRAWVERTEX 事件之后，事后 .off 永远慢一拍，且 Leaflet 1.9 的
// _listens 严格匹配 context，必须带同样 context 才能 off。
// 故直接置空该方法，从源头禁用全部内置闭合；完成统一走右键 / 双击地图 / 「完成」按钮。
if (L.Draw && L.Draw.Polyline) L.Draw.Polyline.prototype._updateFinishHandler = function () {}
if (L.Draw && L.Draw.Polygon) L.Draw.Polygon.prototype._updateFinishHandler = function () {}

// ---- 手绘只能 3 点根治（2026-10-09 第三次复发）----
// 根因 1：leaflet-draw 每次 _onMouseDown 置 _disableMarkers=true，依赖
// _enableNewMarkers 的 50ms setTimeout 复位；在节流的 WebView 里回调不执行，
// 状态永久卡死，后续点击全部被 _onMouseDown 的 !_disableMarkers 守卫吞掉。
// 置空这对方法（仅用于防触屏双击重入，桌面鼠标绘制无副作用）。
if (L.Draw && L.Draw.Polyline) {
  L.Draw.Polyline.prototype._disableNewMarkers = function () {}
  L.Draw.Polyline.prototype._enableNewMarkers = function () {}
}
if (L.Draw && L.Draw.Polygon) {
  L.Draw.Polygon.prototype._disableNewMarkers = function () {}
  L.Draw.Polygon.prototype._enableNewMarkers = function () {}
}
// 根因 2：顶点 marker 默认可交互，点击落入已有顶点 8x8 热区时被 marker
// 吞掉（内置闭合手势已摘除，其 click 监听已无用），导致该点加不上。
// 覆写 _createMarker 置 interactive:false，让点击始终落到 _mouseMarker 上。
function _patchCreateMarker(proto) {
  proto._createMarker = function (latlng) {
    var marker = new L.Marker(latlng, {
      icon: this.options.icon,
      zIndexOffset: this.options.zIndexOffset * 2,
      interactive: false
    })
    this._markerGroup.addLayer(marker)
    return marker
  }
}
if (L.Draw && L.Draw.Polyline) _patchCreateMarker(L.Draw.Polyline.prototype)
if (L.Draw && L.Draw.Polygon) _patchCreateMarker(L.Draw.Polygon.prototype)

// 根因 3（真正元凶）：leaflet-draw 1.0.4 L.GeometryUtil.readableArea 中
// `type = typeof isMetric` 使用了未声明变量 type，打包为 ES Module（严格模式）
// 后，showArea 开启且顶点达 3 个触发首次面积计算时抛 ReferenceError，
// 异常沿 _vertexChanged → _onMouseUp 传播，令 _clickHandled 无法复位，
// 后续点击全被 _onMouseDown 守卫吞掉——表现为手绘只能画 3 个点。
// 用声明了 type 的正确实现覆写（defaultPrecision 为库内私有变量，需本地重建）。
if (L.GeometryUtil && L.GeometryUtil.formattedNumber) {
  var _fmt = L.GeometryUtil.formattedNumber
  var _areaPrec = { km: 2, ha: 2, m: 0, mi: 2, ac: 2, yd: 0, ft: 0, nm: 2 }
  L.GeometryUtil.readableArea = function (area, isMetric, precision) {
    var type, areaStr, units
    var prec = L.Util.extend({}, _areaPrec, precision)
    if (isMetric) {
      units = ['ha', 'm']
      type = typeof isMetric
      if (type === 'string') {
        units = [isMetric]
      } else if (type !== 'boolean') {
        units = isMetric
      }
      if (area >= 1000000 && units.indexOf('km') !== -1) {
        areaStr = _fmt(area * 0.000001, prec['km']) + ' km²'
      } else if (area >= 10000 && units.indexOf('ha') !== -1) {
        areaStr = _fmt(area * 0.0001, prec['ha']) + ' ha'
      } else {
        areaStr = _fmt(area, prec['m']) + ' m²'
      }
    } else {
      area /= 0.836127 // 平方码换算
      if (area >= 3097600) {
        areaStr = _fmt(area / 3097600, prec['mi']) + ' mi²'
      } else if (area >= 4840) {
        areaStr = _fmt(area / 4840, prec['ac']) + ' acres'
      } else {
        areaStr = _fmt(area, prec['yd']) + ' yd²'
      }
    }
    return areaStr
  }
}

const props = defineProps({
  /** GeoJSON Feature 数组（列表数据可视化） */
  features: { type: Array, default: () => [] },
  /** 选中要素 id（高亮 + 定位） */
  selectedId: { type: Number, default: null },
  height: { type: Number, default: 500 },
  center: { type: Array, default: () => [39.95, 116.05] },
  zoom: { type: Number, default: 10 },
  /** 查询几何（GeoJSON geometry，紫色虚线渲染；几何查询页用） */
  queryGeom: { type: Object, default: null },
  /** 绘制完成后是否保留手绘原始图层（查询页由 queryGeom 统一渲染，需置 false） */
  keepDrawn: { type: Boolean, default: true },
  /** 所属二级页签名（隐藏时容器为 0，切回后需 invalidateSize） */
  tabName: { type: String, default: '' },
  /** 高度模式：'2d' 不弹 Z 对话框直接 emit；'3d' 弹统一海拔输入 */
  dims: { type: String, default: '2d' }
})
const emit = defineEmits(['created', 'select'])

const mapEl = ref(null)
let map = null
let layerGroup = null
let tileLayer = null
let drawControl = null

// 绘制状态条：绘制中显示点数，并提供完成 / 撤销 / 取消（弥补摘掉内置闭合手势后的完成途径）
const drawing = ref(false)
const vertexCount = ref(0)
const hType = ref('')
const minPts = computed(() => (hType.value === 'polygon' ? 3 : hType.value === 'multipoint' ? 1 : 2))

// ---- 需求：3D 点 / 多点 —— 海拔 Z 输入对话框 ----
// 手绘点（marker）或多点完成后不直接 emit，而是把待发送的 GeoJSON 缓存在 pending 里，
// 弹框让用户输入 Z 值；确认后把 Z 合并进 coordinates 再 emit。
const altDlg = reactive({ visible: false, title: '', value: 0, pending: null })

function openAltDlg(geom, title) {
  altDlg.title = title
  altDlg.value = 0
  altDlg.pending = geom
  altDlg.visible = true
}

function confirmAltDlg() {
  if (!altDlg.pending) { altDlg.visible = false; return }
  const z = Number(altDlg.value) || 0
  const geom = addZToGeojson(altDlg.pending, z)
  altDlg.visible = false
  altDlg.pending = null
  if (!props.keepDrawn && geom.type === 'Point') {
    // 由调用方处理实际图层移除（已经在 onCreated 里移除），这里只需 emit
  }
  emit('created', dedupeGeom(geom))
}

function cancelAltDlg() {
  altDlg.visible = false
  altDlg.pending = null
}

// addZToGeom 已替换为 wkt.js 的 addZToGeojson（全类型覆盖，支持折线/多边形等）

// 一级页签由 App.vue 的 activeTab 管，二级页签由 GeoData.vue 的 activeSubTab 管
const activeSubTab = inject('activeSubTab', null)
watch(activeSubTab, name => {
  if (name === props.tabName && map) {
    setTimeout(() => map && map.invalidateSize(), 100)
  }
})

// gdwx 瓦片缓存仅 6-10 级，maxNativeZoom 之上由 Leaflet 放大 10 级瓦片兜底
const TILE_OPTS = { maxZoom: 18, maxNativeZoom: 10, minZoom: 3, attribution: '' }
configApi.get().then(c => {
  if (c && c.basemap_url && c.basemap_url !== TILES_DEFAULT && tileLayer) {
    tileLayer.setUrl(c.basemap_url)
  }
}).catch(() => {})

const STYLE_NORMAL = { color: '#1e6fff', weight: 2, fillColor: '#1e6fff', fillOpacity: 0.15 }
const STYLE_ACTIVE = { color: '#ff8c00', weight: 4, fillColor: '#ff8c00', fillOpacity: 0.3 }
const STYLE_QUERY = { color: '#9254de', weight: 3, fillColor: '#9254de', fillOpacity: 0.25, dashArray: '8 5' }

function setupDrawLocal() {
  L.drawLocal.draw.toolbar.buttons.marker = '绘制标注点'
  L.drawLocal.draw.toolbar.buttons.polyline = '绘制折线'
  L.drawLocal.draw.toolbar.buttons.polygon = '绘制多边形'
  L.drawLocal.draw.handlers.marker.tooltip.start = '点击地图放置标注点'
  L.drawLocal.draw.handlers.polyline.tooltip = {
    start: '点击地图开始绘制折线',
    cont: '继续点击添加节点',
    end: '继续点击添加节点；右键 / 双击 / 「完成」按钮结束绘制'
  }
  L.drawLocal.draw.handlers.polygon.tooltip = {
    start: '点击地图开始绘制多边形',
    cont: '继续点击添加节点',
    end: '继续点击添加节点；右键 / 双击 / 「完成」按钮结束绘制'
  }
  L.drawLocal.draw.handlers.polygon.error = '<b>出错了：</b> 边不能交叉！'
}

/** 渲染列表要素：非选中蓝色、选中橙色；点击要素回传 id */
function render() {
  if (!layerGroup) return
  layerGroup.clearLayers()
  if (props.queryGeom) {
    L.geoJSON(
      { type: 'Feature', properties: {}, geometry: props.queryGeom },
      {
        style: () => STYLE_QUERY,
        pointToLayer: (f, latlng) => L.circleMarker(latlng, {
          radius: 8, color: STYLE_QUERY.color, weight: 3,
          fillColor: STYLE_QUERY.color, fillOpacity: 0.5
        })
      }
    ).eachLayer(l => layerGroup.addLayer(l))
  }
  const feats = props.features.filter(f => f && f.geometry)
  if (!feats.length) return
  L.geoJSON(
    { type: 'FeatureCollection', features: feats },
    {
      style: f => (f.properties && f.properties.__sel ? STYLE_ACTIVE : STYLE_NORMAL),
      pointToLayer: (f, latlng) => {
        const sel = f.properties && f.properties.__sel
        const c = sel ? STYLE_ACTIVE.color : STYLE_NORMAL.color
        return L.circleMarker(latlng, {
          radius: sel ? 9 : 6, color: c, weight: sel ? 3 : 2, fillOpacity: 0.5, fillColor: c
        })
      }
    }
  ).eachLayer(l => {
    l.on('click', () => emit('select', l.feature.properties.id))
    layerGroup.addLayer(l)
  })
}

/** 视角适配：有选中要素时聚焦它，否则俯瞰全部 */
function fitView() {
  if (!map) return
  const feats = props.features.filter(f => f && f.geometry)
  if (!feats.length && !props.queryGeom) return
  const sel = feats.find(f => f.properties.id === props.selectedId)
  const cols = sel ? [sel] : feats.slice()
  if (props.queryGeom) cols.push({ type: 'Feature', properties: {}, geometry: props.queryGeom })
  if (!cols.length) return
  const bounds = L.geoJSON({ type: 'FeatureCollection', features: cols }).getBounds()
  if (bounds.isValid()) map.fitBounds(bounds.pad(0.25))
}

function renderAndFit() {
  render()
  fitView()
}

/** 相邻重复坐标清洗（双击完成等场景可能混入重合顶点，污染数据） */
function dedupeGeom(geom) {
  if (!geom) return geom
  const eq = (a, b) => a && b && a[0] === b[0] && a[1] === b[1]
  const dedupe = pts => pts.filter((p, i) => i === 0 || !eq(p, pts[i - 1]))
  if (geom.type === 'LineString') return { ...geom, coordinates: dedupe(geom.coordinates) }
  if (geom.type === 'Polygon' || geom.type === 'MultiLineString') {
    return { ...geom, coordinates: geom.coordinates.map(dedupe) }
  }
  if (geom.type === 'MultiPolygon') {
    return { ...geom, coordinates: geom.coordinates.map(rings => rings.map(dedupe)) }
  }
  return geom
}

// ---- 需求 102：自定义多点绘制（leaflet-draw 无 MultiPoint 工具）----
// 点击「多点」进入采集模式，连续点击地图放置点，「完成」后合成 MultiPoint 几何经 created 回传；
// 与 leaflet-draw 工具互斥：进入多点前禁用激活的绘制 handler，启用任一 draw 工具时自动退出多点。
const multiPts = ref([])
let multiLayer = null // 多点采集临时图层

function startMulti() {
  if (!map) return
  if (hType.value === 'multipoint') { resetMulti(); return }
  const h = activeHandler()
  if (h) h.disable() // 走 leaflet-draw disable 复位其内部状态
  if (!multiLayer) multiLayer = L.layerGroup().addTo(map)
  multiLayer.clearLayers()
  multiPts.value = []
  drawing.value = true
  hType.value = 'multipoint'
  vertexCount.value = 0
  map.doubleClickZoom.disable()
}

function onMapClick(e) {
  if (!drawing.value || hType.value !== 'multipoint' || !multiLayer) return
  multiPts.value.push(e.latlng)
  // 需求 105：地图上的采点改为实心圆点（fillOpacity 1）
  multiLayer.addLayer(L.circleMarker(e.latlng, {
    radius: 6, color: '#1e6fff', weight: 2, fillColor: '#1e6fff', fillOpacity: 1
  }))
  vertexCount.value = multiPts.value.length
}

/** 清理多点模式（完成 / 取消 / 切回 draw 工具共用） */
function resetMulti() {
  if (multiLayer) multiLayer.clearLayers()
  multiPts.value = []
  drawing.value = false
  vertexCount.value = 0
  hType.value = ''
  if (map) map.doubleClickZoom.enable()
}

function finishMulti() {
  if (!multiPts.value.length) { resetMulti(); return }
  // 双击完成会先混入两次同位点击，洗掉完全重合的点
  const seen = new Set()
  const coordinates = []
  multiPts.value.forEach(ll => {
    const lng = Number(ll.lng.toFixed(9))
    const lat = Number(ll.lat.toFixed(9))
    const key = lng + ',' + lat
    if (!seen.has(key)) { seen.add(key); coordinates.push([lng, lat]) }
  })
  const geom = { type: 'MultiPoint', coordinates }
  resetMulti()
  if (props.dims === '3d') {
    openAltDlg(geom, '绘制多点：统一海拔 Z（应用到全部 ' + coordinates.length + ' 点）')
  } else {
    emit('created', dedupeGeom(geom))
  }
}

function undoMulti() {
  if (!multiPts.value.length || !multiLayer) return
  multiPts.value.pop()
  const layers = multiLayer.getLayers()
  if (layers.length) multiLayer.removeLayer(layers[layers.length - 1])
  vertexCount.value = multiPts.value.length
}

// ---- 需求 104：工具条内多点开关按钮 ----
let multiBtnEl = null

function injectMultiButton() {
  // leaflet-draw 工具条结构：ul.leaflet-draw-toolbar > li.leaflet-draw-draw-{type} > a
  // 以「标注点」按钮的父级 ul 为工具条（无 .leaflet-draw-draw 容器类）
  const markerLi = mapEl.value && mapEl.value.querySelector('.leaflet-draw-draw-marker')
  const bar = markerLi && markerLi.parentElement
  if (!bar) return
  const li = L.DomUtil.create('li', 'sketch-draw-multipoint-li', bar)
  const a = L.DomUtil.create('a', 'sketch-draw-multipoint', li)
  a.href = '#'
  a.title = '绘制多点'
  a.setAttribute('aria-label', '绘制多点')
  // 需求 118：图标改为内联 SVG 子元素（实心四点），不再依赖 CSS 背景图，
  // 从根源杜绝任何样式加载/缓存问题导致的“空白按钮”；外观与其余绘制按钮一致
  a.innerHTML =
    '<svg viewBox="0 0 30 30" width="22" height="22" style="pointer-events:none" aria-hidden="true">' +
    '<g fill="#1e6fff">' +
    '<circle cx="10" cy="10" r="3.4"/><circle cx="21" cy="12" r="3.4"/>' +
    '<circle cx="9" cy="21" r="3.4"/><circle cx="20" cy="22" r="3.4"/>' +
    '</g></svg>' 
  // 插到「标注点」图标正下方
  if (markerLi.nextSibling) bar.insertBefore(li, markerLi.nextSibling)
  // 拦截点击冒泡：既避免地图收到多一次 click，也避免触发 leaflet-draw 的按钮逻辑
  L.DomEvent.on(a, 'click', L.DomEvent.stop)
  L.DomEvent.on(a, 'click', () => {
    if (hType.value === 'multipoint') resetMulti()
    else startMulti()
  })
  multiBtnEl = a
}

// 多点模式开关状态映射到工具条按钮：文案 + 高亮
watch(hType, t => {
  if (!multiBtnEl) return
  const on = t === 'multipoint'
  multiBtnEl.title = on ? '退出多点' : '绘制多点'
  multiBtnEl.setAttribute('aria-label', multiBtnEl.title)
  multiBtnEl.classList.toggle('sketch-draw-multipoint-on', on)
})

function onCreated(e) {
  const geom = e.layer.toGeoJSON().geometry
  const deduped = dedupeGeom(geom)
  // 2D 模式或 GEOMETRYCOLLECTION：直接 emit
  const collect = deduped.type === 'GeometryCollection'
  if (props.dims !== '3d' || collect) {
    if (!props.keepDrawn) map.removeLayer(e.layer)
    emit('created', deduped)
    return
  }
  // 3D 模式：弹统一海拔 Z 对话框（覆盖全部顶点）
  if (!props.keepDrawn) map.removeLayer(e.layer)
  const label = deduped.type === 'Point' ? '绘制点'
    : deduped.type === 'LineString' ? '绘制折线'
    : deduped.type === 'Polygon' ? '绘制多边形'
    : deduped.type === 'MultiLineString' ? '绘制多线'
    : deduped.type === 'MultiPolygon' ? '绘制多面'
    : '绘制几何'
  openAltDlg(deduped, `${label}：统一海拔 Z（应用到全部顶点）`)
}

// ---- 绘制交互加固 ----
// 内置两个闭合手势是"只能画 3 个点"的元凶：起点 marker 图标层级高于透明点击热区，
// 第 4 个点靠近起点时 click 直达起点 marker 触发闭合；双击闭合又会先混入重复顶点。
// 故摘掉两者，统一由本组件接管：右键 / 双击地图 / 「完成」按钮三选一结束绘制。

/** 当前激活的绘制 handler（leaflet-draw 内部结构，无公开枚举 API） */
function activeHandler() {
  if (!drawControl) return null
  const modes = drawControl._toolbars.draw._modes
  for (const k in modes) {
    const h = modes[k] && modes[k].handler
    if (h && h.enabled()) return h
  }
  return null
}

/** 结束绘制：多点走自实现合流，其余先清洗双击混入的尾部重复顶点，再交由 handler 闭合 */
function finishDraw() {
  if (hType.value === 'multipoint') { finishMulti(); return }
  const h = activeHandler()
  if (!h || typeof h._finishShape !== 'function') return
  while (h._markers && h._markers.length > 1) {
    const prev = map.latLngToContainerPoint(h._markers[h._markers.length - 2].getLatLng())
    const last = map.latLngToContainerPoint(h._markers[h._markers.length - 1].getLatLng())
    if (prev.distanceTo(last) >= 1) break
    h.deleteLastVertex()
  }
  h._finishShape()
}

function undoVertex() {
  if (hType.value === 'multipoint') { undoMulti(); return }
  const h = activeHandler()
  if (h && typeof h.deleteLastVertex === 'function') h.deleteLastVertex()
}

function cancelDraw() {
  if (hType.value === 'multipoint') { resetMulti(); return }
  const h = activeHandler()
  if (h) h.disable()
}

function onDrawEnabled() {
  // 需求 102：启用了任一 leaflet-draw 工具时先退出多点模式，保持互斥
  if (hType.value === 'multipoint') resetMulti()
  const h = activeHandler()
  hType.value = h ? h.type : ''
  drawing.value = true
  vertexCount.value = 0
  // 双击留给"完成绘制"，避免地图误缩放
  map && map.doubleClickZoom.disable()
}

function onDrawDisabled() {
  drawing.value = false
  vertexCount.value = 0
  hType.value = ''
  map && map.doubleClickZoom.enable()
}

/** 每次加顶点：同步点数（内置闭合手势已在模块加载时整体摘除，见文件头部） */
function onDrawVertex() {
  const h = activeHandler()
  if (!h || h.type === 'marker') return
  vertexCount.value = h._markers.length
}

onMounted(() => {
  setupDrawLocal()
  map = L.map(mapEl.value, { preferCanvas: true }).setView(props.center, props.zoom)
  tileLayer = L.tileLayer(TILES_DEFAULT, TILE_OPTS).addTo(map)
  layerGroup = L.layerGroup().addTo(map)

  drawControl = new L.Control.Draw({
    position: 'topleft',
    draw: {
      polyline: { shapeOptions: { color: '#1e6fff' } },
      polygon: { allowIntersection: false, showArea: true, shapeOptions: { color: '#1e6fff' } },
      circle: false, rectangle: false, circlemarker: false,
      marker: { icon: L.divIcon({ className: 'sketch-pin', html: '', iconSize: [12, 12] }) }
    },
    edit: false // 编辑/删除走左侧列表，避免与数据不同步
  })
  map.addControl(drawControl)
  // 需求 104：多点开关并入 leaflet-draw 工具条，置于「标注点」图标正下方（外观对齐原生绘制按钮）
  injectMultiButton()
  map.on(L.Draw.Event.CREATED, onCreated)
  // 绘制加固：状态条 + 摘内置闭合手势 + 统一完成入口（右键 / 双击均走 finishDraw）
  const modes = drawControl._toolbars.draw._modes
  Object.keys(modes).forEach(k => {
    const h = modes[k].handler
    if (h) {
      h.on('enabled', onDrawEnabled)
      h.on('disabled', onDrawDisabled)
    }
  })
  map.on(L.Draw.Event.DRAWVERTEX, onDrawVertex)
  // 需求 102：多点模式点击采点（无 draw handler 激活时点击不被 leaflet-draw 消费）
  map.on('click', onMapClick)
  map.on('contextmenu', () => { if (drawing.value && hType.value !== 'marker') finishDraw() })
  map.on('dblclick', () => { if (drawing.value && hType.value !== 'marker') finishDraw() })
  mapEl.value.addEventListener('contextmenu', e => e.preventDefault()) // 屏蔽浏览器右键菜单
  render()
  setTimeout(() => map && map.invalidateSize(), 200)
})

onBeforeUnmount(() => {
  if (map) { map.remove(); map = null }
})

watch(() => props.features, render, { deep: true })
watch(() => props.selectedId, renderAndFit)
watch(() => props.queryGeom, renderAndFit, { deep: true })
</script>

<style scoped>
.map-sketch { width: 100%; }
.sketch-map { width: 100%; border-radius: 4px; border: 1px solid #dcdfe6; z-index: 0; }
.sketch-bar { display: flex; align-items: center; gap: 8px; margin-top: 6px; padding: 4px 10px;
  background: #ecf5ff; border: 1px solid #d9ecff; border-radius: 4px; font-size: 13px; color: #409eff; }
.sketch-bar .hint { color: #909399; }
.sketch-foot { display: flex; align-items: center; justify-content: space-between; margin-top: 6px; }
</style>

<!-- 需求 104/105/118：工具条内多点按钮样式。按钮为 JS 动态创建，作用域属性选择器无法命中，需非 scoped。
     图标为按钮内联 SVG 子元素（实心四点），此处仅负责与其余绘制按钮一致的底色/悬停/选中外观 -->
<style>
.leaflet-draw-toolbar a.sketch-draw-multipoint {
  display: flex;
  align-items: center;
  justify-content: center;
  background-image: none;
  background-position: center center;
  background-repeat: no-repeat;
}
.leaflet-draw-toolbar a.sketch-draw-multipoint:hover {
  background-color: #f4f9ff;
}
/* 开关打开态：与 leaflet-draw 选中按钮的浅蓝高亮观感一致 */
.leaflet-draw-toolbar a.sketch-draw-multipoint.sketch-draw-multipoint-on {
  background-color: #e6f0ff;
  box-shadow: inset 0 0 3px #1e6fff;
}
</style>
