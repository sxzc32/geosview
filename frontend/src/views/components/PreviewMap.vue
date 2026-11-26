// SPDX-License-Identifier: MIT
//
// Copyright (c) 2026 sxzc (xzc@example.com)

<template>
  <!-- 整页预览模式：全屏地图 + 悬浮信息卡 -->
  <div v-if="fullscreen" class="pv-full">
    <div ref="mapEl" class="pv-map-full"></div>
    <div class="pv-float">
      <div class="pv-float-title">
        <span>{{ title }}</span>
        <el-button size="small" text @click="goBack">返回</el-button>
      </div>
      <el-descriptions v-if="info.length" :column="1" border size="small" class="pv-desc">
        <el-descriptions-item v-for="(it, i) in info" :key="i" :label="it.label">
          <span class="pv-val">{{ it.value }}</span>
        </el-descriptions-item>
      </el-descriptions>
    </div>
    <div class="pv-legend pv-legend-full">
      <el-tag v-if="hasSel" size="small" class="lg sel">当前预览</el-tag>
      <el-tag v-if="features.length > 1" size="small" class="lg feat">其它矢量数据</el-tag>
      <el-tag v-if="rect" size="small" class="lg rect">覆盖 / 空域范围</el-tag>
      <el-tag v-if="image" size="small" class="lg dem">高程渲染</el-tag>
      <el-tag v-if="hasAirspace" size="small" class="lg air">空域图层</el-tag>
    </div>
  </div>

  <!-- 弹层预览模式 -->
  <el-dialog v-else :model-value="visible" :title="title" width="960px" top="6vh"
             @update:model-value="v => emit('update:visible', v)" @opened="onOpen" @closed="cleanup">
    <div v-loading="loading">
      <el-descriptions v-if="info.length" :column="2" border size="small" class="pv-desc">
        <el-descriptions-item v-for="(it, i) in info" :key="i" :label="it.label">
          <span class="pv-val">{{ it.value }}</span>
        </el-descriptions-item>
      </el-descriptions>
      <div ref="mapEl" class="pv-map"></div>
      <div class="pv-legend">
        <el-tag v-if="hasSel" size="small" class="lg sel">当前预览</el-tag>
        <el-tag v-if="features.length > 1" size="small" class="lg feat">其它矢量数据</el-tag>
        <el-tag v-if="rect" size="small" class="lg rect">覆盖 / 空域范围</el-tag>
        <el-tag v-if="image" size="small" class="lg dem">高程渲染</el-tag>
        <el-tag v-if="hasAirspace" size="small" class="lg air">空域图层</el-tag>
        <span class="hint">预览视图：底图 + 所选数据空域叠加，可缩放 / 拖拽查看周边空域</span>
        <el-button v-if="pageHash" size="small" text type="primary" class="pv-page-btn"
                   @click="openFullPage">整页打开</el-button>
      </div>
    </div>
  </el-dialog>
</template>

<script setup>
import { ref, computed, watch, nextTick, onMounted, onBeforeUnmount } from 'vue'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { configApi, airspaceApi } from '../../api'

const props = defineProps({
  visible: { type: Boolean, default: false },
  title: { type: String, default: '数据预览' },
  // GeoJSON Feature[]（矢量数据预览，逐要素高亮）
  features: { type: Array, default: () => [] },
  // { bounds: [[s,w],[n,e]], label }（栅格 DEM 覆盖范围矩形）
  rect: { type: Object, default: null },
  // { url, bounds } DEM 高程渲染 PNG 叠加（地形着色/灰度）
  image: { type: Object, default: null },
  // 整页预览模式（无弹层，地图全屏）
  fullscreen: { type: Boolean, default: false },
  // 弹层内"整页打开"的 hash 路由，如 preview/dem?name=x
  pageHash: { type: String, default: '' },
  // [{label, value}] 元信息卡
  info: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false }
})
const emit = defineEmits(['update:visible'])

const mapEl = ref(null)
const hasAirspace = ref(false)
// 目标预览要素（properties.__sel）：橙色高亮；其余矢量数据蓝色淡显作上下文
const hasSel = computed(() => props.features.some(f => f && f.properties && f.properties.__sel))
let map = null
let layerGroup = null

// 底图瓦片默认地址，运行时经 /api/config 获取（etc/svr.cfg 的 basemap_url）
const TILES_DEFAULT = 'http://172.1.1.254:7781/tiles/gdwx/{z}/{x}/{y}.jpeg'
// gdwx 瓦片缓存仅 6-10 级，maxNativeZoom 之上由 Leaflet 放大 10 级瓦片兜底
const TILE_OPTS = { maxZoom: 18, maxNativeZoom: 10, minZoom: 3, attribution: '' }

let tilesUrl = TILES_DEFAULT
let tileLayer = null

// 拿到后端配置后热切换底图；后端不可达时保持默认地址
configApi.get().then(c => {
  if (c && c.basemap_url && c.basemap_url !== tilesUrl) {
    tilesUrl = c.basemap_url
    if (tileLayer) tileLayer.setUrl(tilesUrl)
  }
}).catch(() => {})

// 空域图层（/api/airspace，etc/svr.cfg airspace_file 配置的 GeoJSON）：
// 模块级缓存一次拉取；文件缺失/非法时后端返回空集，不叠加不报错
// 需求 65：所有预览地图默认 9 级
const DEFAULT_ZOOM = 9
let airspacePromise = null
let airspaceFc = null
function loadAirspace() {
  if (!airspacePromise) {
    airspacePromise = airspaceApi.get().then(fc => {
      airspaceFc = fc && Array.isArray(fc.features) && fc.features.length ? fc : null
    }).catch(() => { airspaceFc = null })
  }
  return airspacePromise
}

function ensureMap() {
  if (map) return
  map = L.map(mapEl.value, { preferCanvas: true })
  tileLayer = L.tileLayer(tilesUrl, TILE_OPTS).addTo(map)
  layerGroup = L.layerGroup().addTo(map)
}

function render() {
  if (!map || !layerGroup) return
  layerGroup.clearLayers()
  const group = L.featureGroup()
  // DEM 高程渲染影像叠加（参与视野自适应，与范围框重合）
  if (props.image && props.image.url && props.image.bounds) {
    L.imageOverlay(props.image.url, props.image.bounds, { opacity: 0.8 })
      .bindTooltip('DEM 高程渲染（地形着色）', { sticky: true }).addTo(group)
  }
  // 高亮要素最后渲染，保证压在其余要素之上
  const ordered = [...props.features].sort((a, b) =>
    ((a.properties && a.properties.__sel) ? 1 : 0) - ((b.properties && b.properties.__sel) ? 1 : 0))
  let selLayer = null
  ordered.forEach(f => {
    if (!f || !f.geometry) return
    const sel = !!(f.properties && f.properties.__sel)
    const color = sel ? '#ff8c00' : '#1e6fff'
    const g = L.geoJSON(f.geometry, {
      style: { color, weight: sel ? 4 : 2, fillColor: color, fillOpacity: sel ? 0.3 : 0.12 },
      pointToLayer: (_ft, latlng) => L.circleMarker(latlng, {
        radius: sel ? 9 : 6, color: sel ? '#a85a00' : '#1f2d3d', weight: sel ? 2.5 : 1.5,
        fillColor: color, fillOpacity: sel ? 0.9 : 0.7
      })
    })
    const name = f.properties && f.properties.name
    if (name) g.bindTooltip(String(name), { sticky: true })
    if (sel) selLayer = g
    g.addTo(group)
  })
  if (props.rect && props.rect.bounds) {
    L.rectangle(props.rect.bounds, {
      color: '#f7ba2a', weight: 2, dashArray: '6 4',
      fillColor: '#f7ba2a', fillOpacity: 0.08
    }).bindTooltip(props.rect.label || '覆盖 / 空域范围', { sticky: true }).addTo(group)
  }
  group.addTo(layerGroup)
  if (selLayer && selLayer.getBounds().isValid()) {
    // 需求 65：预览默认 9 级——以几何中心定位并固定级别，不自动 fitBounds
    // （点类型零尺寸包围盒走 fitBounds 会放大到最大级别，导致预览级别不对）
    const c = selLayer.getBounds().getCenter()
    map.setView([c.lat, c.lng], DEFAULT_ZOOM)
  } else {
    const b = group.getBounds()
    if (b && b.isValid()) {
      const c = b.getCenter()
      map.setView([c.lat, c.lng], DEFAULT_ZOOM)
    } else {
      map.setView([30, 110], DEFAULT_ZOOM)
    }
  }
  // 空域图层只叠加不参与视野自适应（避免远处样例空域把视野拉跑）
  if (airspaceFc) {
    L.geoJSON(airspaceFc, {
      style: f => (f.geometry && f.geometry.type === 'LineString')
        ? { color: '#2f6fd6', weight: 2.5, dashArray: '2 6' }
        : { color: '#2f6fd6', weight: 2, dashArray: '8 6', fillOpacity: 0.06 },
      pointToLayer: (_ft, latlng) => L.circleMarker(latlng, {
        radius: 6, color: '#2f6fd6', weight: 2, fillColor: '#7aa7e8', fillOpacity: 0.8
      })
    }).bindTooltip(f => (f.properties && f.properties.name) || '空域', { sticky: true })
      .addTo(layerGroup)
  }
}

async function onOpen() {
  await nextTick()
  ensureMap()
  loadAirspace().then(() => { hasAirspace.value = !!airspaceFc; if (map) render() })
  setTimeout(() => {
    if (map) {
      map.invalidateSize()
      render()
    }
  }, 100)
}

// 弹层打开期间数据异步到位（如 DEM 元信息 / 覆盖范围 / 渲染影像）后重渲染
watch(() => [props.features, props.rect, props.image], () => { if (map) render() })

/** 整页打开：新窗口走 hash 预览路由（App.vue 识别 #/preview/...） */
function openFullPage() {
  window.open(location.origin + location.pathname + '#/' + props.pageHash, '_blank')
}

function goBack() {
  location.hash = ''
  history.back()
}

// 整页模式挂载即渲染；弹层模式保持 opened 事件驱动
onMounted(() => {
  if (props.fullscreen && props.visible) onOpen()
})

/** 关闭时释放地图实例，下次打开重建（避免容器尺寸变化导致渲染异常） */
function cleanup() {
  if (map) { map.remove(); map = null; layerGroup = null }
}

onBeforeUnmount(cleanup)
</script>

<style scoped>
.pv-desc { margin-bottom: 12px; }
.pv-desc .pv-val { word-break: break-all; }
.pv-map { width: 100%; height: 520px; border-radius: 4px; border: 1px solid #dcdfe6; }
.pv-legend { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 8px; }
.pv-legend .lg { background: #fff; }
.pv-legend .sel { color: #ff8c00; border-color: #ff8c00; }
.pv-legend .feat { color: #1e6fff; border-color: #1e6fff; }
.pv-legend .rect { color: #f7ba2a; border-color: #f7ba2a; }
.pv-legend .dem { color: #7a5230; border-color: #b8823f; }
.pv-legend .air { color: #2f6fd6; border-color: #2f6fd6; }
.pv-legend .hint { color: #909399; font-size: 12px; }
.pv-legend .pv-page-btn { margin-left: auto; }

/* 整页预览模式 */
.pv-full { position: fixed; inset: 0; z-index: 2000; background: #f5f7fa; }
.pv-map-full { position: absolute; inset: 0; }
.pv-float {
  position: absolute; top: 16px; left: 16px; max-width: 420px; max-height: 70vh;
  overflow: auto; background: rgba(255, 255, 255, 0.94); border-radius: 6px;
  padding: 10px 12px; box-shadow: 0 2px 12px rgba(0, 0, 0, 0.15);
}
.pv-float-title {
  display: flex; justify-content: space-between; align-items: center;
  font-weight: 600; margin-bottom: 8px; gap: 16px;
}
.pv-legend-full { position: absolute; left: 16px; bottom: 16px; margin: 0; }
</style>
