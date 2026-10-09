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
            <!-- 需求 21：类型列后新增行内预览（带底图，只显示当前矢量） -->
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
            <!-- 需求 22：大小列后新增行内预览（仅 TIF 出图，不带底图） -->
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
      <el-form-item>
        <el-button type="primary" :loading="loading" @click="submitItg">提交数据融合</el-button>
        <el-button class="btn-3d" :disabled="!canPreview" @click="togglePreview">{{ showPreview ? '收起预览' : '预览' }}</el-button>
      </el-form-item>
      <el-form-item v-if="showPreview && canPreview" label="融合预览">
        <div class="preview-wrap">
          <!-- 需求 18：仅出图预览所选 TIFF，不带底图 -->
          <div class="pv-tif" v-loading="pvLoading" element-loading-text="渲染 TIFF…">
            <img v-if="!pvRenderFail" :src="tiffRenderUrl" @error="pvRenderFail = true" alt="TIFF 预览" />
            <el-empty v-else description="该 TIFF 暂不支持出图渲染，仅展示元信息" :image-size="80" />
          </div>
          <el-descriptions v-if="pvMeta" :column="3" border size="small" class="pv-desc">
            <el-descriptions-item label="文件名">{{ pvMeta.name }}</el-descriptions-item>
            <el-descriptions-item label="格式">{{ pvMeta.format || '-' }}</el-descriptions-item>
            <el-descriptions-item label="大小">{{ fmtSize(pvMeta.size) }}</el-descriptions-item>
            <el-descriptions-item v-if="pvMeta.width && pvMeta.height" label="尺寸">
              {{ pvMeta.width }} × {{ pvMeta.height }}
            </el-descriptions-item>
            <el-descriptions-item v-if="Array.isArray(pvMeta.bbox) && pvMeta.bbox.length === 4"
                                  label="覆盖范围" :span="2">
              {{ pvMeta.bbox.map(v => Number(Number(v).toFixed(6))).join(', ') }}
            </el-descriptions-item>
          </el-descriptions>
          <div class="hint">预览为所选 TIFF 出图（不带底图）；正式融合结果提交后在任务中心预览/下载查看</div>
        </div>
      </el-form-item>
    </el-form>
  </el-card>

  <!-- 需求 21：矢量文件行内预览弹窗（MapPreview 带底图） -->
  <el-dialog v-model="pvDlg.visible" :title="pvDlg.title" width="720px" destroy-on-close>
    <MapPreview :wkt-a="pvDlg.wkt" :height="380" :legend="false" :default-zoom="9" />
  </el-dialog>

  <!-- 需求 22：TIFF 文件行内预览弹窗（仅出图，不带底图，与融合预览同款） -->
  <el-dialog v-model="tpDlg.visible" :title="tpDlg.title" width="720px" destroy-on-close>
    <div class="pv-tif">
      <img v-if="!tpDlg.fail" :src="tpDlg.url" @error="tpDlg.fail = true" alt="TIFF 预览" />
      <el-empty v-else description="该 TIFF 暂不支持出图渲染" :image-size="80" />
    </div>
  </el-dialog>
</template>

<script setup>
import { reactive, ref, computed, inject, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { featureApi, demApi, integrateApi } from '../api'
import MapPreview from './components/MapPreview.vue'
import { parseWKT, bboxOf } from '../wkt'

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

// 需求 21：矢量文件行内预览（带底图，仅显示当前矢量数据）
const pvDlg = reactive({ visible: false, title: '', wkt: '' })
function openVecPreview(row) {
  if (!row || !row.wkt) {
    ElMessage.warning('该数据无 WKT 几何，无法预览')
    return
  }
  pvDlg.title = '预览 - ' + (row.name || '#' + row.id)
  pvDlg.wkt = row.wkt
  pvDlg.visible = true
}

// 需求 22：TIFF 文件行内预览（仅 TIF 出图，不带底图）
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

/** 需求 18：预览仅渲染所选 TIFF 出图（不带底图），附元信息；渲染失败降级为仅元信息 */
const pvMeta = ref(null)
const pvLoading = ref(false)
const pvRenderFail = ref(false)
const pvTs = ref('')
const tiffRenderUrl = computed(() =>
  tiffSel.value ? `${demApi.renderUrl(tiffSel.value.name)}&_ts=${pvTs.value}` : '')
async function togglePreview() {
  showPreview.value = !showPreview.value
  if (!showPreview.value || !tiffSel.value) return
  pvRenderFail.value = false
  pvLoading.value = true
  try {
    pvMeta.value = await demApi.preview(tiffSel.value.name)
    pvTs.value = String(Date.now()) // 时间戳防缓存，避免上次渲染残留
  } catch (e) {
    pvMeta.value = null
    ElMessage.warning('TIFF 元信息获取失败：' + e.message)
  } finally {
    pvLoading.value = false
  }
}

// 需求 38：TIFF 地理范围缓存（name → bbox=[xmin,ymin,xmax,ymax]，经纬度）；null 表示不可得
const tiffBboxCache = {}
async function getTiffBbox(name) {
  if (tiffBboxCache[name] !== undefined) return tiffBboxCache[name]
  let bbox = null
  try {
    const meta = await demApi.preview(name)
    if (meta && Array.isArray(meta.bbox) && meta.bbox.length === 4) bbox = meta.bbox.map(Number)
  } catch { /* 取不到范围时不校验 */ }
  // 仅当范围呈经纬度量级才用于校验，避免投影坐标（米）误判
  if (bbox && !(bbox[0] >= -180 && bbox[0] <= 180 && bbox[1] >= -90 && bbox[1] <= 90 &&
                bbox[2] >= -180 && bbox[2] <= 180 && bbox[3] >= -90 && bbox[3] <= 90)) {
    bbox = null
  }
  tiffBboxCache[name] = bbox
  return bbox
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
  // 需求 38：矢量几何须与所选 TIFF 空间相交（范围级判定），否则弹窗提示并退出融合
  const vb = vecSel.value.wkt ? bboxOf(parseWKT(vecSel.value.wkt)) : null // [ymin,xmin,ymax,xmax]
  const tb = await getTiffBbox(tiffSel.value.name)                         // [xmin,ymin,xmax,ymax]
  if (vb && tb) {
    const [vymin, vxmin, vymax, vxmax] = vb
    const [txmin, tymin, txmax, tymax] = tb
    if (vxmax < txmin || vxmin > txmax || vymax < tymin || vymin > tymax) {
      ElMessageBox.alert(
        '所选矢量数据「' + (vecSel.value.name || '#' + vecSel.value.id) + '」与 TIFF 文件「' + tiffSel.value.name + '」在空间上不相交，无法融合。' +
        '\n矢量范围：经度 ' + vxmin + ' ~ ' + vxmax + '，纬度 ' + vymin + ' ~ ' + vymax +
        '\nTIFF 范围：经度 ' + txmin + ' ~ ' + txmax + '，纬度 ' + tymin + ' ~ ' + tymax,
        '矢量与 TIFF 不相交',
        { type: 'warning', confirmButtonText: '知道了' }
      ).catch(() => {})
      return
    }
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
.pv-tif {
  display: flex; align-items: center; justify-content: center;
  min-height: 200px; max-height: 420px; overflow: auto;
  background: #fff; border: 1px solid #dcdfe6; border-radius: 4px; padding: 12px;
}
.pv-tif img { max-width: 100%; max-height: 396px; object-fit: contain; image-rendering: pixelated; }
.pv-desc { margin-top: 10px; }
</style>
