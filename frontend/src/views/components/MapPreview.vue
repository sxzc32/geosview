// SPDX-License-Identifier: MIT
//
// Copyright (c) 2026 sxzc (xzc@example.com)

<template>
  <div class="map-preview">
    <div ref="mapEl" class="preview-map" :style="{ height: height + 'px' }"></div>
    <div v-if="legend" class="preview-legend">
      <span v-if="hasA"><i class="dot dot-a"></i>{{ legendA }}</span>
      <span v-if="hasB"><i class="dot dot-b"></i>{{ legendB }}</span>
      <span v-if="hasR"><i class="dot dot-r"></i>{{ legendR }}</span>
    </div>
  </div>
</template>

<script setup>
import { ref, watch, inject, onMounted, onBeforeUnmount } from 'vue'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { configApi } from '../../api'
import { parseWKT, bboxOf } from '../../wkt'

const props = defineProps({
  /** WKT 文本（蓝，几何 A / 结果） */
  wktA: { type: String, default: '' },
  /** WKT 文本（红，几何 B，可选） */
  wktB: { type: String, default: '' },
  /** WKT 文本（绿，计算结果，可选） */
  wktR: { type: String, default: '' },
  /** 多色附加图层 [{ wkt, color, weight?, dashArray? }]（分析页站点着色等） */
  layers: { type: Array, default: () => [] },
  height: { type: Number, default: 300 },
  legend: { type: Boolean, default: true },
  legendA: { type: String, default: '几何 A / 结果' },
  legendB: { type: String, default: '几何 B' },
  legendR: { type: String, default: '结果' },
  /** 所属页签名（隐藏时容器为 0，切回后需 invalidateSize） */
  tabName: { type: String, default: '' },
  /** 需求 31/65：默认底图缩放级别（>0 时以几何中心定位并固定该级别，不自动 fitBounds；所有预览默认 9 级） */
  defaultZoom: { type: Number, default: 9 }
})

const mapEl = ref(null)
const hasA = ref(false)
const hasB = ref(false)
const hasR = ref(false)
let map = null
let layerGroup = null

const activeTab = inject('activeTab', null)
watch(activeTab, name => {
  if (name === props.tabName && map) {
    setTimeout(() => { if (map) { map.invalidateSize(); fitAll() } }, 100)
  }
})

const activeSubTab = inject('activeSubTab', null)
watch(activeSubTab, () => {
  if (map) setTimeout(() => { if (map) { map.invalidateSize(); fitAll() } }, 100)
})

// 底图与 MapDraw.vue 同源：默认地址 + /api/config 运行时热切换
const TILES_DEFAULT = 'http://172.1.1.254:7781/tiles/gdwx/{z}/{x}/{y}.jpeg'
const TILE_OPTS = { maxZoom: 18, maxNativeZoom: 10, minZoom: 3, attribution: '' }
let tileLayer = null
configApi.get().then(c => {
  if (c && c.basemap_url && tileLayer) tileLayer.setUrl(c.basemap_url)
}).catch(() => {})

const STYLE_A = { color: '#1e6fff', weight: 2, fillOpacity: 0.12 }
const STYLE_B = { color: '#e64340', weight: 2, fillOpacity: 0.12, dashArray: '6 4' }
const STYLE_R = { color: '#18a058', weight: 3, fillOpacity: 0.18 }

/** 递归把解析结构加进图层组 */
function addGeom(lg, parsed, style) {
  if (!parsed) return
  const { type, coordinates } = parsed
  const ll = pt => [pt[1], pt[0]]

  if (type === 'POINT') {
    lg.addLayer(L.circleMarker(ll(coordinates), {
      radius: 6, ...style, fillColor: style.color
    }))
  } else if (type === 'LINESTRING') {
    lg.addLayer(L.polyline(coordinates.map(ll), style))
  } else if (type === 'POLYGON') {
    lg.addLayer(L.polygon(coordinates.map(r => r.map(ll)), style))
  } else if (type === 'MULTIPOINT') {
    coordinates.forEach(pt => addGeom(lg, { type: 'POINT', coordinates: pt }, style))
  } else if (type === 'MULTILINESTRING') {
    coordinates.forEach(line => addGeom(lg, { type: 'LINESTRING', coordinates: line }, style))
  } else if (type === 'MULTIPOLYGON') {
    coordinates.forEach(poly => addGeom(lg, { type: 'POLYGON', coordinates: poly }, style))
  } else if (type === 'GEOMETRYCOLLECTION') {
    coordinates.forEach(g => addGeom(lg, g, style))
  }
}

function fitAll() {
  if (!map) return
  const parsed = [parseWKT(props.wktA), parseWKT(props.wktB), parseWKT(props.wktR)]
  ;(Array.isArray(props.layers) ? props.layers : []).forEach(it => parsed.push(parseWKT(it.wkt)))
  const boxes = parsed.filter(Boolean).map(p => bboxOf(p)).filter(Boolean)
  if (!boxes.length) return
  const lat = [Math.min(...boxes.map(b => b[0])), Math.max(...boxes.map(b => b[2]))]
  const lng = [Math.min(...boxes.map(b => b[1])), Math.max(...boxes.map(b => b[3]))]
  // 需求 31：指定 defaultZoom 时以几何中心定位并固定缩放级别（如数据融合矢量预览默认 9 级）
  if (props.defaultZoom > 0) {
    map.setView([(lat[0] + lat[1]) / 2, (lng[0] + lng[1]) / 2], props.defaultZoom)
    return
  }
  map.fitBounds([[lat[0], lng[0]], [lat[1], lng[1]]], { padding: [24, 24] })
}

function render() {
  if (!layerGroup) return
  layerGroup.clearLayers()
  const pa = parseWKT(props.wktA)
  const pb = parseWKT(props.wktB)
  const pr = parseWKT(props.wktR)
  if (pa) addGeom(layerGroup, pa, STYLE_A)
  if (pb) addGeom(layerGroup, pb, STYLE_B)
  if (pr) addGeom(layerGroup, pr, STYLE_R)
  ;(Array.isArray(props.layers) ? props.layers : []).forEach(it => {
    addGeom(layerGroup, parseWKT(it.wkt), {
      color: it.color || '#9254de', weight: it.weight || 2,
      fillOpacity: 0.15, dashArray: it.dashArray || ''
    })
  })
  hasA.value = !!pa
  hasB.value = !!pb
  hasR.value = !!pr
  fitAll()
}

watch(() => [props.wktA, props.wktB, props.wktR], render)
watch(() => props.layers, render, { deep: true })

onMounted(() => {
  map = L.map(mapEl.value, { center: [39.95, 116.05], zoom: 9 })
  tileLayer = L.tileLayer(TILES_DEFAULT, TILE_OPTS).addTo(map)
  layerGroup = L.layerGroup().addTo(map)
  render()
  setTimeout(() => map && map.invalidateSize(), 100)
})

onBeforeUnmount(() => { if (map) { map.remove(); map = null } })
</script>

<style scoped>
.map-preview { position: relative; }
.preview-map { width: 100%; border: 1px solid #dcdfe6; border-radius: 4px; z-index: 0; }
.preview-legend {
  position: absolute; right: 10px; bottom: 10px; z-index: 500;
  background: rgba(255, 255, 255, 0.92); border-radius: 4px;
  padding: 4px 10px; font-size: 12px; color: #606266;
  display: flex; gap: 12px; align-items: center;
}
.dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 4px; }
.dot-a { background: #1e6fff; }
.dot-b { background: #e64340; }
.dot-r { background: #18a058; }
</style>
