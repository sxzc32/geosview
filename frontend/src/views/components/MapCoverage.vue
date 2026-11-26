// SPDX-License-Identifier: MIT
//
// Copyright (c) 2026 sxzc (xzc@example.com)

<template>
  <el-dialog :model-value="visible" title="覆盖结果可视化" width="880px"
             @update:model-value="v => emit('update:visible', v)" @opened="load" @closed="cleanup">
    <div v-loading="loading">
      <div ref="mapEl" class="cov-map"></div>
      <div class="cov-legend">
        <span class="hint">发射源为蓝色圆点，各高度层覆盖范围：</span>
        <el-tag v-for="(f, i) in feats" :key="i" size="small" class="lg"
                :style="{ color: colorOf(i), borderColor: colorOf(i) }">
          {{ fHeight(f) }} m
        </el-tag>
        <span v-if="!feats.length && !loading" class="hint">无覆盖结果</span>
      </div>
    </div>
  </el-dialog>
</template>

<script setup>
import { ref, nextTick } from 'vue'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { ElMessage } from 'element-plus'
import { geosApi, demApi, configApi } from '../../api'

const props = defineProps({
  visible: { type: Boolean, default: false },
  taskId: { type: String, default: '' }
})
const emit = defineEmits(['update:visible'])

const mapEl = ref(null)
const loading = ref(false)
const feats = ref([])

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
const PALETTE = ['#e6194b', '#3cb44b', '#4363d8', '#f58231', '#911eb4',
  '#46f0f0', '#f032e6', '#bcf60c', '#008080', '#9a6324',
  '#800000', '#000075', '#808000', '#e6beff', '#aabfff']

const colorOf = i => PALETTE[i % PALETTE.length]
const fHeight = f => {
  const p = f.properties || {}
  const v = p.height_m != null ? p.height_m : (p.height != null ? p.height : '?')
  return typeof v === 'number' ? Math.round(v * 100) / 100 : v
}

function ensureMap() {
  if (map) return
  map = L.map(mapEl.value, { preferCanvas: true })
  tileLayer = L.tileLayer(tilesUrl, TILE_OPTS).addTo(map)
  layerGroup = L.layerGroup().addTo(map)
}

function render(fc, source) {
  layerGroup.clearLayers()
  feats.value = fc.features || []
  const bounds = []
  feats.value.forEach((f, i) => {
    const layer = L.geoJSON(f.geometry, {
      style: {
        color: colorOf(i), weight: 1.6,
        fillColor: colorOf(i), fillOpacity: 0.12
      }
    })
    layer.bindTooltip(`高度 ${fHeight(f)} m`, { sticky: true })
    layer.eachLayer(l => layerGroup.addLayer(l))
  })
  if (source) {
    L.circleMarker([source.lat, source.lon], {
      radius: 7, color: '#1f2d3d', weight: 2,
      fillColor: '#409eff', fillOpacity: 1
    }).bindTooltip(`发射源 (${source.lon}, ${source.lat})`).addTo(layerGroup)
  }
  // 拟合范围：以覆盖多边形为主，含发射源
  layerGroup.eachLayer(l => {
    const b = l.getBounds && l.getBounds()
    if (b && b.isValid()) bounds.push(b)
  })
  if (bounds.length) {
    const all = bounds[0]
    bounds.slice(1).forEach(b => all.extend(b))
    map.fitBounds(all.pad(0.15))
  } else if (source) {
    map.setView([source.lat, source.lon], 12)
  }
}

async function load() {
  if (!props.taskId) return
  loading.value = true
  await nextTick()
  ensureMap()
  setTimeout(() => map && map.invalidateSize(), 100)
  try {
    const [fc, detail] = await Promise.all([
      demApi.coverageGeojson(props.taskId),
      geosApi.task(props.taskId).catch(() => null)
    ])
    let source = null
    const p = detail && detail.params
    if (p && p.lon != null && p.lat != null) source = { lon: p.lon, lat: p.lat }
    render(fc, source)
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

/** 关闭时释放地图实例，下次打开重建（避免容器尺寸变化导致渲染异常） */
function cleanup() {
  if (map) { map.remove(); map = null; layerGroup = null }
  feats.value = []
}
</script>

<style scoped>
.cov-map { width: 100%; height: 480px; border-radius: 4px; border: 1px solid #dcdfe6; }
.cov-legend { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 8px; }
.cov-legend .lg { background: #fff; }
</style>
