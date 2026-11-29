// SPDX-License-Identifier: MIT
//
// Copyright (c) 2026 sxzc (xzc@example.com)

<template>
  <el-card shadow="never" class="card">
    <template #header>数据融合（矢量 + GeoTIFF 叠加分析，异步任务，提交后自动跳转任务中心）</template>
    <el-form :model="itg" label-width="130px" size="default">
      <!-- 矢量文件：多选（checkbox）+ 名称筛选 + 已选汇总 -->
      <el-form-item label="矢量文件" required>
        <div class="picker">
          <div class="picker-toolbar">
            <el-input v-model="vecFilter" placeholder="按名称/分类筛选…" clearable style="width: 220px" @input="vecPage = 1" />
            <el-button size="small" @click="toggleAllVecs">{{ allVecsSelected ? '全不选' : '全选当前页' }}</el-button>
            <span class="hint">多选矢量数据参与融合（{{ vecSelIds.length }} 条已选）；可跨页，数据在「地理空间数据管理-矢量数据」页维护</span>
          </div>
          <el-table :data="pagedVecs" v-loading="loadingVecs" size="small" border max-height="232"
                    @selection-change="onVecSelectionChange" ref="vecTableRef">
            <el-table-column type="selection" width="44" align="center" />
            <el-table-column prop="id" label="ID" width="56" />
            <el-table-column prop="name" label="名称" min-width="120" show-overflow-tooltip />
            <el-table-column prop="fclass" label="分类" width="90" show-overflow-tooltip />
            <el-table-column label="类型" width="110">
              <template #default="{ row }">{{ typeOf(row.wkt) }}</template>
            </el-table-column>
            <el-table-column label="操作" width="70" align="center">
              <template #default="{ row }">
                <el-button link type="success" size="small" @click.stop="openVecPreview(row)">预览</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无矢量数据，请先到矢量数据页新建/导入" :image-size="60" />
            </template>
          </el-table>
          <el-pagination v-model:current-page="vecPage" :page-size="5" :total="filteredVecs.length"
                         layout="total, prev, pager, next" background size="small" class="picker-pager" />
        </div>
      </el-form-item>
      <!-- TIFF 文件：单选不变 -->
      <el-form-item label="TIFF 文件" required>
        <div class="picker">
          <div class="picker-toolbar">
            <el-input v-model="tiffFilter" placeholder="按文件名筛选…" clearable style="width: 220px" @input="tiffPage = 1" />
            <span class="hint">单选一条 GeoTIFF 作为叠加底图；文件在「地理空间数据管理-栅格数据」页导入维护</span>
          </div>
          <el-table :data="pagedTiffs" v-loading="loadingTiffs" size="small" border max-height="232"
                    highlight-current-row @row-click="r => (tiffSel = r)">
            <el-table-column width="44" align="center">
              <template #default="{ row }">
                <el-radio v-model="tiffSelName" :value="row.name"><span></span></el-radio>
              </template>
            </el-table-column>
            <el-table-column prop="name" label="文件名" min-width="200" show-overflow-tooltip />
            <el-table-column label="大小" width="96">
              <template #default="{ row }">{{ fmtSize(row.size) }}</template>
            </el-table-column>
            <el-table-column label="操作" width="70" align="center">
              <template #default="{ row }">
                <el-button link type="success" size="small" @click.stop="openTiffPreview(row)">预览</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无 TIFF 文件，请先到栅格数据页导入" :image-size="60" />
            </template>
          </el-table>
          <el-pagination v-model:current-page="tiffPage" :page-size="5" :total="filteredTiffs.length"
                         layout="total, prev, pager, next" background size="small" class="picker-pager" />
        </div>
      </el-form-item>
      <!-- 高度：多选时统一高度 -->
      <el-form-item label="矢量高度（可选）">
        <el-input-number v-model="vecHeight" :min="-300" :max="10000" :controls="false" style="width: 160px" placeholder="-300 ~ 10000" />
        <span class="hint" style="margin-left: 10px">融合时所选全部矢量数据范围内以该高度值填充（米，-300 ~ 10000，可为负），留空按默认 255 填充</span>
      </el-form-item>
      <el-form-item>
        <el-button type="primary" :loading="loading" @click="submitItg">提交数据融合</el-button>
      </el-form-item>
    </el-form>
  </el-card>

  <!-- 矢量预览弹窗 -->
  <el-dialog v-model="pvDlg.visible" :title="pvDlg.title" width="720px" destroy-on-close>
    <MapPreview :wkt-a="pvDlg.wkt" :height="380" :legend="false" :default-zoom="9" />
  </el-dialog>

  <!-- TIFF 预览弹窗 -->
  <el-dialog v-model="tpDlg.visible" :title="tpDlg.title" width="720px" destroy-on-close>
    <div class="pv-tif">
      <img v-if="!tpDlg.fail" :src="tpDlg.url" @error="tpDlg.fail = true" alt="TIFF 预览" />
      <el-empty v-else description="该 TIFF 暂不支持出图渲染" :image-size="80" />
    </div>
  </el-dialog>
</template>

<script setup>
import { reactive, ref, computed, inject, onMounted, watch, nextTick } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { featureApi, demApi, integrateApi } from '../api'
import MapPreview from './components/MapPreview.vue'
import { parseWKT, bboxOf } from '../wkt'

const switchTab = inject('switchTab', null)

const itg = reactive({})
const loading = ref(false)
const vecHeight = ref(null)

// ---- 矢量文件列表（多选） ----
const vecs = ref([])
const loadingVecs = ref(false)
const vecFilter = ref('')
const vecPage = ref(1)
const vecSelIds = ref([])           // 多选 ID 数组（跨页持久）
const vecTableRef = ref(null)

const filteredVecs = computed(() => {
  const kw = vecFilter.value.trim().toLowerCase()
  if (!kw) return vecs.value
  return vecs.value.filter(v =>
    String(v.name || '').toLowerCase().includes(kw) ||
    String(v.fclass || '').toLowerCase().includes(kw))
})
const pagedVecs = computed(() => filteredVecs.value.slice((vecPage.value - 1) * 5, vecPage.value * 5))
const allVecsSelected = computed(() =>
  pagedVecs.value.length > 0 && pagedVecs.value.every(r => vecSelIds.value.includes(r.id)))

// 跨页同步: 翻页后恢复当前页的选中态
watch(vecPage, () => nextTick(syncTableSelection))
watch(vecFilter, () => nextTick(syncTableSelection))

function syncTableSelection() {
  if (!vecTableRef.value) return
  vecTableRef.value.clearSelection()
  for (const row of pagedVecs.value) {
    if (vecSelIds.value.includes(row.id)) vecTableRef.value.toggleRowSelection(row, true)
  }
}

function onVecSelectionChange(rows) {
  // rows 是当前页选中的行, 合并到 vecSelIds (去重)
  const curIds = rows.map(r => r.id)
  const pageIds = pagedVecs.value.map(r => r.id)
  // 保留不在当前页的 + 加入当前页新选中的
  vecSelIds.value = [
    ...vecSelIds.value.filter(id => !pageIds.includes(id)),
    ...curIds
  ]
}

function toggleAllVecs() {
  if (!vecTableRef.value) return
  if (allVecsSelected.value) {
    // 全不选当前页
    const pageIds = pagedVecs.value.map(r => r.id)
    vecSelIds.value = vecSelIds.value.filter(id => !pageIds.includes(id))
    vecTableRef.value.clearSelection()
  } else {
    vecTableRef.value.toggleAllSelection()
    const pageSel = pagedVecs.value.filter(r => vecTableRef.value.isRowSelected(r))
    onVecSelectionChange(pageSel)
  }
}

// ---- TIFF 文件列表（单选） ----
const tiffs = ref([])
const loadingTiffs = ref(false)
const tiffFilter = ref('')
const tiffPage = ref(1)
const tiffSel = ref(null)

const filteredTiffs = computed(() => {
  const kw = tiffFilter.value.trim().toLowerCase()
  return kw ? tiffs.value.filter(t => String(t.name || '').toLowerCase().includes(kw)) : tiffs.value
})
const pagedTiffs = computed(() => filteredTiffs.value.slice((tiffPage.value - 1) * 5, tiffPage.value * 5))
const tiffSelName = computed({
  get: () => (tiffSel.value ? tiffSel.value.name : ''),
  set: name => { tiffSel.value = tiffs.value.find(t => t.name === name) || null }
})

// 矢量预览
const pvDlg = reactive({ visible: false, title: '', wkt: '' })
function openVecPreview(row) {
  if (!row || !row.wkt) { ElMessage.warning('该数据无 WKT 几何，无法预览'); return }
  pvDlg.title = '预览 - ' + (row.name || '#' + row.id)
  pvDlg.wkt = row.wkt
  pvDlg.visible = true
}

// TIFF 预览
const tpDlg = reactive({ visible: false, title: '', url: '', fail: false })
function openTiffPreview(row) {
  if (!row || !row.name) return
  tpDlg.title = '预览 - ' + row.name
  tpDlg.fail = false
  tpDlg.url = demApi.renderUrl(row.name) + '&_ts=' + Date.now()
  tpDlg.visible = true
}

const typeOf = wkt => {
  const t = (String(wkt || '').match(/^(POINT|LINESTRING|POLYGON|MULTIPOINT|MULTILINESTRING|MULTIPOLYGON|GEOMETRYCOLLECTION)/i) || [, '-'])[1]
  return t ? t[0] + t.slice(1).toLowerCase() : '-'
}

function fmtSize(n) {
  const v = Number(n)
  if (!Number.isFinite(v) || v < 0) return '-'
  const u = ['B', 'KB', 'MB', 'GB']
  let i = 0, x = v
  while (x >= 1024 && i < u.length - 1) { x /= 1024; i++ }
  return `${x.toFixed(i === 0 || x >= 100 ? 0 : 1)} ${u[i]}`
}

async function loadVecs() {
  loadingVecs.value = true
  try {
    const res = await featureApi.list({ limit: 500 })
    vecs.value = res.features || []
    await nextTick(syncTableSelection)
  } catch (e) {
    ElMessage.error('矢量数据列表加载失败：' + e.message)
  } finally {
    loadingVecs.value = false
  }
}

async function loadTiffs() {
  loadingTiffs.value = true
  try {
    const data = await demApi.list()
    tiffs.value = (data.dems || []).filter(d => /\.(tif|tiff)$/i.test(d.name || ''))
  } catch (e) { } finally {
    loadingTiffs.value = false
  }
}

const tiffBboxCache = {}
async function getTiffBbox(name) {
  if (tiffBboxCache[name] !== undefined) return tiffBboxCache[name]
  let bbox = null
  try {
    const meta = await demApi.preview(name)
    if (meta && Array.isArray(meta.bbox) && meta.bbox.length === 4) bbox = meta.bbox.map(Number)
  } catch { }
  if (bbox && !(bbox[0] >= -180 && bbox[0] <= 180 && bbox[1] >= -90 && bbox[1] <= 90 &&
                bbox[2] >= -180 && bbox[2] <= 180 && bbox[3] >= -90 && bbox[3] <= 90)) {
    bbox = null
  }
  tiffBboxCache[name] = bbox
  return bbox
}

async function submitItg() {
  if (vecSelIds.value.length === 0) {
    ElMessage.warning('请至少选择一条矢量数据')
    return
  }
  if (!tiffSel.value) {
    ElMessage.warning('请选择一条 TIFF 文件')
    return
  }
  // 范围校验：所有选中矢量的 bbox 须与 TIFF 相交
  const tb = await getTiffBbox(tiffSel.value.name)
  if (tb) {
    const [txmin, tymin, txmax, tymax] = tb
    const names = []
    for (const vid of vecSelIds.value) {
      const v = vecs.value.find(x => x.id === vid)
      if (!v) continue
      names.push(v.name || '#' + vid)
      if (v.wkt) {
        const vb = bboxOf(parseWKT(v.wkt))
        if (vb) {
          const [vymin, vxmin, vymax, vxmax] = vb
          if (vxmax < txmin || vxmin > txmax || vymax < tymin || vymin > tymax) {
            ElMessageBox.alert(
              '所选矢量「' + (v.name || '#' + vid) + '」与 TIFF「' + tiffSel.value.name + '」在空间上不相交，无法融合。',
              '矢量与 TIFF 不相交',
              { type: 'warning', confirmButtonText: '知道了' }
            ).catch(() => { })
            return
          }
        }
      }
    }
  }
  loading.value = true
  try {
    const payload = { vector_ids: vecSelIds.value, tiff: tiffSel.value.name }
    const h = Number(vecHeight.value)
    if (Number.isFinite(h)) payload.height = Math.min(10000, Math.max(-300, h))
    const res = await integrateApi.submit(payload)
    ElMessage.success(`已提交任务 ${res.task_id}（${vecSelIds.value.length} 条矢量 + TIFF）`)
    if (switchTab) switchTab('tasks')
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

onMounted(() => { loadVecs(); loadTiffs() })
</script>

<style scoped>
.card { margin-bottom: 16px; }
.picker { width: 100%; }
.picker-toolbar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 8px; }
.picker-pager { display: flex; justify-content: flex-end; margin-top: 8px; }
.pv-tif {
  display: flex; align-items: center; justify-content: center;
  min-height: 200px; max-height: 420px; overflow: auto;
  background: #fff; border: 1px solid #dcdfe6; border-radius: 4px; padding: 12px;
}
.pv-tif img { max-width: 100%; max-height: 396px; object-fit: contain; image-rendering: pixelated; }
</style>
