<template>
  <div class="map-sketch">
    <div ref="mapEl" class="sketch-map" :style="{ height: height + 'px' }"></div>
    <div class="sketch-foot">
      <span class="hint">地图左上角工具手绘：标注点 / 折线 / 多边形，绘制完成自动弹出录入表单</span>
      <span class="hint">蓝 = 列表要素，橙 = 选中要素，点击要素可定位到表格行</span>
    </div>
  </div>
</template>

<script setup>
import { ref, watch, inject, onMounted, onBeforeUnmount } from 'vue'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import 'leaflet-draw'
import 'leaflet-draw/dist/leaflet.draw.css'
import { configApi } from '../../api'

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
    end: '双击任意位置完成绘制'
  }
  L.drawLocal.draw.handlers.polygon.tooltip = {
    start: '点击地图开始绘制多边形',
    cont: '继续点击添加节点',
    end: '点击起始点完成绘制'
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

function onCreated(e) {
  if (!props.keepDrawn) map.removeLayer(e.layer)
  emit('created', e.layer.toGeoJSON().geometry)
}

onMounted(() => {
  setupDrawLocal()
  map = L.map(mapEl.value, { preferCanvas: true }).setView(props.center, props.zoom)
  tileLayer = L.tileLayer(TILES_DEFAULT, TILE_OPTS).addTo(map)
  layerGroup = L.layerGroup().addTo(map)

  const drawControl = new L.Control.Draw({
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
.sketch-foot { display: flex; align-items: center; justify-content: space-between; margin-top: 6px; }
</style>
