<template>
  <el-dialog :model-value="visible" :title="title" width="960px" top="6vh"
             @update:model-value="v => emit('update:visible', v)" @opened="onOpen" @closed="cleanup">
    <div v-loading="loading">
      <el-descriptions v-if="info.length" :column="2" border size="small" class="pv-desc">
        <el-descriptions-item v-for="(it, i) in info" :key="i" :label="it.label">
          <span class="pv-val">{{ it.value }}</span>
        </el-descriptions-item>
      </el-descriptions>
      <div ref="mapEl" class="pv-map"></div>
      <div class="pv-legend">
        <el-tag v-if="features.length" size="small" class="lg feat">空域要素</el-tag>
        <el-tag v-if="rect" size="small" class="lg rect">覆盖 / 空域范围</el-tag>
        <span class="hint">预览视图：底图 + 所选数据空域叠加，可缩放 / 拖拽查看周边空域</span>
      </div>
    </div>
  </el-dialog>
</template>

<script setup>
import { ref, watch, nextTick } from 'vue'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { configApi } from '../../api'

const props = defineProps({
  visible: { type: Boolean, default: false },
  title: { type: String, default: '数据预览' },
  // GeoJSON Feature[]（矢量数据预览，逐要素高亮）
  features: { type: Array, default: () => [] },
  // { bounds: [[s,w],[n,e]], label }（栅格 DEM 覆盖范围矩形）
  rect: { type: Object, default: null },
  // [{label, value}] 元信息卡
  info: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false }
})
const emit = defineEmits(['update:visible'])

const mapEl = ref(null)
let map = null
let layerGroup = null

// 底图瓦片默认地址，运行时经 /api/config 获取（etc/svr.cfg 的 basemap_url）
const TILES_DEFAULT = 'http://192.168.12.254:7781/tiles/gdwx/{z}/{x}/{y}.jpeg'
// gdwx 瓦片缓存仅 6-10 级，maxNativeZoom 之上由 Leaflet 放大 10 级瓦片兜底
const TILE_OPTS = { maxZoom: 18, maxNativeZoom: 10, minZoom: 3, attribution: '' }
const PALETTE = ['#e6194b', '#3cb44b', '#4363d8', '#f58231', '#911eb4',
  '#46f0f0', '#f032e6', '#bcf60c', '#008080', '#9a6324']

let tilesUrl = TILES_DEFAULT
let tileLayer = null

// 拿到后端配置后热切换底图；后端不可达时保持默认地址
configApi.get().then(c => {
  if (c && c.basemap_url && c.basemap_url !== tilesUrl) {
    tilesUrl = c.basemap_url
    if (tileLayer) tileLayer.setUrl(tilesUrl)
  }
}).catch(() => {})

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
  props.features.forEach((f, i) => {
    if (!f || !f.geometry) return
    const color = PALETTE[i % PALETTE.length]
    const g = L.geoJSON(f.geometry, {
      style: { color, weight: 2.2, fillColor: color, fillOpacity: 0.15 },
      pointToLayer: (_ft, latlng) => L.circleMarker(latlng, {
        radius: 8, color: '#1f2d3d', weight: 2, fillColor: color, fillOpacity: 1
      })
    })
    const name = f.properties && f.properties.name
    if (name) g.bindTooltip(String(name), { sticky: true })
    g.addTo(group)
  })
  if (props.rect && props.rect.bounds) {
    L.rectangle(props.rect.bounds, {
      color: '#f7ba2a', weight: 2, dashArray: '6 4',
      fillColor: '#f7ba2a', fillOpacity: 0.08
    }).bindTooltip(props.rect.label || '覆盖 / 空域范围', { sticky: true }).addTo(group)
  }
  group.addTo(layerGroup)
  const b = group.getBounds()
  if (b && b.isValid()) map.fitBounds(b.pad(0.15))
  else map.setView([30, 110], 4)
}

async function onOpen() {
  await nextTick()
  ensureMap()
  setTimeout(() => {
    if (map) {
      map.invalidateSize()
      render()
    }
  }, 100)
}

// 弹层打开期间数据异步到位（如 DEM 元信息 / 覆盖范围）后重渲染
watch(() => [props.features, props.rect], () => { if (map) render() })

/** 关闭时释放地图实例，下次打开重建（避免容器尺寸变化导致渲染异常） */
function cleanup() {
  if (map) { map.remove(); map = null; layerGroup = null }
}
</script>

<style scoped>
.pv-desc { margin-bottom: 12px; }
.pv-desc .pv-val { word-break: break-all; }
.pv-map { width: 100%; height: 520px; border-radius: 4px; border: 1px solid #dcdfe6; }
.pv-legend { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 8px; }
.pv-legend .lg { background: #fff; }
.pv-legend .feat { color: #e6194b; border-color: #e6194b; }
.pv-legend .rect { color: #f7ba2a; border-color: #f7ba2a; }
</style>
