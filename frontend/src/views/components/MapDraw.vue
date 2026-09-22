<template>
  <div class="map-draw">
    <div ref="mapEl" class="draw-map"></div>
    <div class="draw-foot">
      <span class="hint">用地图左上角工具绘制多边形区域，绘制完成后录入该区域高度；点击已绘区域可删除</span>
      <el-button text type="danger" size="small" @click="clearAll">清空全部</el-button>
    </div>
  </div>
</template>

<script setup>
import { ref, watch, inject, onMounted, onBeforeUnmount } from 'vue'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import 'leaflet-draw'
import 'leaflet-draw/dist/leaflet.draw.css'
import { ElMessage, ElMessageBox } from 'element-plus'
import { configApi } from '../../api'

const props = defineProps({
  /** [{ geometry, height }] geometry 为 GeoJSON Polygon */
  modelValue: { type: Array, default: () => [] },
  /** 默认高度（新绘区域预填） */
  defaultHeight: { type: Number, default: 100 },
  center: { type: Array, default: () => [39.95, 116.05] },
  zoom: { type: Number, default: 10 }
})
const emit = defineEmits(['update:modelValue'])

const mapEl = ref(null)
let map = null
let layerGroup = null
let drawing = false

// 页签隐藏时容器尺寸为 0：切回「DEM 管理」一级页签或「栅格数据」二级页签后重算
const activeTab = inject('activeTab', null)
watch(activeTab, name => {
  if (name === 'dem' && map) {
    setTimeout(() => map && map.invalidateSize(), 100)
  }
})
const activeSubTab = inject('activeSubTab', null)
watch(activeSubTab, name => {
  if (name === 'dem' && map) {
    setTimeout(() => map && map.invalidateSize(), 100)
  }
})

// 底图瓦片默认地址，运行时经 /api/config 获取（etc/svr.cfg 的 basemap_url）
const TILES_DEFAULT = 'http://192.168.12.254:7781/tiles/gdwx/{z}/{x}/{y}.jpeg'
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

function setupDrawLocal() {
  L.drawLocal.draw.toolbar.buttons.polygon = '绘制多边形区域'
  L.drawLocal.draw.handlers.polygon.tooltip = {
    start: '点击地图开始绘制区域',
    cont: '继续点击添加节点',
    end: '点击起始点完成绘制'
  }
  L.drawLocal.draw.handlers.polygon.error = '<b>出错了：</b> 边不能交叉！'
}

function askHeight() {
  return ElMessageBox.prompt('请输入该区域的自定义高度（米，可为负）', '区域高度', {
    inputValue: String(props.defaultHeight),
    inputPattern: /^-?\d+(\.\d+)?$/,
    inputErrorMessage: '请输入有效数字',
    confirmButtonText: '确定',
    cancelButtonText: '取消'
  }).then(({ value }) => parseFloat(value)).catch(() => null)
}

function renderFeatures() {
  if (!layerGroup) return
  layerGroup.clearLayers()
  props.modelValue.forEach(f => {
    const layer = L.geoJSON(f.geometry, {
      style: { color: '#409eff', weight: 2, fillColor: '#409eff', fillOpacity: 0.25 }
    })
    layer.bindTooltip(`高度: ${f.height} m`, { sticky: true })
    layer.on('click', () => removeFeature(f))
    layer.eachLayer(l => layerGroup.addLayer(l))
  })
}

async function removeFeature(f) {
  try {
    await ElMessageBox.confirm('删除该高度区域？', '提示', {
      type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消'
    })
  } catch { return }
  emit('update:modelValue', props.modelValue.filter(x => x !== f))
}

function clearAll() {
  if (!props.modelValue.length) return
  emit('update:modelValue', [])
  ElMessage.success('已清空绘制区域')
}

// 绘制完成 → 录入高度 → 加入数据（图层由 watch 统一渲染）
function onCreated(e) {
  drawing = false
  askHeight().then(h => {
    if (h == null) return // 取消则丢弃该图形
    emit('update:modelValue', [...props.modelValue, { geometry: e.layer.toGeoJSON().geometry, height: h }])
  })
}

onMounted(() => {
  setupDrawLocal()
  map = L.map(mapEl.value, { preferCanvas: true }).setView(props.center, props.zoom)
  tileLayer = L.tileLayer(tilesUrl, TILE_OPTS).addTo(map)
  layerGroup = L.layerGroup().addTo(map)

  const drawControl = new L.Control.Draw({
    position: 'topleft',
    draw: {
      polyline: false, circle: false, rectangle: false,
      marker: false, circlemarker: false,
      polygon: { allowIntersection: false, showArea: true, shapeOptions: { color: '#409eff' } }
    },
    edit: false // 编辑/删除走自交互（点击区域删除 + 清空按钮），避免与数据不同步
  })
  map.addControl(drawControl)
  map.on('draw:drawstart', () => { drawing = true })
  map.on(L.Draw.Event.CREATED, onCreated)
  renderFeatures()
  setTimeout(() => map && map.invalidateSize(), 200)
})

onBeforeUnmount(() => {
  if (map) { map.remove(); map = null }
})

watch(() => props.modelValue, renderFeatures, { deep: true })
</script>

<style scoped>
.map-draw { width: 100%; }
.draw-map { width: 100%; height: 420px; border-radius: 4px; border: 1px solid #dcdfe6; }
.draw-foot { display: flex; align-items: center; justify-content: space-between; margin-top: 6px; }
</style>
