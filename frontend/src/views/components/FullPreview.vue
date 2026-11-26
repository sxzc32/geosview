// SPDX-License-Identifier: MIT
//
// Copyright (c) 2026 sxzc (xzc@example.com)

<template>
  <!-- DEM 整页预览：仅展示 TIF 出图与元信息，不带底图（需求 11） -->
  <div v-if="ready && demMode" class="pv-dem">
    <div class="pv-dem-head">
      <span class="pv-dem-title">{{ pvTitle }}</span>
      <el-button size="small" text @click="goBack">返回</el-button>
    </div>
    <el-descriptions :column="2" border size="small" class="pv-dem-desc">
      <el-descriptions-item v-for="(it, i) in pvInfo" :key="i" :label="it.label">
        <span class="pv-val">{{ it.value }}</span>
      </el-descriptions-item>
    </el-descriptions>
    <div class="pv-dem-body">
      <img v-if="pvImage && pvImage.url" :src="pvImage.url" class="pv-dem-img" alt="DEM 渲染" />
      <el-empty v-else description="该格式暂不支持出图渲染，仅展示元信息" :image-size="80" />
    </div>
  </div>
  <PreviewMap v-else-if="ready" :fullscreen="true" :visible="true" :title="pvTitle"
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
// DEM 预览走无地图模式（需求 11）
const demMode = ref(false)
const pvTitle = ref('数据预览')
const pvFeatures = ref([])
const pvRect = ref(null)
const pvImage = ref(null)
const pvInfo = ref([])

function goBack() {
  location.hash = ''
  history.back()
}

/** 矢量整页预览：#/preview/vector/:id
 * 目标要素橙色高亮；地图上只显示这一个矢量数据，其它矢量数据不上图（需求 8） */
async function openVector(id) {
  const resp = await featureApi.get(id)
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
  const target = toFeat(f)
  if (target) {
    target.properties.__sel = true
    feats.push(target)
  }
  pvFeatures.value = feats
  ready.value = true
}

/** 栅格整页预览：#/preview/dem?name=xxx（仅出图 + 元信息，不带地图，需求 11） */
async function openDem(name) {
  demMode.value = true
  const meta = await demApi.preview(name)
  pvTitle.value = `预览 - ${meta.name}`
  pvInfo.value = [
    { label: '文件名', value: meta.name },
    { label: '格式', value: meta.format || '-' },
    { label: '大小', value: fmtSize(meta.size) }
  ]
  if (meta.width && meta.height) {
    pvInfo.value.push({ label: '尺寸', value: `${meta.width} × ${meta.height}` })
  }
  try {
    const rm = await demApi.renderMeta(meta.name)
    pvInfo.value.push(
      { label: '最低高程 (m)', value: rm.elev_min },
      { label: '最高高程 (m)', value: rm.elev_max },
      { label: '出图尺寸', value: `${rm.width} × ${rm.height}` })
    pvImage.value = { url: demApi.renderUrl(meta.name) }
  } catch (_) { /* 该格式不支持渲染，仅展示元信息 */ }
  ready.value = true
}

function fmtSize(n) {
  const v = Number(n)
  if (!Number.isFinite(v) || v < 0) return '-'
  if (v > 1024 * 1024) return (v / 1024 / 1024).toFixed(1) + ' MB'
  if (v > 1024) return (v / 1024).toFixed(1) + ' KB'
  return v + ' B'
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
  ready.value = true // 即便失败也渲染空视图 + 返回入口
})
</script>

<style scoped>
.fp-loading { position: fixed; inset: 0; }
.pv-dem {
  position: fixed; inset: 0; z-index: 2000; background: #f5f7fa;
  display: flex; flex-direction: column; padding: 16px; box-sizing: border-box;
}
.pv-dem-head {
  display: flex; justify-content: space-between; align-items: center;
  font-weight: 600; margin-bottom: 12px; gap: 16px;
}
.pv-dem-desc { flex: none; }
.pv-dem-body {
  flex: 1; display: flex; align-items: center; justify-content: center;
  overflow: auto; background: #fff; border: 1px solid #dcdfe6;
  border-radius: 4px; margin-top: 12px; padding: 12px;
}
.pv-dem-img {
  max-width: 100%; max-height: 100%; object-fit: contain;
  image-rendering: pixelated;
}
</style>
