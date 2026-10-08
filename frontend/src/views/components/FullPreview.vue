<template>
  <PreviewMap v-if="ready" :fullscreen="true" :visible="true" :title="pvTitle"
              :features="pvFeatures" :rect="pvRect" :image="pvImage" :info="pvInfo" />
  <div v-else class="fp-loading" v-loading="true" element-loading-text="加载预览数据…"></div>
</template>

<script setup>
/**
 * 整页预览（差异9）：hash 路由 #/preview/vector/:id 与 #/preview/dem?name=xxx，
 * 由 App.vue 在哈希匹配时挂载本组件（SPA 无 vue-router，弹层"整页打开"新窗口直达）。
 */
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { demApi, featureApi } from '../../api'
import PreviewMap from './PreviewMap.vue'

const ready = ref(false)
const pvTitle = ref('数据预览')
const pvFeatures = ref([])
const pvRect = ref(null)
const pvImage = ref(null)
const pvInfo = ref([])

function bboxToBounds(b) {
  return b && b.length === 4 && b.every(Number.isFinite) && b[2] > b[0] && b[3] > b[1]
    ? [[b[1], b[0]], [b[3], b[2]]] : null
}

/** 矢量整页预览：#/preview/vector/:id
 * 目标要素橙色高亮，其余矢量数据一并上图作为周边上下文（需求 8） */
async function openVector(id) {
  const [resp, listResp] = await Promise.all([
    featureApi.get(id),
    featureApi.list({ limit: 2000, offset: 0 }).catch(() => null) // 列表服务不可用时仍可只看目标
  ])
  const f = resp && (resp.feature || resp)
  if (!f || !f.wkt) throw new Error('要素不存在或无 WKT')
  pvTitle.value = `预览 - ${f.name || '#' + f.id}`
  let props = '-'
  if (f.properties && Object.keys(f.properties).length) {
    try { props = JSON.stringify(f.properties) } catch { props = '-' }
  }
  pvInfo.value = [
    { label: 'ID', value: f.id },
    { label: '名称', value: f.name || '-' },
    { label: '分类', value: f.fclass || '-' },
    { label: '属性', value: props }
  ]
  // parseWKT 产出大写 type（POINT 等），Leaflet L.geoJSON 类型大小写敏感，
  // 必须经 toGeojson 转为标准 GeoJSON（Point 等），否则报 Invalid GeoJSON object
  const { parseWKT, toGeojson } = await import('../../wkt.js')
  const toFeat = row => {
    const g = row.geometry || toGeojson(parseWKT(row.wkt))
    return g
      ? { type: 'Feature', properties: { id: row.id, name: row.name || String(row.id) }, geometry: g }
      : null
  }
  const feats = []
  // 其余要素先入列（下层淡显），目标要素最后入列保证最上层
  ;(listResp && listResp.features ? listResp.features : []).forEach(row => {
    if (!row || row.id === id || !row.wkt) return
    const ft = toFeat(row)
    if (ft) feats.push(ft)
  })
  const target = toFeat(f)
  if (target) {
    target.properties.__sel = true
    feats.push(target)
  }
  pvFeatures.value = feats
  ready.value = true
}

/** 栅格整页预览：#/preview/dem?name=xxx（范围框 + 高程渲染叠加） */
async function openDem(name) {
  const meta = await demApi.preview(name)
  pvTitle.value = `预览 - ${meta.name}`
  pvInfo.value = [{ label: '文件名', value: meta.name }, { label: '格式', value: meta.format || '-' }]
  const bounds = bboxToBounds(meta.bbox)
  if (bounds) {
    pvRect.value = { bounds, label: meta.name }
    try {
      const rm = await demApi.renderMeta(meta.name)
      pvInfo.value = [...pvInfo.value,
        { label: '最低高程 (m)', value: rm.elev_min }, { label: '最高高程 (m)', value: rm.elev_max }]
      pvImage.value = { url: demApi.renderUrl(meta.name), bounds }
    } catch (_) { /* 该格式不支持渲染，仅显示范围框 */ }
  }
  ready.value = true
}

onMounted(async () => {
  const h = decodeURIComponent(location.hash || '')
  try {
    let m = h.match(/^#\/preview\/vector\/(\d+)/)
    if (m) return await openVector(Number(m[1]))
    m = h.match(/^#\/preview\/dem\?name=([^&]+)/)
    if (m) return await openDem(m[1])
    ElMessage.error('预览参数不合法')
  } catch (e) {
    ElMessage.error(e.message || '预览加载失败')
  }
  ready.value = true // 即便失败也渲染空地图 + 返回入口
})
</script>

<style scoped>
.fp-loading { position: fixed; inset: 0; }
</style>
