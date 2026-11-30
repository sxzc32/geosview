// SPDX-License-Identifier: MIT
//
// Copyright (c) 2026 sxzc (xzc@example.com)

<template>
  <el-card shadow="never">
    <div class="toolbar">
      <el-switch v-model="auto" active-text="自动刷新" />
      <el-button size="small" style="margin-left: 16px" @click="load(true)">刷新</el-button>
      <el-popconfirm title="确认清空所有历史任务（运行中/等待中的保留）？" @confirm="onClearAll">
        <template #reference>
          <el-button size="small" type="danger" plain style="margin-left: auto">清空历史</el-button>
        </template>
      </el-popconfirm>
      <span class="hint">每 3 秒轮询上游任务列表</span>
    </div>

    <el-table :data="pagedTasks" v-loading="loading" size="small" border>
      <el-table-column label="任务 ID" width="300">
        <template #default="{ row }">
          <el-tooltip :content="row.task_id" placement="top">
            <span class="mono">{{ row.task_id }}</span>
          </el-tooltip>
        </template>
      </el-table-column>
      <el-table-column prop="type" label="类型" width="110" />
      <el-table-column label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="statusType(row.status)" size="small">{{ row.status }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="耗时(ms)" width="100">
        <template #default="{ row }">{{ fmtMs(row.elapsed_ms) }}</template>
      </el-table-column>
      <el-table-column label="创建时间" width="180">
        <template #default="{ row }">{{ fmtTime(row.created_at) }}</template>
      </el-table-column>
      <el-table-column label="操作">
        <template #default="{ row }">
          <el-button text type="primary" size="small" @click="showDetail(row.task_id)">详情</el-button>
          <el-button v-if="row.status === 'done'" text type="success" size="small" @click="previewTask(row)">预览</el-button>
          <el-button text type="primary" size="small" :disabled="row.status !== 'done'" @click="dlTask(row)">
            {{ row.type === 'integrate' ? '下载 TIFF' : '下载 ZIP' }}
          </el-button>
          <el-popconfirm title="删除这条任务？" @confirm="onDelete(row)">
            <template #reference>
              <el-button text type="danger" size="small" :disabled="isRunning(row)">删除</el-button>
            </template>
          </el-popconfirm>
        </template>
      </el-table-column>
      <template #empty>
        <el-empty description="暂无任务" :image-size="60" />
      </template>
    </el-table>
    <!-- 需求 77：历史任务列表分页（轮询全量取回，前端切片；页码按数据量收拢防空页） -->
    <div class="pager">
      <el-pagination
        v-model:current-page="page"
        v-model:page-size="pageSize"
        :page-sizes="[10, 20, 50, 100]"
        :total="tasks.length"
        layout="total, sizes, prev, pager, next"
        background
      />
    </div>

    <el-dialog v-model="detailVisible" :title="`任务详情 ${detail.task_id || ''}`" width="720px">
      <template v-if="detail.task_id">
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="类型">{{ detail.type }}</el-descriptions-item>
          <el-descriptions-item label="状态">
            <el-tag :type="statusType(detail.status)" size="small">{{ detail.status }}</el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="耗时(ms)">{{ fmtMs(detail.elapsed_ms) }}</el-descriptions-item>
          <el-descriptions-item label="创建时间">{{ fmtTime(detail.created_at) }}</el-descriptions-item>
          <el-descriptions-item label="输出目录" :span="2">
            <span class="mono">{{ detail.output_dir || '-' }}</span>
          </el-descriptions-item>
          <el-descriptions-item label="消息" :span="2">{{ detail.message || '-' }}</el-descriptions-item>
        </el-descriptions>

        <h4 class="sec">参数</h4>
        <pre class="mono pre">{{ JSON.stringify(detail.params || {}, null, 2) }}</pre>

        <h4 class="sec">产物文件</h4>
        <ul class="files">
          <li v-for="f in detail.files || []" :key="fname(f)">
            <a :href="taskFileUrl(detail.task_id, fname(f))" target="_blank">{{ fname(f) }}</a>
            <el-button v-if="canPreviewFile(detail.type, fname(f))" text type="success" size="small"
                       class="file-pv" @click="previewFile(detail.task_id, detail.type, fname(f))">预览</el-button>
          </li>
          <li v-if="!(detail.files || []).length" class="hint">无产物文件</li>
        </ul>

        <!-- 需求 101：数据融合任务产物为单文件 integrated.tif，按钮分流为「下载任务 TIFF」 -->
        <el-button v-if="detail.zip || detail.status === 'done'" type="primary" size="small" @click="dlTask(detail)">
          {{ detail.type === 'integrate' ? '下载任务 TIFF' : '下载任务 ZIP' }}
        </el-button>
      </template>
    </el-dialog>

    <!-- 需求 19：任务产物 TIF 出图预览（不带底图） -->
    <el-dialog v-model="pvVisible" :title="`任务预览 ${pvTaskId}`" width="860px" top="6vh">
      <el-descriptions v-if="pvMeta" :column="3" border size="small" class="pv-desc">
        <el-descriptions-item label="产物文件">{{ pvFile }}</el-descriptions-item>
        <el-descriptions-item label="高程范围 (m)">{{ pvMeta.elev_min }} ~ {{ pvMeta.elev_max }}</el-descriptions-item>
        <el-descriptions-item label="出图尺寸">{{ pvMeta.width }} × {{ pvMeta.height }}</el-descriptions-item>
      </el-descriptions>
      <div class="pv-body" v-loading="pvLoading" element-loading-text="渲染产物 TIF…">
        <img v-if="!pvRenderFail" :src="pvUrl" @error="pvRenderFail = true" alt="任务产物预览" />
        <el-empty v-else description="该产物暂不支持出图渲染（仅未压缩 GeoTIFF）" :image-size="80" />
      </div>
    </el-dialog>

    <!-- 需求 49：coverage 任务地图预览（coverage.shp + 底图） -->
    <el-dialog v-model="mapVisible" :title="`覆盖预览 ${mapTaskId}`" width="860px" top="6vh" destroy-on-close>
      <div v-loading="mapLoading" element-loading-text="加载覆盖结果…">
        <MapPreview :layers="mapLayers" :height="420" :legend="false" />
        <div class="hint" style="margin-top: 6px">
          彩色多边形为各高度层的信号覆盖范围（coverage.shp），底图辅助定位
        </div>
      </div>
    </el-dialog>
  </el-card>
</template>

<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage } from 'element-plus'
import { geosApi, demApi, taskFileUrl, taskZipUrl } from '../api'
import { geomToWkt } from '../wkt'
import MapPreview from './components/MapPreview.vue'

const INTERVAL = 3000
const tasks = ref([])
const loading = ref(false)
// 需求 77：前端分页（轮询全量取回后切片展示）
const page = ref(1)
const pageSize = ref(10)
const pagedTasks = computed(() => tasks.value.slice((page.value - 1) * pageSize.value, page.value * pageSize.value))
const auto = ref(true)
const detailVisible = ref(false)
const detail = ref({})

let timer = null

function statusType(s) {
  return { pending: 'info', running: 'warning', done: 'success', error: 'danger' }[s] || 'info'
}

// 需求 58：耗时只显示毫秒整数部分
function fmtMs(v) {
  return v == null ? '-' : Math.round(Number(v))
}

function fmtTime(v) {
  if (v == null || v === '') return '-'
  if (typeof v === 'number' && v > 1e9) {
    return new Date(v < 1e12 ? v * 1000 : v).toLocaleString('zh-CN', { hour12: false })
  }
  return v
}

function fname(f) {
  return typeof f === 'string' ? f : (f.name || JSON.stringify(f))
}

async function load(manual = false) {
  if (manual) loading.value = true
  try {
    const data = await geosApi.tasks()
    tasks.value = data.tasks || []
    const maxPage = Math.max(1, Math.ceil(tasks.value.length / pageSize.value))
    if (page.value > maxPage) page.value = maxPage
  } catch (e) {
    // 轮询失败静默（服务重启/网络抖动），手动刷新时提示
    if (manual) ElMessage.error(e.message)
  } finally {
    if (manual) loading.value = false
  }
}

function startTimer() {
  stopTimer()
  timer = setInterval(() => load(false), INTERVAL)
}
function stopTimer() {
  if (timer) { clearInterval(timer); timer = null }
}

watch(auto, v => (v ? startTimer() : stopTimer()))

// ---- 任务删除/清空（需求：清理历史分析结果） ----
function isRunning(row) { return row.status === 'running' || row.status === 'pending' }
async function onDelete(row) {
  try {
    await geosApi.deleteTask(row.task_id)
    ElMessage.success('已删除')
    await load(true)
  } catch (e) { ElMessage.error(e.message) }
}
async function onClearAll() {
  try {
    await geosApi.clearTasks()
    ElMessage.success('已清空历史任务')
    await load(true)
  } catch (e) { ElMessage.error(e.message) }
}

async function showDetail(id) {
  try {
    detail.value = await geosApi.task(id)
    detailVisible.value = true
  } catch (e) {
    ElMessage.error(e.message)
  }
}

// 需求 101：数据融合任务产物为单文件 integrated.tif（上游 zip 端点对其不适用），
// 下载按钮按类型分流：integrate → task/file 下载 integrated.tif，其余 → zip
// 需求 119：融合产物下载保存文件名改为任务 ID（上游无 Content-Disposition，
// 同源链接 a.download 属性生效），保留 .tif 扩展名
function dlTask(task) {
  const id = task.task_id
  if (task.type === 'integrate') {
    const a = document.createElement('a')
    a.href = taskFileUrl(id, 'integrated.tif')
    a.download = `${id}.tif`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
  } else {
    window.open(taskZipUrl(id))
  }
}

// ---- 需求 19：任务产物 TIF 出图预览 ----
const pvVisible = ref(false)
const pvTaskId = ref('')
const pvFile = ref('')
const pvMeta = ref(null)
const pvLoading = ref(false)
const pvRenderFail = ref(false)
const pvTs = ref('')
const pvUrl = computed(() =>
  pvTaskId.value && pvFile.value
    ? `${demApi.taskRenderUrl(pvTaskId.value, pvFile.value)}&_ts=${pvTs.value}` : '')

const isTif = name => /\.(tif|tiff)$/i.test(name || '')

/** 打开产物预览：meta 取高程范围/出图尺寸，时间戳防缓存 */
async function openTaskPreview(taskId, name) {
  pvTaskId.value = taskId
  pvFile.value = name
  pvRenderFail.value = false
  pvLoading.value = true
  pvVisible.value = true
  try {
    pvMeta.value = await demApi.taskRenderMeta(taskId, name)
    pvTs.value = String(Date.now())
  } catch (e) {
    pvMeta.value = null
    ElMessage.warning('产物渲染元信息获取失败：' + e.message)
  } finally {
    pvLoading.value = false
  }
}

/** 列表行预览：按任务类型分流（需求 49）
 *  - coverage → 地图弹窗：coverage.shp 几何 + 底图（走本地 coverage-geojson，不依赖上游任务详情）
 *  - integrate → 直接渲染融合产物 integrated.tif（产物按 task_id 从文件系统读取，同样不依赖详情）
 *  - 其它 → 查详情找首个 TIF；详情过期时给出明确提示
 */
async function previewTask(row) {
  if (row.type === 'coverage') {
    await previewCoverageMap(row.task_id)
    return
  }
  if (row.type === 'integrate') {
    openTaskPreview(row.task_id, 'integrated.tif')
    return
  }
  try {
    const d = await geosApi.task(row.task_id)
    const tif = (d.files || []).map(fname).find(isTif)
    if (!tif) {
      ElMessage.warning('该任务无可预览的 TIF 产物')
      return
    }
    openTaskPreview(d.task_id || row.task_id, tif)
  } catch (e) {
    ElMessage.error('任务详情获取失败：' + e.message + '（上游仅保留近期任务详情，产物可能已无法预览）')
  }
}

// ---- 需求 49：coverage 任务地图预览（coverage.shp + 底图） ----
const COV_PALETTE = ['#1e6fff', '#e64340', '#18a058', '#f0a020', '#9254de',
  '#13c2c2', '#eb2f96', '#a0d911', '#fa8c16', '#2f54eb']
const mapVisible = ref(false)
const mapTaskId = ref('')
const mapLayers = ref([])
const mapLoading = ref(false)

async function previewCoverageMap(taskId) {
  mapTaskId.value = taskId
  mapLayers.value = []
  mapLoading.value = true
  mapVisible.value = true
  try {
    const data = await demApi.coverageGeojson(taskId)
    mapLayers.value = (data.features || [])
      .map((f, i) => ({
        wkt: geomToWkt(f.geometry),
        color: COV_PALETTE[i % COV_PALETTE.length],
        weight: 2
      }))
      .filter(it => it.wkt)
    if (!mapLayers.value.length) {
      ElMessage.warning('该任务无覆盖结果（coverage.shp 为空）')
      mapVisible.value = false
    }
  } catch (e) {
    mapVisible.value = false
    ElMessage.error('覆盖结果加载失败：' + e.message)
  } finally {
    mapLoading.value = false
  }
}

/** 详情对话框产物预览入口分流：coverage 的 shp 走地图，TIF 走出图 */
const canPreviewFile = (type, name) => isTif(name) || (type === 'coverage' && name === 'coverage.shp')
function previewFile(taskId, type, name) {
  if (type === 'coverage' && name === 'coverage.shp') return previewCoverageMap(taskId)
  openTaskPreview(taskId, name)
}

onMounted(() => {
  load(true)
  if (auto.value) startTimer()
})
onBeforeUnmount(stopTimer)
</script>

<style scoped>
.toolbar { display: flex; align-items: center; margin-bottom: 12px; }
.pager { margin-top: 10px; display: flex; justify-content: flex-end; }
.toolbar .hint { margin-left: 12px; }
.sec { margin: 16px 0 8px; }
.files { margin: 0; padding-left: 18px; }
.files li { line-height: 1.9; }
.file-pv { margin-left: 10px; }
.pv-desc { margin-bottom: 12px; }
.pv-body {
  display: flex; align-items: center; justify-content: center;
  min-height: 260px; max-height: 62vh; overflow: auto;
  background: #fff; border: 1px solid #dcdfe6; border-radius: 4px; padding: 12px;
}
.pv-body img { max-width: 100%; max-height: 58vh; object-fit: contain; image-rendering: pixelated; }
</style>
