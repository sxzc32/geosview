<template>
  <el-card shadow="never" class="card">
    <template #header>数据融合（矢量 + GeoTIFF 叠加分析，异步任务，提交后自动跳转任务中心）</template>
    <el-form :model="itg" label-width="130px" size="default">
      <!-- 矢量文件：矢量库要素单选列表（5 行/页）+ 名称筛选 -->
      <el-form-item label="矢量文件" required>
        <div class="picker">
          <div class="picker-toolbar">
            <el-input v-model="vecFilter" placeholder="按名称/分类筛选…" clearable style="width: 220px" @input="vecPage = 1" />
            <span class="hint">单选一条矢量数据参与融合；数据在「地理空间数据管理-矢量数据」页维护</span>
          </div>
          <el-table :data="pagedVecs" v-loading="loadingVecs" size="small" border max-height="232"
                    highlight-current-row @row-click="r => (vecSel = r)">
            <el-table-column width="44" align="center">
              <template #default="{ row }">
                <el-radio v-model="vecSelId" :value="row.id"><span></span></el-radio>
              </template>
            </el-table-column>
            <el-table-column prop="id" label="ID" width="56" />
            <el-table-column prop="name" label="名称" min-width="120" show-overflow-tooltip />
            <el-table-column prop="fclass" label="分类" width="90" show-overflow-tooltip />
            <el-table-column label="类型" width="110">
              <template #default="{ row }">{{ typeOf(row.wkt) }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无矢量数据，请先到矢量数据页新建/导入" :image-size="60" />
            </template>
          </el-table>
          <el-pagination v-model:current-page="vecPage" :page-size="5" :total="filteredVecs.length"
                         layout="total, prev, pager, next" background size="small" class="picker-pager" />
        </div>
      </el-form-item>
      <!-- TIFF 文件：栅格目录单选列表（5 行/页）+ 文件名筛选 -->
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
            <template #empty>
              <el-empty description="暂无 TIFF 文件，请先到栅格数据页导入" :image-size="60" />
            </template>
          </el-table>
          <el-pagination v-model:current-page="tiffPage" :page-size="5" :total="filteredTiffs.length"
                         layout="total, prev, pager, next" background size="small" class="picker-pager" />
        </div>
      </el-form-item>
      <el-form-item>
        <el-button type="primary" :loading="loading" @click="submitItg">提交数据融合</el-button>
        <el-button :disabled="!canPreview" @click="togglePreview">{{ showPreview ? '收起预览' : '预览' }}</el-button>
      </el-form-item>
      <el-form-item v-if="showPreview && canPreview" label="融合预览">
        <div class="preview-wrap">
          <MapPreview :wkt-a="vecSel.wkt" :wkt-b="tiffRectWkt" :height="320"
                      legend-a="矢量要素（蓝）" legend-b="TIFF 覆盖范围（红虚线）" tab-name="integrate" />
          <div class="hint">蓝为所选矢量要素，红虚线为所选 TIFF 覆盖范围；正式融合结果（叠加出图）提交后在任务中心下载查看</div>
        </div>
      </el-form-item>
    </el-form>
  </el-card>
</template>

<script setup>
import { reactive, ref, computed, inject, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { featureApi, demApi, integrateApi } from '../api'
import MapPreview from './components/MapPreview.vue'

const switchTab = inject('switchTab', null)

const itg = reactive({})
const loading = ref(false)

// ---- 矢量文件列表 ----
const vecs = ref([])
const loadingVecs = ref(false)
const vecFilter = ref('')
const vecPage = ref(1)
const vecSel = ref(null)

const filteredVecs = computed(() => {
  const kw = vecFilter.value.trim().toLowerCase()
  if (!kw) return vecs.value
  return vecs.value.filter(v =>
    String(v.name || '').toLowerCase().includes(kw) ||
    String(v.fclass || '').toLowerCase().includes(kw))
})
const pagedVecs = computed(() => filteredVecs.value.slice((vecPage.value - 1) * 5, vecPage.value * 5))
const vecSelId = computed({
  get: () => (vecSel.value ? vecSel.value.id : null),
  set: id => { vecSel.value = vecs.value.find(v => v.id === id) || null }
})

// ---- TIFF 文件列表 ----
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

const typeOf = wkt => {
  const t = (String(wkt || '').match(/^(POINT|LINESTRING|POLYGON|MULTIPOINT|MULTILINESTRING|MULTIPOLYGON|GEOMETRYCOLLECTION)/i) || [, '-'])[1]
  return t ? t[0] + t.slice(1).toLowerCase() : '-'
}

function fmtSize(n) {
  const v = Number(n)
  if (!Number.isFinite(v) || v < 0) return '-'
  const u = ['B', 'KB', 'MB', 'GB']
  let i = 0
  let x = v
  while (x >= 1024 && i < u.length - 1) { x /= 1024; i++ }
  return `${x.toFixed(i === 0 || x >= 100 ? 0 : 1)} ${u[i]}`
}

async function loadVecs() {
  loadingVecs.value = true
  try {
    const res = await featureApi.list({ limit: 500 })
    vecs.value = res.features || []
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
    // 仅 GeoTIFF 可作融合底图
    tiffs.value = (data.dems || []).filter(d => /\.(tif|tiff)$/i.test(d.name || ''))
  } catch (e) { /* TIFF 列表失败不阻塞提交 */ } finally {
    loadingTiffs.value = false
  }
}

const canPreview = computed(() => !!(vecSel.value && vecSel.value.wkt && tiffSel.value))
const showPreview = ref(false)

/** TIFF 覆盖范围矩形 → POLYGON WKT（预览红虚线）；解析失败返回空串 */
const tiffRectWkt = ref('')
async function togglePreview() {
  showPreview.value = !showPreview.value
  if (!showPreview.value || !tiffSel.value) return
  tiffRectWkt.value = ''
  try {
    const meta = await demApi.preview(tiffSel.value.name)
    const b = meta && meta.bbox
    if (Array.isArray(b) && b.length === 4) {
      const [x0, y0, x1, y1] = b
      const n = v => Number(Number(v).toFixed(9))
      tiffRectWkt.value =
        `POLYGON ((${n(x0)} ${n(y0)}, ${n(x1)} ${n(y0)}, ${n(x1)} ${n(y1)}, ${n(x0)} ${n(y1)}, ${n(x0)} ${n(y0)}))`
    } else {
      ElMessage.warning('该 TIFF 无法解析覆盖范围，预览仅显示矢量要素')
    }
  } catch (e) {
    ElMessage.warning('TIFF 覆盖范围解析失败：' + e.message)
  }
}

async function submitItg() {
  if (!vecSel.value) {
    ElMessage.warning('请选择一条矢量数据')
    return
  }
  if (!tiffSel.value) {
    ElMessage.warning('请选择一条 TIFF 文件')
    return
  }
  loading.value = true
  try {
    const res = await integrateApi.submit({ vector_id: vecSel.value.id, tiff: tiffSel.value.name })
    ElMessage.success(`已提交任务 ${res.task_id}`)
    showPreview.value = false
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
.preview-wrap { width: 100%; }
.preview-wrap .hint { margin-top: 6px; }
</style>
