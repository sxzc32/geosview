<template>
  <div class="map-sketch">
    <div ref="mapEl" class="sketch-map" :style="{ height: height + 'px' }"></div>
    <div v-if="drawing && hType !== 'marker'" class="sketch-bar">
      <span>已绘 <b>{{ vertexCount }}</b> 点（{{ hType === 'polygon' ? '面至少 3 点' : '线至少 2 点' }}）</span>
      <el-button size="small" type="primary" :disabled="vertexCount < minPts" @click="finishDraw">完成</el-button>
      <el-button size="small" :disabled="!vertexCount" @click="undoVertex">撤销一点</el-button>
      <el-button size="small" type="danger" plain @click="cancelDraw">取消</el-button>
      <span class="hint">右键 / 双击地图也可完成</span>
    </div>
    <div class="sketch-foot">
      <span class="hint">地图左上角工具手绘：标注点 / 折线 / 多边形，绘制完成自动弹出录入表单</span>
      <span class="hint">蓝 = 列表要素，橙 = 选中要素，点击要素可定位到表格行</span>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, inject, onMounted, onBeforeUnmount } from 'vue'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import 'leaflet-draw'
import 'leaflet-draw/dist/leaflet.draw.css'
import { configApi } from '../../api'

// ---- 内置闭合手势摘除（需求 18 根治）----
// leaflet-draw 1.0.4 每次加顶点都会经 _updateFinishHandler 动态挂载闭合手势：
// 多边形=点击起点闭合 + 双击尾点闭合；折线=点击尾点闭合。
// 手势挂在 DRAWVERTEX 事件之后，事后 .off 永远慢一拍，且 Leaflet 1.9 的
// _listens 严格匹配 context，必须带同样 context 才能 off。
// 故直接置空该方法，从源头禁用全部内置闭合；完成统一走右键 / 双击地图 / 「完成」按钮。
if (L.Draw && L.Draw.Polyline) L.Draw.Polyline.prototype._updateFinishHandler = function () {}
if (L.Draw && L.Draw.Polygon) L.Draw.Polygon.prototype._updateFinishHandler = function () {}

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
  tabName: { type: String, default: '' }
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
const minPts = computed(() => (hType.value === 'polygon' ? 3 : 2))

// 一级页签由 App.vue 的 activeTab 管，二级页签由 GeoData.vue 的 activeSubTab 管
const activeSubTab = inject('activeSubTab', null)
watch(activeSubTab, name => {
  if (name === props.tabName && map) {
    setTimeout(() => map && map.invalidateSize(), 100)
  }
})

// 底图瓦片默认地址，运行时经 /api/config 获取（etc/svr.cfg 的 basemap_url）
const TILES_DEFAULT = 'http://192.168.12.254:7781/tiles/gdwx/{z}/{x}/{y}.jpeg'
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

function onCreated(e) {
  if (!props.keepDrawn) map.removeLayer(e.layer)
  emit('created', dedupeGeom(e.layer.toGeoJSON().geometry))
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

/** 结束绘制：先清洗双击混入的尾部重复顶点，再交由 handler 闭合 */
function finishDraw() {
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
  const h = activeHandler()
  if (h && typeof h.deleteLastVertex === 'function') h.deleteLastVertex()
}

function cancelDraw() {
  const h = activeHandler()
  if (h) h.disable()
}

function onDrawEnabled() {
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
